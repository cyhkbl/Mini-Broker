"""CRUD operations for accounts, balances, positions, and cash flows."""
from __future__ import annotations

from decimal import Decimal
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from minibroker.core.exceptions import BrokerError
from minibroker.database import models


def create_account(db: Session, *, account_id: str, name: str, currency: str = "USD") -> models.Account:
    """Create a new brokerage account."""

    account = models.Account(
        account_id=account_id,
        name=name,
        currency=currency,
        available_balance=Decimal("0"),
        frozen_balance=Decimal("0"),
        total_equity=Decimal("0"),
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def get_account_by_code(db: Session, account_code: str) -> Optional[models.Account]:
    """Fetch an account by external account_id."""

    stmt = select(models.Account).where(models.Account.account_id == account_code)
    return db.scalar(stmt)


def list_accounts(db: Session, *, limit: int = 100, offset: int = 0) -> List[models.Account]:
    """Return paginated accounts."""

    stmt = select(models.Account).offset(offset).limit(limit)
    return list(db.scalars(stmt).all())


def update_account_balances(
    db: Session,
    *,
    account: models.Account,
    available_balance: Optional[Decimal] = None,
    frozen_balance: Optional[Decimal] = None,
    total_equity: Optional[Decimal] = None,
) -> models.Account:
    """Update account balances."""

    if available_balance is not None:
        account.available_balance = available_balance
    if frozen_balance is not None:
        account.frozen_balance = frozen_balance
    if total_equity is not None:
        account.total_equity = total_equity
    db.add(account)
    db.flush()
    return account


def create_cash_flow(
    db: Session,
    *,
    account: models.Account,
    flow_type: str,
    amount: Decimal,
    currency: str = "USD",
    description: Optional[str] = None,
    balance_after: Optional[Decimal] = None,
) -> models.CashFlow:
    """Record a cash flow entry for an account."""

    entry = models.CashFlow(
        account_id=account.id,
        flow_type=flow_type,
        amount=amount,
        currency=currency,
        description=description,
        balance_after=balance_after,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def list_cash_flows(
    db: Session, *, account: models.Account, limit: int = 100, offset: int = 0
) -> List[models.CashFlow]:
    """List cash flows for an account."""

    stmt = (
        select(models.CashFlow)
        .where(models.CashFlow.account_id == account.id)
        .order_by(models.CashFlow.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


# ── Balance freeze / release / consume ──────────────────────────────────


def freeze_balance(db: Session, *, account: models.Account, amount: Decimal) -> None:
    """Move *amount* from available_balance to frozen_balance.

    Raises BrokerError(400) if insufficient available balance.
    """

    if amount <= 0:
        return
    if account.available_balance < amount:
        raise BrokerError(
            f"insufficient available balance: have {account.available_balance}, need {amount}",
            status_code=400,
        )
    account.available_balance -= amount
    account.frozen_balance += amount
    db.add(account)
    db.flush()


def release_balance(db: Session, *, account: models.Account, amount: Decimal) -> None:
    """Move *amount* from frozen_balance back to available_balance."""

    if amount <= 0:
        return
    account.frozen_balance -= amount
    account.available_balance += amount
    db.add(account)
    db.flush()


def consume_frozen_balance(db: Session, *, account: models.Account, amount: Decimal) -> None:
    """Permanently consume frozen balance (e.g. on order fill).

    Reduces frozen_balance and total_equity.  Does NOT touch available_balance.
    """

    if amount <= 0:
        return
    account.frozen_balance -= amount
    account.total_equity -= amount
    db.add(account)
    db.flush()


def credit_balance(db: Session, *, account: models.Account, amount: Decimal) -> None:
    """Credit available balance and total equity (e.g. seller receives proceeds)."""

    if amount <= 0:
        return
    account.available_balance += amount
    account.total_equity += amount
    db.add(account)
    db.flush()
