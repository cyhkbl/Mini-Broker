"""Risk endpoints for rules and limits."""
from __future__ import annotations

from typing import Dict

from fastapi import APIRouter, HTTPException

from minibroker.api.dependencies import DBSessionDep
from minibroker.core.exceptions import BrokerError
from minibroker.core.models import RiskLimitListResponse, RiskRuleListResponse, RiskRuleUpdate
from minibroker.core.services import RiskService
from minibroker.database import crud

router = APIRouter()
risk_service = RiskService()


@router.get("/health", summary="Risk service health check")
def risk_health() -> Dict[str, str]:
    return {"status": "ok"}


@router.get("/rules", response_model=RiskRuleListResponse, summary="List risk rules")
def list_rules(db: DBSessionDep):
    """Return all configured risk rules."""

    rules = risk_service.list_rules(db)
    return RiskRuleListResponse(rules=rules)


@router.put("/rules/{rule_key}", response_model=Dict[str, str], summary="Update a risk rule")
def update_rule(rule_key: str, payload: RiskRuleUpdate, db: DBSessionDep):
    """Update a risk rule."""

    try:
        risk_service.update_rule(db, rule_key, **payload.model_dump(exclude_none=True))
        return {"status": "updated"}
    except BrokerError as exc:  # pragma: no cover
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@router.get("/limits", response_model=RiskLimitListResponse, summary="List risk limit usage")
def list_limits(account_id: str | None = None, rule_key: str | None = None, db: DBSessionDep = None):
    """List per-account risk limit usage."""

    account = crud.get_account_by_code(db, account_id) if account_id else None
    limits = crud.list_risk_limit_usage(db, account=account, rule_key=rule_key, limit=200)
    return RiskLimitListResponse(limits=limits)
