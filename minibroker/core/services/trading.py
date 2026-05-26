"""Trading service handling order submission, matching, and persistence."""
from __future__ import annotations

import logging
from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from minibroker.core.exceptions import BrokerError
from minibroker.core.models.trade import (
    Execution as ExecutionSchema,
    OrderCreate,
    OrderSide,
    OrderStatus,
    OrderSummary,
    OrderType,
)
from minibroker.core.services.matching import ExecutionRecord, MatchingEngine
from minibroker.database import crud, models

logger = logging.getLogger(__name__)


class TradingService:
    """Trading workflows integrating the matching engine with persistence."""

    def __init__(self, matching_engine: Optional[MatchingEngine] = None) -> None:
        self.matching_engine = matching_engine or MatchingEngine()

    def submit_order(self, db: Session, payload: OrderCreate) -> Tuple[models.Order, List[ExecutionSchema]]:
        """Validate account, persist order, run matching, and persist executions."""

        account = crud.get_account_by_code(db, payload.account_id)
        if not account:
            raise BrokerError(f"account {payload.account_id} not found", status_code=404)

        order = crud.create_order(
            db,
            account=account,
            symbol=payload.symbol,
            side=payload.side.value,
            order_type=payload.order_type.value,
            quantity=Decimal(payload.quantity),
            price=Decimal(payload.price) if payload.price is not None else None,
            time_in_force=payload.time_in_force.value,
            valid_until=payload.valid_until,
            status=OrderStatus.PENDING.value,
        )

        result = self.matching_engine.submit_order(
            order_id=order.order_id,
            account_id=payload.account_id,
            symbol=payload.symbol,
            side=OrderSide(payload.side),
            order_type=OrderType(payload.order_type),
            quantity=Decimal(payload.quantity),
            price=Decimal(payload.price) if payload.price is not None else None,
            time_in_force=payload.time_in_force.value,
        )

        execution_rows: List[models.Execution] = []
        for exec_record in result.executions:
            execution_rows.extend(self._persist_execution_pair(db, exec_record))

        db.refresh(order)
        executions_schema = [
            ExecutionSchema.model_validate(e, from_attributes=True) for e in execution_rows if e.order_id == order.id
        ]
        return order, executions_schema

    def cancel_order(self, db: Session, order_id: str) -> models.Order:
        """Cancel a live order if not already filled or cancelled."""

        order = crud.get_order_by_order_id(db, order_id)
        if not order:
            raise BrokerError(f"order {order_id} not found", status_code=404)
        if order.status in {OrderStatus.FILLED.value, OrderStatus.CANCELLED.value}:
            raise BrokerError(f"order {order_id} cannot be cancelled", status_code=400)

        order = crud.update_order(db, order=order, status=OrderStatus.CANCELLED.value)
        self.matching_engine.cancel_order(order_id)
        return order

    def list_orders(
        self,
        db: Session,
        *,
        account_id: Optional[str] = None,
        symbol: Optional[str] = None,
        status: Optional[OrderStatus] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[OrderSummary]:
        """Return orders filtered by account/symbol/status."""

        account = crud.get_account_by_code(db, account_id) if account_id else None
        orders = crud.list_orders(
            db,
            account=account,
            symbol=symbol,
            status=status.value if status else None,
            limit=limit,
            offset=offset,
        )
        return [OrderSummary.model_validate(o, from_attributes=True) for o in orders]

    def list_executions(
        self,
        db: Session,
        *,
        account_id: Optional[str] = None,
        order_id: Optional[str] = None,
        symbol: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[ExecutionSchema]:
        """Return executions filtered by account/order/symbol."""

        account = crud.get_account_by_code(db, account_id) if account_id else None
        order = crud.get_order_by_order_id(db, order_id) if order_id else None
        executions = crud.list_executions(
            db,
            account=account,
            order=order,
            symbol=symbol,
            limit=limit,
            offset=offset,
        )
        return [ExecutionSchema.model_validate(e, from_attributes=True) for e in executions]

    # --- internal helpers ---
    def _persist_execution_pair(self, db: Session, exec_record: ExecutionRecord) -> List[models.Execution]:
        """Persist executions for both sides and update orders/positions."""

        persisted: List[models.Execution] = []
        for oid, side in ((exec_record.buy_order_id, OrderSide.BUY), (exec_record.sell_order_id, OrderSide.SELL)):
            order = crud.get_order_by_order_id(db, oid)
            if order is None:
                logger.warning("execution references missing order %s", oid)
                continue
            execution_row = crud.create_execution(
                db,
                order=order,
                account=order.account,
                symbol=order.symbol,
                side=side.value,
                quantity=exec_record.quantity,
                price=exec_record.price,
            )
            persisted.append(execution_row)
            self._apply_fill(db, order, side, exec_record.quantity, exec_record.price)
        return persisted

    def _apply_fill(
        self, db: Session, order: models.Order, side: OrderSide, quantity: Decimal, price: Decimal
    ) -> None:
        """Update order state and positions for a fill."""

        filled_qty = Decimal(order.filled_quantity or 0) + Decimal(quantity)
        status = OrderStatus.FILLED.value if filled_qty >= order.quantity else OrderStatus.PARTIALLY_FILLED.value
        crud.update_order(db, order=order, filled_quantity=filled_qty, status=status)

        position = crud.ensure_position(db, account=order.account, symbol=order.symbol)
        qty = Decimal(quantity)
        px = Decimal(price)

        if side == OrderSide.BUY:
            total_cost = position.average_price * position.quantity + px * qty
            new_qty = position.quantity + qty
            avg_price = total_cost / new_qty if new_qty > 0 else Decimal("0")
            available_qty = position.available_quantity + qty
        else:
            new_qty = position.quantity - qty
            if new_qty < 0:
                new_qty = Decimal("0")
            available_qty = position.available_quantity - qty
            if available_qty < 0:
                available_qty = Decimal("0")
            avg_price = position.average_price if new_qty > 0 else Decimal("0")

        market_value = new_qty * px
        crud.update_position(
            db,
            position=position,
            quantity=new_qty,
            available_quantity=available_qty,
            average_price=avg_price,
            market_value=market_value,
        )
