"""Tests for reconciliation service."""
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from minibroker.core.services import ReconciliationService
from minibroker.database import crud, models


@pytest.fixture()
def db_session() -> Session:
    """Provide a fresh in-memory database session per test."""

    engine = create_engine("sqlite:///:memory:", future=True)
    models.Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with TestingSession() as session:
        yield session


def test_reconciliation_calculates_pnl(db_session: Session):
    recon = ReconciliationService()

    account = crud.create_account(db_session, account_id="acct-1", name="Account One")
    # Seed balances to reflect deposit + pnl
    crud.update_account_balances(
        db_session,
        account=account,
        available_balance=Decimal("1010"),
        frozen_balance=Decimal("0"),
        total_equity=Decimal("1010"),
    )
    crud.create_cash_flow(
        db_session,
        account=account,
        flow_type="deposit",
        amount=Decimal("1000"),
        balance_after=Decimal("1000"),
    )

    position = crud.ensure_position(db_session, account=account, symbol="ABC")
    crud.update_position(
        db_session,
        position=position,
        quantity=Decimal("15"),
        available_quantity=Decimal("15"),
        average_price=Decimal("10"),
        market_value=Decimal("150"),
    )

    order = crud.create_order(
        db_session,
        account=account,
        symbol="ABC",
        side="sell",
        order_type="limit",
        quantity=Decimal("5"),
        price=Decimal("12"),
        time_in_force="day",
        valid_until=None,
    )
    crud.create_execution(
        db_session,
        order=order,
        account=account,
        symbol="ABC",
        side="sell",
        quantity=Decimal("5"),
        price=Decimal("12"),
    )

    record = recon.reconcile(db_session, account_id=account.account_id)
    assert record.net_trade_pnl == Decimal("10")
    assert record.net_deposit == Decimal("1000")
    assert record.cash_closing == Decimal("1010")
    assert record.is_balanced is True
