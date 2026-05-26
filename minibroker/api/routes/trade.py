"""Trade endpoints for order submission, cancellation, and queries."""
from __future__ import annotations

import time
from typing import Dict, List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from minibroker.api.dependencies import DBSessionDep
from minibroker.core.exceptions import BrokerError
from minibroker.core.metrics import (
    EXECUTIONS,
    EXECUTION_QUANTITY,
    FEES_COLLECTED,
    ORDERS_CANCELLED,
    ORDERS_FILLED,
    ORDERS_SUBMITTED,
    ORDER_LATENCY,
)
from minibroker.core.models import (
    Execution,
    ExecutionListResponse,
    OrderCancelResponse,
    OrderCreate,
    OrderListResponse,
    OrderSummary,
)
from minibroker.core.services import MatchingEngine, RiskService, TradingService

router = APIRouter()

# Singleton matching engine — must run with --workers 1 (see matching.py docstring).
matching_engine = MatchingEngine()
trading_service = TradingService(matching_engine=matching_engine)
risk_service = RiskService()


class OrderSubmitResponse(BaseModel):
    """Response payload for order submission."""

    order: OrderSummary
    executions: List[Execution]


@router.get("/health", summary="Trade service health check")
def trade_health() -> Dict[str, str]:
    return {"status": "ok"}


@router.post("/order", response_model=OrderSubmitResponse, summary="Submit a new order")
def submit_order(payload: OrderCreate, db: DBSessionDep):
    """Validate risk, submit order to matching engine, and persist."""

    start = time.monotonic()
    try:
        risk_service.validate_order(db, payload)
        order, executions = trading_service.submit_order(db, payload)

        side = payload.side.value if hasattr(payload.side, "value") else payload.side
        order_type = payload.order_type.value if hasattr(payload.order_type, "value") else payload.order_type
        ORDERS_SUBMITTED.labels(side=side, order_type=order_type).inc()

        for ex in executions:
            EXECUTIONS.labels(side=ex.side.value if hasattr(ex.side, "value") else ex.side).inc()
            EXECUTION_QUANTITY.labels(side=ex.side.value if hasattr(ex.side, "value") else ex.side).inc(float(ex.quantity))
            FEES_COLLECTED.labels(fee_type="commission").inc(float(ex.commission))
            FEES_COLLECTED.labels(fee_type="stamp_tax").inc(float(ex.stamp_tax))
            FEES_COLLECTED.labels(fee_type="transfer_fee").inc(float(ex.transfer_fee))

        if order.status == "filled":
            ORDERS_FILLED.labels(side=side).inc()

        ORDER_LATENCY.labels(side=side).observe(time.monotonic() - start)

        return OrderSubmitResponse(
            order=OrderSummary.model_validate(order, from_attributes=True),
            executions=executions,
        )
    except BrokerError as exc:  # pragma: no cover - thin wrapper
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@router.post("/cancel/{order_id}", response_model=OrderCancelResponse, summary="Cancel an order")
def cancel_order(order_id: str, db: DBSessionDep):
    """Cancel an existing order if possible."""

    try:
        order = trading_service.cancel_order(db, order_id)
        side = order.side if isinstance(order.side, str) else order.side.value
        ORDERS_CANCELLED.labels(side=side).inc()
        return OrderCancelResponse(order_id=order.order_id, status=order.status, cancelled=True)
    except BrokerError as exc:  # pragma: no cover
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@router.get("/orders", response_model=OrderListResponse, summary="List orders")
def list_orders(account_id: str | None = None, symbol: str | None = None, status: str | None = None, db: DBSessionDep = None):
    """List orders with optional filters."""

    status_enum = None
    if status:
        try:
            from minibroker.core.models.trade import OrderStatus

            status_enum = OrderStatus(status)
        except ValueError:
            raise HTTPException(status_code=400, detail="invalid status")
    orders = trading_service.list_orders(
        db,
        account_id=account_id,
        symbol=symbol,
        status=status_enum,
    )
    return OrderListResponse(orders=orders)


@router.get("/executions", response_model=ExecutionListResponse, summary="List executions")
def list_executions(
    account_id: str | None = None,
    order_id: str | None = None,
    symbol: str | None = None,
    db: DBSessionDep = None,
):
    """List executions with optional filters."""

    executions = trading_service.list_executions(
        db,
        account_id=account_id,
        order_id=order_id,
        symbol=symbol,
    )
    return ExecutionListResponse(executions=executions)
