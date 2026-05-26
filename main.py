"""FastAPI entrypoint for the Mini Broker service."""
import uuid

import structlog
from fastapi import FastAPI, Request
from starlette.middleware.base import BaseHTTPMiddleware

from minibroker.api import api_router
from minibroker.core.config import get_settings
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
    app.add_middleware(TraceIDMiddleware)
    app.include_router(api_router)
    return app


app = create_app()
