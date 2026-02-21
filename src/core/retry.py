"""Shared retry utilities for HTTP requests and library calls.

Provides exponential backoff with jitter, HTTP status classification
and 429 Retry-After header support. All source clients delegate retry
behavior to this module.
"""

import asyncio
import random
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import structlog

logger = structlog.get_logger(__name__)

# -----------------------------------------------------------------------
# HTTP status classification
# -----------------------------------------------------------------------

# Permanent errors: the request itself is invalid. Retrying will never help.
PERMANENT_ERROR_CODES = frozenset({400, 401, 403, 404})

# Retryable errors: transient server or gateway issues.
RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})

# -----------------------------------------------------------------------
# Backoff configuration
# -----------------------------------------------------------------------

DEFAULT_MAX_RETRIES = 7
DEFAULT_BASE_DELAY = 1.0
DEFAULT_MAX_DELAY = 60.0
JITTER_FRACTION = 0.25

# 429-specific defaults
RATE_LIMIT_BASE_DELAY = 5.0
RATE_LIMIT_MAX_WAIT = 120.0


class PermanentHTTPError(Exception):
    """HTTP error that should not be retried (400, 401, 403, 404)."""

    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        super().__init__(message)


def is_retryable_status(status_code: int) -> bool:
    """Return True for HTTP status codes worth retrying."""
    return status_code in RETRYABLE_STATUS_CODES


def is_permanent_error(status_code: int) -> bool:
    """Return True for HTTP status codes that indicate a bad request."""
    return status_code in PERMANENT_ERROR_CODES


def calculate_backoff(
    attempt: int,
    base_delay: float = DEFAULT_BASE_DELAY,
    max_delay: float = DEFAULT_MAX_DELAY,
) -> float:
    """Calculate exponential backoff delay with random jitter.

    delay = min(base * 2^attempt, max) + uniform(0, 25% of delay)
    """
    delay = min(base_delay * (2**attempt), max_delay)
    jitter = delay * random.uniform(0, JITTER_FRACTION)
    return float(delay + jitter)


def parse_retry_after(response: httpx.Response) -> float | None:
    """Parse the Retry-After header from an HTTP response.

    Returns seconds to wait (capped at RATE_LIMIT_MAX_WAIT), or None
    if the header is missing or unparseable.
    """
    header = response.headers.get("Retry-After")
    if header is None:
        return None
    try:
        seconds = float(header)
        return min(seconds, RATE_LIMIT_MAX_WAIT)
    except ValueError:
        # HTTP-date format or unparseable - fall back to default backoff
        return None


# -----------------------------------------------------------------------
# Async httpx retry wrapper
# -----------------------------------------------------------------------


async def httpx_request_with_retry(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: dict[str, str] | None = None,
    max_retries: int = DEFAULT_MAX_RETRIES,
    source_name: str = "api",
) -> httpx.Response:
    """Make an httpx GET request with intelligent retry and backoff.

    Returns the successful httpx.Response. Raises PermanentHTTPError
    for 400/401/403/404. Raises the underlying exception after all
    retries are exhausted for transient errors.
    """
    last_exc: Exception | None = None

    for attempt in range(max_retries + 1):
        is_last_attempt = attempt == max_retries
        try:
            response = await client.get(url, params=params)

            if response.is_success:
                return response

            status = response.status_code

            # Permanent errors - fail immediately, no retry
            if is_permanent_error(status):
                logger.info(
                    f"{source_name}_permanent_error",
                    status_code=status,
                    url=url,
                )
                raise PermanentHTTPError(status, f"{status} {response.reason_phrase}")

            # Rate limited - respect Retry-After or use longer backoff
            if status == 429:
                if is_last_attempt:
                    response.raise_for_status()
                retry_after = parse_retry_after(response)
                delay = (
                    retry_after
                    if retry_after is not None
                    else calculate_backoff(attempt, base_delay=RATE_LIMIT_BASE_DELAY)
                )
                logger.warning(
                    f"{source_name}_rate_limited",
                    attempt=attempt + 1,
                    wait_seconds=round(delay, 1),
                )
                await asyncio.sleep(delay)
                continue

            # Other retryable status codes
            if is_retryable_status(status):
                if is_last_attempt:
                    response.raise_for_status()
                delay = calculate_backoff(attempt)
                logger.warning(
                    f"{source_name}_retryable_error",
                    status_code=status,
                    attempt=attempt + 1,
                    wait_seconds=round(delay, 1),
                )
                await asyncio.sleep(delay)
                continue

            # Unknown non-success status - raise immediately
            response.raise_for_status()

        except PermanentHTTPError:
            raise
        except httpx.HTTPStatusError:
            # If we reach here after raise_for_status on last attempt, re-raise
            raise
        except httpx.RequestError as exc:
            # Connection errors: timeout, DNS failure, connection refused, reset
            last_exc = exc
            if is_last_attempt:
                logger.error(
                    f"{source_name}_request_failed",
                    error=str(exc),
                    attempts=attempt + 1,
                )
                raise
            delay = calculate_backoff(attempt)
            logger.warning(
                f"{source_name}_connection_error",
                attempt=attempt + 1,
                wait_seconds=round(delay, 1),
                error=type(exc).__name__,
            )
            await asyncio.sleep(delay)

    # Should not reach here, but satisfy type checker
    if last_exc:
        raise last_exc
    msg = f"{source_name}: request failed after {max_retries + 1} attempts"
    raise RuntimeError(msg)


# -----------------------------------------------------------------------
# Sync retry wrapper for library calls (fredapi, yfinance, cot_reports)
# -----------------------------------------------------------------------


def retry_sync_call[T](
    fn: Callable[..., T],
    *args: Any,
    max_retries: int = DEFAULT_MAX_RETRIES,
    base_delay: float = DEFAULT_BASE_DELAY,
    source_name: str = "api",
    **kwargs: Any,
) -> T:
    """Retry a synchronous callable on transient errors.

    Catches Exception subclasses and retries with exponential backoff.
    Designed for wrapping library calls (fredapi, yfinance, cot_reports)
    where HTTP status codes are not directly available.
    """
    last_exc: Exception | None = None

    for attempt in range(max_retries + 1):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            last_exc = exc
            if attempt == max_retries:
                logger.error(
                    f"{source_name}_call_failed",
                    error=str(exc),
                    attempts=attempt + 1,
                )
                raise
            delay = calculate_backoff(attempt, base_delay=base_delay)
            logger.warning(
                f"{source_name}_call_retry",
                attempt=attempt + 1,
                wait_seconds=round(delay, 1),
                error=type(exc).__name__,
            )
            time.sleep(delay)

    # Should not reach here
    if last_exc:
        raise last_exc
    msg = f"{source_name}: call failed after {max_retries + 1} attempts"
    raise RuntimeError(msg)


# -----------------------------------------------------------------------
# Async retry wrapper for async library calls
# -----------------------------------------------------------------------


async def retry_async_call[T](
    fn: Callable[..., Awaitable[T]],
    *args: Any,
    max_retries: int = DEFAULT_MAX_RETRIES,
    base_delay: float = DEFAULT_BASE_DELAY,
    source_name: str = "api",
    **kwargs: Any,
) -> T:
    """Retry an async callable on transient errors.

    Same as retry_sync_call but uses asyncio.sleep for non-blocking waits.
    """
    last_exc: Exception | None = None

    for attempt in range(max_retries + 1):
        try:
            return await fn(*args, **kwargs)
        except Exception as exc:
            last_exc = exc
            if attempt == max_retries:
                logger.error(
                    f"{source_name}_call_failed",
                    error=str(exc),
                    attempts=attempt + 1,
                )
                raise
            delay = calculate_backoff(attempt, base_delay=base_delay)
            logger.warning(
                f"{source_name}_call_retry",
                attempt=attempt + 1,
                wait_seconds=round(delay, 1),
                error=type(exc).__name__,
            )
            await asyncio.sleep(delay)

    if last_exc:
        raise last_exc
    msg = f"{source_name}: call failed after {max_retries + 1} attempts"
    raise RuntimeError(msg)
