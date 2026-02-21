"""FastAPI middleware for timing, request IDs and CORS."""

import time
import uuid

import structlog
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

logger = structlog.get_logger(__name__)


class ResponseTimingMiddleware(BaseHTTPMiddleware):
    """Measure request duration and add X-Response-Time-Ms header."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000
        response.headers["X-Response-Time-Ms"] = f"{elapsed_ms:.1f}"

        if elapsed_ms > 100:
            logger.warning(
                "slow_response",
                path=request.url.path,
                method=request.method,
                duration_ms=round(elapsed_ms, 1),
            )

        return response


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Generate a UUID per request and bind it to the structlog context."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = str(uuid.uuid4())
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        return response
