"""FastAPI entrypoint for the Mini Broker service."""
import uuid

import structlog
from fastapi import FastAPI, Request
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from starlette.middleware.base import BaseHTTPMiddleware

from minibroker.api import api_router
from minibroker.core.config import get_settings
from minibroker.core.rate_limit import limiter
from minibroker.utils.logger import configure_logging


class TraceIDMiddleware(BaseHTTPMiddleware):
    """Attach a unique trace_id to each request for log correlation."""

    async def dispatch(self, request: Request, call_next):
        trace_id = request.headers.get("X-Trace-ID") or str(uuid.uuid4())
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(trace_id=trace_id)
        response = await call_next(request)
        response.headers["X-Trace-ID"] = trace_id
        return response


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description="Mini broker simulation service.",
    )
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.add_middleware(TraceIDMiddleware)
    app.include_router(api_router)

    @app.on_event("startup")
    def start_market_feed():
        from minibroker.api.routes.market import market_data
        market_data.start_mock_feed(["AAPL", "MSFT", "GOOG", "AMZN", "TSLA"])

    @app.on_event("shutdown")
    def stop_market_feed():
        from minibroker.api.routes.market import market_data
        market_data.stop_mock_feed()

    return app


app = create_app()
