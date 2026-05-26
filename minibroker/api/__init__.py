"""API router setup."""
from fastapi import APIRouter

from minibroker.api.routes import account, algo, audit, auth, backtest, fix, market, ops, price_limit, risk, risk_dsl, trade

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(trade.router, prefix="/trade", tags=["trade"])
api_router.include_router(account.router, prefix="/account", tags=["account"])
api_router.include_router(risk.router, prefix="/risk", tags=["risk"])
api_router.include_router(risk_dsl.router, prefix="/risk-dsl", tags=["risk-dsl"])
api_router.include_router(price_limit.router, prefix="/price-limit", tags=["price-limit"])
api_router.include_router(market.router, prefix="/market", tags=["market"])
api_router.include_router(algo.router, prefix="/algo", tags=["algo"])
api_router.include_router(backtest.router, prefix="/backtest", tags=["backtest"])
api_router.include_router(audit.router, prefix="/audit", tags=["audit"])
api_router.include_router(fix.router, prefix="/fix", tags=["fix"])
api_router.include_router(ops.router, tags=["ops"])

__all__ = ["api_router"]
