"""CRUD operations for orders and executions."""
from __future__ import annotations

from decimal import Decimal
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from minibroker.database import models
from minibroker.utils.helpers import generate_id


def create_order(
    db: Session,
    *,
    account: models.Account,
    symbol: str,
    side: str,
    order_type: str,
    quantity: Decimal,
    price: Optional[Decimal],
    time_in_force: str,
    valid_until=None,
    order_id: Optional[str] = None,
    cl_ord_id: Optional[str] = None,
    status: str = "pending",
) -> models.Order:
    """Create a new order row."""

    order = models.Order(
        order_id=order_id or generate_id("ord"),
        cl_ord_id=cl_ord_id,
        account_id=account.id,
        symbol=symbol,
        side=side,
        order_type=order_type,
        quantity=quantity,
        price=price,
        time_in_force=time_in_force,
        valid_until=valid_until,
        status=status,
        filled_quantity=Decimal("0"),
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


def get_order_by_cl_ord_id(db: Session, account_id: int, cl_ord_id: str) -> Optional[models.Order]:
    """Fetch an order by account + client order ID for idempotency."""

    stmt = select(models.Order).where(
        models.Order.account_id == account_id,
        models.Order.cl_ord_id == cl_ord_id,
    )
    return db.scalar(stmt)


def get_order_by_order_id(db: Session, order_code: str) -> Optional[models.Order]:
    """Fetch an order by its public order_id."""

    stmt = select(models.Order).where(models.Order.order_id == order_code)
    return db.scalar(stmt)


def list_orders(
    db: Session,
    *,
    account: Optional[models.Account] = None,
    symbol: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[models.Order]:
    """List orders with optional filters."""

    stmt = select(models.Order)
    if account:
        stmt = stmt.where(models.Order.account_id == account.id)
    if symbol:
        stmt = stmt.where(models.Order.symbol == symbol)
    if status:
        stmt = stmt.where(models.Order.status == status)
    stmt = stmt.order_by(models.Order.created_at.desc()).offset(offset).limit(limit)
    return list(db.scalars(stmt).all())


def update_order(
    db: Session,
    *,
    order: models.Order,
    status: Optional[str] = None,
    filled_quantity: Optional[Decimal] = None,
) -> models.Order:
    """Update order status and filled quantity."""

    if status is not None:
        order.status = status
    if filled_quantity is not None:
        order.filled_quantity = filled_quantity
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


def create_execution(
    db: Session,
    *,
    order: models.Order,
    account: models.Account,
    symbol: str,
    side: str,
    quantity: Decimal,
    price: Decimal,
    commission: Decimal = Decimal("0"),
    stamp_tax: Decimal = Decimal("0"),
    transfer_fee: Decimal = Decimal("0"),
    net_amount: Decimal = Decimal("0"),
    execution_id: Optional[str] = None,
) -> models.Execution:
    """Insert a new execution fill for an order."""

    exec_row = models.Execution(
        execution_id=execution_id or generate_id("exec"),
        order_id=order.id,
        account_id=account.id,
        symbol=symbol,
        side=side,
        quantity=quantity,
        price=price,
        commission=commission,
        stamp_tax=stamp_tax,
        transfer_fee=transfer_fee,
        net_amount=net_amount,
    )
    db.add(exec_row)
    db.commit()
    db.refresh(exec_row)
    return exec_row


def list_executions(
    db: Session,
    *,
    account: Optional[models.Account] = None,
    order: Optional[models.Order] = None,
    symbol: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[models.Execution]:
    """List executions with optional filters."""

    stmt = select(models.Execution)
    if account:
        stmt = stmt.where(models.Execution.account_id == account.id)
    if order:
        stmt = stmt.where(models.Execution.order_id == order.id)
    if symbol:
        stmt = stmt.where(models.Execution.symbol == symbol)
    stmt = stmt.order_by(models.Execution.executed_at.desc()).offset(offset).limit(limit)
    return list(db.scalars(stmt).all())
