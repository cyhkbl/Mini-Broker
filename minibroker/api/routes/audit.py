"""Audit trail endpoints for order lifecycle events."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel

from minibroker.api.dependencies import DBSessionDep
from minibroker.core.services.event_store import EventStore

router = APIRouter()
event_store = EventStore()


class OrderEventResponse(BaseModel):
    """Order event response."""
    event_id: str
    order_id: str
    account_id: str
    event_type: str
    symbol: str
    side: str
    quantity: str
    price: Optional[str] = None
    filled_quantity: Optional[str] = None
    status_before: Optional[str] = None
    status_after: str
    details: Optional[str] = None
    created_at: datetime


class OrderAuditResponse(BaseModel):
    """Full audit trail for an order."""
    order_id: str
    events: List[OrderEventResponse]


@router.get(
    "/audit/order/{order_id}",
    response_model=OrderAuditResponse,
    summary="Get order audit trail",
)
def get_order_audit(order_id: str, db: DBSessionDep = None):
    """Get complete event history for an order."""
    events = event_store.get_events_for_order(db, order_id)
    return OrderAuditResponse(
        order_id=order_id,
        events=[
            OrderEventResponse(
                event_id=e.event_id,
                order_id=e.order_id,
                account_id=e.account_id,
                event_type=e.event_type,
                symbol=e.symbol,
                side=e.side,
                quantity=e.quantity,
                price=e.price,
                filled_quantity=e.filled_quantity,
                status_before=e.status_before,
                status_after=e.status_after,
                details=e.details,
                created_at=e.created_at,
            )
            for e in events
        ],
    )


@router.get(
    "/audit/account/{account_id}",
    response_model=List[OrderEventResponse],
    summary="Get account audit trail",
)
def get_account_audit(
    account_id: str,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: DBSessionDep = None,
):
    """Get recent events for an account."""
    events = event_store.get_events_for_account(db, account_id, limit=limit, offset=offset)
    return [
        OrderEventResponse(
            event_id=e.event_id,
            order_id=e.order_id,
            account_id=e.account_id,
            event_type=e.event_type,
            symbol=e.symbol,
            side=e.side,
            quantity=e.quantity,
            price=e.price,
            filled_quantity=e.filled_quantity,
            status_before=e.status_before,
            status_after=e.status_after,
            details=e.details,
            created_at=e.created_at,
        )
        for e in events
    ]
