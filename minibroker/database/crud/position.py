"""CRUD helpers for positions."""
from __future__ import annotations

from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from minibroker.core.exceptions import BrokerError
from minibroker.database import models


def get_position(db: Session, *, account: models.Account, symbol: str) -> Optional[models.Position]:
    """Fetch a position by account and symbol."""

    stmt = select(models.Position).where(
        models.Position.account_id == account.id,
        models.Position.symbol == symbol,
    )
    return db.scalar(stmt)


def ensure_position(db: Session, *, account: models.Account, symbol: str) -> models.Position:
    """Fetch or create a position for the account/symbol pair."""

    position = get_position(db, account=account, symbol=symbol)
    if position is None:
        position = models.Position(
            account_id=account.id,
            symbol=symbol,
            quantity=Decimal("0"),
            available_quantity=Decimal("0"),
            average_price=Decimal("0"),
            market_value=Decimal("0"),
        )
        db.add(position)
        db.commit()
        db.refresh(position)
    return position


def update_position(
    db: Session,
    *,
    position: models.Position,
    quantity: Optional[Decimal] = None,
    available_quantity: Optional[Decimal] = None,
    average_price: Optional[Decimal] = None,
    market_value: Optional[Decimal] = None,
) -> models.Position:
    """Update position quantities and valuation."""

    if quantity is not None:
        position.quantity = quantity
    if available_quantity is not None:
        position.available_quantity = available_quantity
    if average_price is not None:
        position.average_price = average_price
    if market_value is not None:
        position.market_value = market_value
    db.add(position)
    db.flush()
    return position


# ── Position freeze / release / consume ─────────────────────────────────


def freeze_position(db: Session, *, account: models.Account, symbol: str, quantity: Decimal) -> None:
    """Reduce available_quantity to reserve shares for a pending sell.

    Raises BrokerError(400) if insufficient available quantity.
    """

    if quantity <= 0:
        return
    position = ensure_position(db, account=account, symbol=symbol)
    if position.available_quantity < quantity:
        raise BrokerError(
            f"insufficient available position for {symbol}: have {position.available_quantity}, need {quantity}",
            status_code=400,
        )
    position.available_quantity -= quantity
    db.add(position)
    db.flush()


def release_position(db: Session, *, account: models.Account, symbol: str, quantity: Decimal) -> None:
    """Return frozen shares back to available_quantity."""

    if quantity <= 0:
        return
    position = ensure_position(db, account=account, symbol=symbol)
    position.available_quantity += quantity
    db.add(position)
    db.flush()


def consume_frozen_position(db: Session, *, account: models.Account, symbol: str, quantity: Decimal) -> None:
    """Permanently reduce both quantity and available_quantity (shares sold)."""

    if quantity <= 0:
        return
    position = ensure_position(db, account=account, symbol=symbol)
    position.quantity -= quantity
    position.available_quantity -= quantity
    if position.quantity < 0:
        position.quantity = Decimal("0")
    if position.available_quantity < 0:
        position.available_quantity = Decimal("0")
    db.add(position)
    db.flush()
