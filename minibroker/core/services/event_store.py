"""Event store for order lifecycle audit trail."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import List, Optional

import structlog
from sqlalchemy import select
from sqlalchemy.orm import Session

from minibroker.database.models import OrderEvent

logger = structlog.get_logger(__name__)


class EventStore:
    """Append-only event store for order state transitions."""

    def append(
        self,
        db: Session,
        *,
        order_id: str,
        account_id: str,
        event_type: str,
        symbol: str,
        side: str,
        quantity: str,
        price: Optional[str] = None,
        filled_quantity: Optional[str] = None,
        status_before: Optional[str] = None,
        status_after: str,
        details: Optional[dict] = None,
    ) -> OrderEvent:
        """Append an event to the store."""
        event = OrderEvent(
            event_id=str(uuid.uuid4()),
            order_id=order_id,
            account_id=account_id,
            event_type=event_type,
            symbol=symbol,
            side=side,
            quantity=quantity,
            price=price,
            filled_quantity=filled_quantity,
            status_before=status_before,
            status_after=status_after,
            details=json.dumps(details) if details else None,
        )
        db.add(event)
        db.flush()

        logger.info(
            "order_event",
            event_type=event_type,
            order_id=order_id,
            symbol=symbol,
            side=side,
            status_after=status_after,
        )
        return event

    def get_events_for_order(self, db: Session, order_id: str) -> List[OrderEvent]:
        """Get all events for an order, in chronological order."""
        stmt = (
            select(OrderEvent)
            .where(OrderEvent.order_id == order_id)
            .order_by(OrderEvent.created_at)
        )
        return list(db.scalars(stmt).all())

    def get_events_for_account(
        self,
        db: Session,
        account_id: str,
        limit: int = 100,
        offset: int = 0,
    ) -> List[OrderEvent]:
        """Get events for an account, newest first."""
        stmt = (
            select(OrderEvent)
            .where(OrderEvent.account_id == account_id)
            .order_by(OrderEvent.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(db.scalars(stmt).all())
