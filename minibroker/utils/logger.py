"""Logging configuration for the service."""
from minibroker.core.logging import setup_logging


def configure_logging(json: bool = False) -> None:
    """Configure structured logging for the application.

    Args:
        json: If True, use JSON rendering (production). Otherwise, console (dev).
    """
    setup_logging(json=json)
