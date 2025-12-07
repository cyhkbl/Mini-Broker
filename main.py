"""FastAPI entrypoint for the Mini Broker service."""
from fastapi import FastAPI

from minibroker.api import api_router
from minibroker.core.config import get_settings
from minibroker.utils.logger import configure_logging


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description="Mini broker simulation service.",
    )
    app.include_router(api_router)
    return app


app = create_app()
