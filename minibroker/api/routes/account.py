"""Account endpoints for balances, positions, and statements."""
from __future__ import annotations

from typing import Dict

from fastapi import APIRouter, HTTPException

from minibroker.api.dependencies import DBSessionDep
from minibroker.core.exceptions import BrokerError
from minibroker.core.models import AccountBalance, AccountPortfolio, AccountStatement
from minibroker.core.services import ReconciliationService

router = APIRouter()
recon_service = ReconciliationService()


@router.get("/health", summary="Account service health check")
def account_health() -> Dict[str, str]:
    return {"status": "ok"}


@router.get("/balance", response_model=AccountBalance, summary="Get account balances")
def get_balance(account_id: str, db: DBSessionDep):
    """Return current balances for an account."""

    try:
        portfolio = recon_service.get_portfolio(db, account_id=account_id)
        return portfolio.balances
    except BrokerError as exc:  # pragma: no cover
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@router.get("/positions", response_model=AccountPortfolio, summary="Get positions and balances")
def get_positions(account_id: str, db: DBSessionDep):
    """Return balances and positions for an account."""

    try:
        return recon_service.get_portfolio(db, account_id=account_id)
    except BrokerError as exc:  # pragma: no cover
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@router.get("/statement", response_model=AccountStatement, summary="Get daily statement")
def get_statement(account_id: str, as_of: str | None = None, db: DBSessionDep = None):
    """Return a simple statement for a given date (defaults to today)."""

    try:
        as_of_date = None
        if as_of:
            from datetime import date

            as_of_date = date.fromisoformat(as_of)
        return recon_service.get_statement(db, account_id=account_id, as_of=as_of_date)
    except BrokerError as exc:  # pragma: no cover
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid as_of date")
