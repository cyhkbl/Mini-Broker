"""Custom exception types for the broker domain."""
from typing import Optional


class BrokerError(Exception):
    """Base domain exception with an attached status code."""

    def __init__(self, message: str, status_code: int = 400, detail: Optional[str] = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.detail = detail or message
