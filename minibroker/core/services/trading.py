"""Trading service handling order submission, matching, and persistence."""
from __future__ import annotations

from decimal import Decimal
from typing import List, Optional, Tuple

import structlog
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
from minibroker.core.services.event_store import EventStore
from minibroker.core.services.fee import FeeService
from minibroker.core.services.matching import ExecutionRecord, MatchingEngine
from minibroker.database import crud, models

logger = structlog.get_logger(__name__)


class TradingService:
    """Trading workflows integrating the matching engine with persistence."""

    def __init__(
        self,
        matching_engine: Optional[MatchingEngine] = None,
        fee_service: Optional[FeeService] = None,
        event_store: Optional[EventStore] = None,
    ) -> None:
        self.matching_engine = matching_engine or MatchingEngine()
        self.fee_service = fee_service or FeeService()
        self.event_store = event_store or EventStore()

    def submit_order(self, db: Session, payload: OrderCreate) -> Tuple[models.Order, List[ExecutionSchema]]:
        """Validate account, freeze funds/position, match, and settle."""

        account = crud.get_account_by_code(db, payload.account_id)
        if not account:
            raise BrokerError(f"account {payload.account_id} not found", status_code=404)

        # Idempotency: return existing order if same cl_ord_id already submitted
        if payload.cl_ord_id:
            existing = crud.get_order_by_cl_ord_id(db, account.id, payload.cl_ord_id)
            if existing:
                execs = crud.list_executions(db, order=existing)
                return existing, [
                    ExecutionSchema.model_validate(e, from_attributes=True) for e in execs
                ]

        qty = Decimal(payload.quantity)
        price = Decimal(payload.price) if payload.price is not None else Decimal("0")

        # --- Phase 1: freeze collateral before entering the matching engine ---
        if payload.side == OrderSide.BUY:
            # Freeze trade amount + estimated fees (commission + transfer fee)
            estimated_fees = self.fee_service.calculate(OrderSide.BUY, qty, price)
            crud.freeze_balance(db, account=account, amount=qty * price + estimated_fees.total)
        else:
            crud.freeze_position(db, account=account, symbol=payload.symbol, quantity=qty)

        order = crud.create_order(
            db,
            account=account,
            symbol=payload.symbol,
            side=payload.side.value,
            order_type=payload.order_type.value,
            quantity=qty,
            price=Decimal(payload.price) if payload.price is not None else None,
            time_in_force=payload.time_in_force.value,
            valid_until=payload.valid_until,
            cl_ord_id=payload.cl_ord_id,
            status=OrderStatus.PENDING.value,
        )

        # Emit order created event
        self.event_store.append(
            db,
            order_id=order.order_id,
            account_id=payload.account_id,
            event_type="created",
            symbol=payload.symbol,
            side=payload.side.value,
            quantity=str(qty),
            price=str(price) if price else None,
            status_after=OrderStatus.PENDING.value,
        )

        # --- Phase 2: match ---
        result = self.matching_engine.submit_order(
            order_id=order.order_id,
            account_id=payload.account_id,
            symbol=payload.symbol,
            side=OrderSide(payload.side),
            order_type=OrderType(payload.order_type),
            quantity=qty,
            price=Decimal(payload.price) if payload.price is not None else None,
            time_in_force=payload.time_in_force.value,
        )

        # --- Phase 3: settle executions ---
        execution_rows: List[models.Execution] = []
        total_fees = Decimal("0")
        for exec_record in result.executions:
            execution_rows.extend(self._persist_execution_pair(db, exec_record))
            fees = self.fee_service.calculate(payload.side, exec_record.quantity, exec_record.price)
            total_fees += fees.total

        # --- Phase 4: release any remaining frozen amount ---
        filled_qty = sum(e.quantity for e in result.executions)
        total_fill_cost = sum(e.quantity * e.price for e in result.executions)
        unfilled_qty = qty - filled_qty

        if payload.side == OrderSide.BUY:
            if result.resting_order is None and price > 0:
                # Frozen: qty*limit + estimated_fees. Consumed: fill_cost + actual_fees.
                estimated_fees = self.fee_service.calculate(OrderSide.BUY, qty, price)
                release_amount = (qty * price + estimated_fees.total) - (total_fill_cost + total_fees)
                if release_amount > 0:
                    crud.release_balance(db, account=account, amount=release_amount)
        else:
            if result.resting_order is None and unfilled_qty > 0:
                crud.release_position(db, account=account, symbol=payload.symbol, quantity=unfilled_qty)

        db.refresh(order)

        # Emit fill event if any executions occurred
        if result.executions:
            self.event_store.append(
                db,
                order_id=order.order_id,
                account_id=payload.account_id,
                event_type="matched",
                symbol=payload.symbol,
                side=payload.side.value,
                quantity=str(filled_qty),
                price=str(result.executions[0].price),
                filled_quantity=str(order.filled_quantity),
                status_before=OrderStatus.PENDING.value,
                status_after=order.status,
                details={"execution_count": len(result.executions), "total_fees": str(total_fees)},
            )

        db.commit()

        executions_schema = [
            ExecutionSchema.model_validate(e, from_attributes=True) for e in execution_rows if e.order_id == order.id
        ]
        return order, executions_schema

    def cancel_order(self, db: Session, order_id: str) -> models.Order:
        """Cancel a live order, release frozen collateral, and remove from book."""

        order = crud.get_order_by_order_id(db, order_id)
        if not order:
            raise BrokerError(f"order {order_id} not found", status_code=404)
        if order.status in {OrderStatus.FILLED.value, OrderStatus.CANCELLED.value}:
            raise BrokerError(f"order {order_id} cannot be cancelled", status_code=400)

        # Release unfilled frozen amount
        remaining = Decimal(order.quantity) - Decimal(order.filled_quantity or 0)
        if remaining > 0:
            if order.side == OrderSide.BUY.value and order.price:
                crud.release_balance(
                    db, account=order.account, amount=remaining * Decimal(order.price)
                )
            elif order.side == OrderSide.SELL.value:
                crud.release_position(
                    db, account=order.account, symbol=order.symbol, quantity=remaining
                )

        prev_status = order.status
        order = crud.update_order(db, order=order, status=OrderStatus.CANCELLED.value)
        self.matching_engine.cancel_order(order_id)

        # Emit cancel event
        self.event_store.append(
            db,
            order_id=order.order_id,
            account_id=order.account.account_id,
            event_type="cancelled",
            symbol=order.symbol,
            side=order.side,
            quantity=str(order.quantity),
            price=str(order.price) if order.price else None,
            filled_quantity=str(order.filled_quantity),
            status_before=prev_status,
            status_after=OrderStatus.CANCELLED.value,
            details={"remaining_cancelled": str(remaining)},
        )
        db.commit()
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
        """Persist executions for both sides and settle cash/positions."""

        persisted: List[models.Execution] = []
        for oid, side in ((exec_record.buy_order_id, OrderSide.BUY), (exec_record.sell_order_id, OrderSide.SELL)):
            order = crud.get_order_by_order_id(db, oid)
            if order is None:
                logger.warning("execution_references_missing_order", order_id=oid)
                continue

            fees = self.fee_service.calculate(side, exec_record.quantity, exec_record.price)
            trade_amount = exec_record.quantity * exec_record.price
            net_amount = trade_amount - fees.total if side == OrderSide.SELL else -(trade_amount + fees.total)

            execution_row = crud.create_execution(
                db,
                order=order,
                account=order.account,
                symbol=order.symbol,
                side=side.value,
                quantity=exec_record.quantity,
                price=exec_record.price,
                commission=fees.commission,
                stamp_tax=fees.stamp_tax,
                transfer_fee=fees.transfer_fee,
                net_amount=net_amount,
            )
            persisted.append(execution_row)
            self._apply_fill(db, order, side, exec_record.quantity, exec_record.price, fees)
        return persisted

    def _apply_fill(
        self,
        db: Session,
        order: models.Order,
        side: OrderSide,
        quantity: Decimal,
        price: Decimal,
        fees,
    ) -> None:
        """Update order state, settle frozen collateral, and update positions."""

        filled_qty = Decimal(order.filled_quantity or 0) + Decimal(quantity)
        status = OrderStatus.FILLED.value if filled_qty >= order.quantity else OrderStatus.PARTIALLY_FILLED.value
        crud.update_order(db, order=order, filled_quantity=filled_qty, status=status)

        qty = Decimal(quantity)
        px = Decimal(price)
        fill_cost = qty * px

        if side == OrderSide.BUY:
            # Buyer: consume frozen cash (trade + fees), receive position
            crud.consume_frozen_balance(db, account=order.account, amount=fill_cost + fees.total)
            position = crud.ensure_position(db, account=order.account, symbol=order.symbol)
            total_cost = position.average_price * position.quantity + px * qty
            new_qty = position.quantity + qty
            avg_price = total_cost / new_qty if new_qty > 0 else Decimal("0")
            # T+1: increase total quantity but NOT available_quantity.
            # Bought shares become available after end-of-day settlement.
            crud.update_position(
                db,
                position=position,
                quantity=new_qty,
                average_price=avg_price,
                market_value=new_qty * px,
            )
        else:
            # Seller: consume frozen position, receive cash minus fees
            crud.consume_frozen_position(db, account=order.account, symbol=order.symbol, quantity=qty)
            crud.credit_balance(db, account=order.account, amount=fill_cost - fees.total)
