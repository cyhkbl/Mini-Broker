"""API router setup."""
from fastapi import APIRouter

from minibroker.api.routes import account, risk, trade

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(trade.router, prefix="/trade", tags=["trade"])
api_router.include_router(account.router, prefix="/account", tags=["account"])
api_router.include_router(risk.router, prefix="/risk", tags=["risk"])

__all__ = ["api_router"]
