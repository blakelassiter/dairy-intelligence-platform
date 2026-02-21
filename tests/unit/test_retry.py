"""Unit tests for the shared retry utility.

Tests HTTP status classification, exponential backoff with jitter,
429 Retry-After header handling and retry behavior for both async
httpx requests and sync library calls.

All HTTP interactions are mocked. No real APIs are contacted.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from src.core.retry import (
    JITTER_FRACTION,
    PERMANENT_ERROR_CODES,
    RATE_LIMIT_BASE_DELAY,
    RATE_LIMIT_MAX_WAIT,
    RETRYABLE_STATUS_CODES,
    PermanentHTTPError,
    calculate_backoff,
    httpx_request_with_retry,
    is_permanent_error,
    is_retryable_status,
    parse_retry_after,
    retry_async_call,
    retry_sync_call,
)


def run_async(coro):
    """Helper to run async functions in sync tests."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# -----------------------------------------------------------------------
# Status classification
# -----------------------------------------------------------------------


class TestStatusClassification:
    def test_permanent_errors(self):
        for code in [400, 401, 403, 404]:
            assert is_permanent_error(code), f"{code} should be permanent"
            assert not is_retryable_status(code), f"{code} should not be retryable"

    def test_retryable_errors(self):
        for code in [408, 429, 500, 502, 503, 504]:
            assert is_retryable_status(code), f"{code} should be retryable"
            assert not is_permanent_error(code), f"{code} should not be permanent"

    def test_success_codes_are_neither(self):
        for code in [200, 201, 204]:
            assert not is_permanent_error(code)
            assert not is_retryable_status(code)

    def test_permanent_set_matches_spec(self):
        assert frozenset({400, 401, 403, 404}) == PERMANENT_ERROR_CODES

    def test_retryable_set_matches_spec(self):
        assert frozenset({408, 429, 500, 502, 503, 504}) == RETRYABLE_STATUS_CODES


# -----------------------------------------------------------------------
# Backoff calculation
# -----------------------------------------------------------------------


class TestCalculateBackoff:
    def test_first_attempt_near_base_delay(self):
        delay = calculate_backoff(0, base_delay=1.0)
        # Base delay is 1.0, jitter adds 0-25%
        assert 1.0 <= delay <= 1.25

    def test_exponential_growth(self):
        d0 = calculate_backoff(0, base_delay=1.0, max_delay=100.0)
        d1 = calculate_backoff(1, base_delay=1.0, max_delay=100.0)
        d2 = calculate_backoff(2, base_delay=1.0, max_delay=100.0)
        # Each attempt roughly doubles (before jitter)
        # d0 ~1.0-1.25, d1 ~2.0-2.5, d2 ~4.0-5.0
        assert d1 > d0
        assert d2 > d1

    def test_respects_max_delay(self):
        delay = calculate_backoff(100, base_delay=1.0, max_delay=60.0)
        # Max delay 60 + 25% jitter = max 75
        assert delay <= 60.0 * (1 + JITTER_FRACTION)

    def test_jitter_is_not_deterministic(self):
        # Run many trials and check we get different values
        delays = {calculate_backoff(0) for _ in range(50)}
        # With random jitter, we should get multiple distinct values
        assert len(delays) > 1

    def test_jitter_is_non_negative(self):
        for _ in range(100):
            delay = calculate_backoff(0, base_delay=1.0)
            assert delay >= 1.0


# -----------------------------------------------------------------------
# Retry-After header parsing
# -----------------------------------------------------------------------


class TestParseRetryAfter:
    def test_numeric_seconds(self):
        response = MagicMock()
        response.headers = {"Retry-After": "30"}
        assert parse_retry_after(response) == 30.0

    def test_float_seconds(self):
        response = MagicMock()
        response.headers = {"Retry-After": "1.5"}
        assert parse_retry_after(response) == 1.5

    def test_caps_at_max_wait(self):
        response = MagicMock()
        response.headers = {"Retry-After": "9999"}
        result = parse_retry_after(response)
        assert result == RATE_LIMIT_MAX_WAIT

    def test_missing_header_returns_none(self):
        response = MagicMock()
        response.headers = {}
        assert parse_retry_after(response) is None

    def test_unparseable_header_returns_none(self):
        response = MagicMock()
        response.headers = {"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}
        assert parse_retry_after(response) is None


# -----------------------------------------------------------------------
# httpx request retry
# -----------------------------------------------------------------------


def _make_response(status_code: int, json_data=None, headers=None):
    """Create a mock httpx.Response."""
    response = MagicMock(spec=httpx.Response)
    response.status_code = status_code
    response.is_success = 200 <= status_code < 300
    response.reason_phrase = httpx.codes.get_reason_phrase(status_code)
    response.json.return_value = json_data or {}
    response.headers = headers or {}

    if status_code >= 400:
        response.raise_for_status.side_effect = httpx.HTTPStatusError(
            f"{status_code} {response.reason_phrase}",
            request=MagicMock(),
            response=response,
        )
    else:
        response.raise_for_status.return_value = None

    return response


class TestHttpxRequestWithRetry:
    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_success_on_first_try(self, mock_sleep):
        client = AsyncMock()
        client.get = AsyncMock(return_value=_make_response(200, {"data": "ok"}))

        response = run_async(
            httpx_request_with_retry(client, "https://example.com", source_name="test")
        )
        assert response.status_code == 200
        assert client.get.call_count == 1
        mock_sleep.assert_not_called()

    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_400_not_retried(self, mock_sleep):
        client = AsyncMock()
        client.get = AsyncMock(return_value=_make_response(400))

        with pytest.raises(PermanentHTTPError) as exc_info:
            run_async(httpx_request_with_retry(client, "https://example.com", source_name="test"))
        assert exc_info.value.status_code == 400
        assert client.get.call_count == 1
        mock_sleep.assert_not_called()

    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_401_not_retried(self, mock_sleep):
        client = AsyncMock()
        client.get = AsyncMock(return_value=_make_response(401))

        with pytest.raises(PermanentHTTPError) as exc_info:
            run_async(httpx_request_with_retry(client, "https://example.com", source_name="test"))
        assert exc_info.value.status_code == 401
        assert client.get.call_count == 1

    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_403_not_retried(self, mock_sleep):
        client = AsyncMock()
        client.get = AsyncMock(return_value=_make_response(403))

        with pytest.raises(PermanentHTTPError):
            run_async(httpx_request_with_retry(client, "https://example.com", source_name="test"))
        assert client.get.call_count == 1

    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_404_not_retried(self, mock_sleep):
        client = AsyncMock()
        client.get = AsyncMock(return_value=_make_response(404))

        with pytest.raises(PermanentHTTPError):
            run_async(httpx_request_with_retry(client, "https://example.com", source_name="test"))
        assert client.get.call_count == 1

    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_500_retried_then_succeeds(self, mock_sleep):
        client = AsyncMock()
        client.get = AsyncMock(
            side_effect=[_make_response(500), _make_response(200, {"data": "ok"})]
        )

        response = run_async(
            httpx_request_with_retry(
                client, "https://example.com", max_retries=3, source_name="test"
            )
        )
        assert response.status_code == 200
        assert client.get.call_count == 2
        assert mock_sleep.call_count == 1

    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_500_exhausts_retries(self, mock_sleep):
        client = AsyncMock()
        client.get = AsyncMock(return_value=_make_response(500))

        with pytest.raises(httpx.HTTPStatusError):
            run_async(
                httpx_request_with_retry(
                    client, "https://example.com", max_retries=2, source_name="test"
                )
            )
        # 0, 1, 2 = 3 total attempts
        assert client.get.call_count == 3

    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_429_retried_with_longer_backoff(self, mock_sleep):
        client = AsyncMock()
        client.get = AsyncMock(
            side_effect=[_make_response(429), _make_response(200, {"data": "ok"})]
        )

        response = run_async(
            httpx_request_with_retry(
                client, "https://example.com", max_retries=3, source_name="test"
            )
        )
        assert response.status_code == 200
        # 429 uses RATE_LIMIT_BASE_DELAY (5s) not DEFAULT_BASE_DELAY (1s)
        sleep_delay = mock_sleep.call_args[0][0]
        assert sleep_delay >= RATE_LIMIT_BASE_DELAY

    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_429_respects_retry_after_header(self, mock_sleep):
        client = AsyncMock()
        client.get = AsyncMock(
            side_effect=[
                _make_response(429, headers={"Retry-After": "10"}),
                _make_response(200, {"data": "ok"}),
            ]
        )

        response = run_async(
            httpx_request_with_retry(
                client, "https://example.com", max_retries=3, source_name="test"
            )
        )
        assert response.status_code == 200
        sleep_delay = mock_sleep.call_args[0][0]
        assert sleep_delay == 10.0

    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_connection_error_retried(self, mock_sleep):
        client = AsyncMock()
        client.get = AsyncMock(
            side_effect=[
                httpx.ConnectError("Connection refused"),
                _make_response(200, {"data": "ok"}),
            ]
        )

        response = run_async(
            httpx_request_with_retry(
                client, "https://example.com", max_retries=3, source_name="test"
            )
        )
        assert response.status_code == 200
        assert client.get.call_count == 2
        assert mock_sleep.call_count == 1

    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_timeout_error_retried(self, mock_sleep):
        request = MagicMock()
        client = AsyncMock()
        client.get = AsyncMock(
            side_effect=[
                httpx.ReadTimeout("Read timed out", request=request),
                _make_response(200, {"data": "ok"}),
            ]
        )

        response = run_async(
            httpx_request_with_retry(
                client, "https://example.com", max_retries=3, source_name="test"
            )
        )
        assert response.status_code == 200

    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_connection_error_exhausts_retries(self, mock_sleep):
        client = AsyncMock()
        client.get = AsyncMock(side_effect=httpx.ConnectError("Connection refused"))

        with pytest.raises(httpx.ConnectError):
            run_async(
                httpx_request_with_retry(
                    client, "https://example.com", max_retries=2, source_name="test"
                )
            )
        assert client.get.call_count == 3

    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_max_retries_zero_means_one_attempt(self, mock_sleep):
        client = AsyncMock()
        client.get = AsyncMock(return_value=_make_response(500))

        with pytest.raises(httpx.HTTPStatusError):
            run_async(
                httpx_request_with_retry(
                    client, "https://example.com", max_retries=0, source_name="test"
                )
            )
        assert client.get.call_count == 1

    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_502_retried(self, mock_sleep):
        client = AsyncMock()
        client.get = AsyncMock(side_effect=[_make_response(502), _make_response(200)])

        response = run_async(
            httpx_request_with_retry(
                client, "https://example.com", max_retries=3, source_name="test"
            )
        )
        assert response.status_code == 200

    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_503_retried(self, mock_sleep):
        client = AsyncMock()
        client.get = AsyncMock(side_effect=[_make_response(503), _make_response(200)])

        response = run_async(
            httpx_request_with_retry(
                client, "https://example.com", max_retries=3, source_name="test"
            )
        )
        assert response.status_code == 200


# -----------------------------------------------------------------------
# Sync retry wrapper
# -----------------------------------------------------------------------


class TestRetrySyncCall:
    @patch("src.core.retry.time.sleep")
    def test_success_on_first_try(self, mock_sleep):
        result = retry_sync_call(lambda: 42, max_retries=3, source_name="test")
        assert result == 42
        mock_sleep.assert_not_called()

    @patch("src.core.retry.time.sleep")
    def test_retries_on_exception(self, mock_sleep):
        call_count = 0

        def flaky():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ConnectionError("fail")
            return "ok"

        result = retry_sync_call(flaky, max_retries=3, source_name="test")
        assert result == "ok"
        assert call_count == 2
        assert mock_sleep.call_count == 1

    @patch("src.core.retry.time.sleep")
    def test_exhausts_retries(self, mock_sleep):
        def always_fail():
            raise ConnectionError("always fails")

        with pytest.raises(ConnectionError):
            retry_sync_call(always_fail, max_retries=2, source_name="test")
        # 3 total attempts (0, 1, 2)
        assert mock_sleep.call_count == 2

    @patch("src.core.retry.time.sleep")
    def test_passes_args_and_kwargs(self, mock_sleep):
        def add(a, b, offset=0):
            return a + b + offset

        result = retry_sync_call(add, 3, 4, offset=10, max_retries=1, source_name="test")
        assert result == 17


# -----------------------------------------------------------------------
# Async retry wrapper
# -----------------------------------------------------------------------


class TestRetryAsyncCall:
    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_success_on_first_try(self, mock_sleep):
        async def ok():
            return 42

        result = run_async(retry_async_call(ok, max_retries=3, source_name="test"))
        assert result == 42
        mock_sleep.assert_not_called()

    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_retries_on_exception(self, mock_sleep):
        call_count = 0

        async def flaky():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ConnectionError("fail")
            return "ok"

        result = run_async(retry_async_call(flaky, max_retries=3, source_name="test"))
        assert result == "ok"
        assert call_count == 2

    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_exhausts_retries(self, mock_sleep):
        async def always_fail():
            raise ConnectionError("always fails")

        with pytest.raises(ConnectionError):
            run_async(retry_async_call(always_fail, max_retries=2, source_name="test"))


# -----------------------------------------------------------------------
# PermanentHTTPError
# -----------------------------------------------------------------------


class TestPermanentHTTPError:
    def test_stores_status_code(self):
        exc = PermanentHTTPError(400, "Bad Request")
        assert exc.status_code == 400
        assert str(exc) == "Bad Request"

    def test_is_exception(self):
        assert issubclass(PermanentHTTPError, Exception)
