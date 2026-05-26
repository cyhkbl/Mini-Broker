"""Risk rule DSL endpoints."""
from __future__ import annotations

from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from minibroker.core.services.risk_dsl import RiskRuleEngine, RuleContext

router = APIRouter()
risk_engine = RiskRuleEngine()


class RuleRequest(BaseModel):
    """Add a risk rule."""
    name: str
    expression: str
    description: str = ""


class RuleResponse(BaseModel):
    """Risk rule info."""
    name: str
    expression: str
    description: str


class ValidateRequest(BaseModel):
    """Validate order against risk rules."""
    order_quantity: Decimal
    order_price: Decimal
    order_side: str
    position_quantity: Decimal = Decimal("0")
    account_balance: Decimal = Decimal("0")
    symbol: str = ""


class ValidateResponse(BaseModel):
    """Validation result."""
    passed: bool
    violations: List[str]


@router.post("/rule", response_model=RuleResponse, summary="Add risk rule")
def add_rule(payload: RuleRequest):
    """Add a risk rule from expression."""
    try:
        rule = risk_engine.add_rule(payload.name, payload.expression, payload.description)
        return RuleResponse(name=rule.name, expression=rule.expression, description=rule.description)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/rules", response_model=List[RuleResponse], summary="List risk rules")
def list_rules():
    """List all configured risk rules."""
    return [RuleResponse(**r) for r in risk_engine.list_rules()]


@router.delete("/rule/{name}", summary="Remove risk rule")
def remove_rule(name: str):
    """Remove a risk rule by name."""
    if not risk_engine.remove_rule(name):
        raise HTTPException(status_code=404, detail="Rule not found")
    return {"removed": name}


@router.post("/validate", response_model=ValidateResponse, summary="Validate against rules")
def validate_order(payload: ValidateRequest):
    """Validate an order against all configured rules."""
    ctx = RuleContext(
        order_quantity=payload.order_quantity,
        order_price=payload.order_price,
        order_side=payload.order_side,
        position_quantity=payload.position_quantity,
        account_balance=payload.account_balance,
        symbol=payload.symbol,
    )
    violations = risk_engine.evaluate(ctx)
    return ValidateResponse(passed=len(violations) == 0, violations=violations)
