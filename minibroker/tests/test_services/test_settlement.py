"""Tests for T+1 settlement logic."""
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from minibroker.core.exceptions import BrokerError
from minibroker.core.services.settlement import SettlementService
from minibroker.database import crud, models


@pytest.fixture()
def db_session() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    models.Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with TestingSession() as session:
        yield session


@pytest.fixture()
def test_account(db_session):
    return crud.create_account(db_session, account_id="test-acc", name="Test Account")


def test_buy_does_not_increase_available(db_session, test_account):
    """Buying shares should increase total quantity but NOT available_quantity."""
    svc = SettlementService()

    position = crud.ensure_position(db_session, account=test_account, symbol="AAPL")
    crud.update_position(
        db_session,
        position=position,
        quantity=Decimal("100"),
        available_quantity=Decimal("100"),
        average_price=Decimal("150"),
    )
    db_session.flush()

    svc.apply_buy_fill(db_session, position, Decimal("50"))

    assert position.quantity == Decimal("150")
    assert position.available_quantity == Decimal("100")  # unchanged!


def test_sell_decreases_both(db_session, test_account):
    """Selling should decrease both total and available quantity."""
    svc = SettlementService()

    position = crud.ensure_position(db_session, account=test_account, symbol="AAPL")
    crud.update_position(
        db_session,
        position=position,
        quantity=Decimal("100"),
        available_quantity=Decimal("100"),
        average_price=Decimal("150"),
    )
    db_session.flush()

    svc.apply_sell_fill(db_session, position, Decimal("30"))

    assert position.quantity == Decimal("70")
    assert position.available_quantity == Decimal("70")


def test_settle_all_makes_shares_available(db_session, test_account):
    """Settlement should make all unsettled shares available."""
    svc = SettlementService()

    position = crud.ensure_position(db_session, account=test_account, symbol="AAPL")
    crud.update_position(
        db_session,
        position=position,
        quantity=Decimal("100"),
        available_quantity=Decimal("50"),
        average_price=Decimal("150"),
    )
    db_session.flush()

    settled = svc.settle_all(db_session)
    assert settled == 1
    assert position.quantity == Decimal("100")
    assert position.available_quantity == Decimal("100")


def test_settle_skips_already_settled(db_session, test_account):
    """Positions where available == total should be skipped."""
    svc = SettlementService()

    position = crud.ensure_position(db_session, account=test_account, symbol="AAPL")
    crud.update_position(
        db_session,
        position=position,
        quantity=Decimal("100"),
        available_quantity=Decimal("100"),
    )
    db_session.flush()

    settled = svc.settle_all(db_session)
    assert settled == 0


def test_check_sell_available_passes(db_session, test_account):
    """Should not raise when sufficient available shares."""
    svc = SettlementService()

    position = crud.ensure_position(db_session, account=test_account, symbol="AAPL")
    crud.update_position(
        db_session,
        position=position,
        quantity=Decimal("100"),
        available_quantity=Decimal("100"),
    )
    db_session.flush()

    svc.check_sell_available(db_session, test_account, "AAPL", Decimal("50"))


def test_check_sell_available_fails(db_session, test_account):
    """Should raise when insufficient available shares (T+1 frozen)."""
    svc = SettlementService()

    position = crud.ensure_position(db_session, account=test_account, symbol="AAPL")
    crud.update_position(
        db_session,
        position=position,
        quantity=Decimal("100"),
        available_quantity=Decimal("50"),
    )
    db_session.flush()

    with pytest.raises(BrokerError, match="available"):
        svc.check_sell_available(db_session, test_account, "AAPL", Decimal("80"))


def test_t1_lifecycle(db_session, test_account):
    """Full T+1 lifecycle: buy → can't sell all → settle → can sell."""
    svc = SettlementService()

    position = crud.ensure_position(db_session, account=test_account, symbol="AAPL")
    crud.update_position(
        db_session,
        position=position,
        quantity=Decimal("100"),
        available_quantity=Decimal("100"),
        average_price=Decimal("150"),
    )
    db_session.flush()

    # Buy 50 more → total=150, available=100
    svc.apply_buy_fill(db_session, position, Decimal("50"))
    assert position.quantity == Decimal("150")
    assert position.available_quantity == Decimal("100")

    # Try to sell 120 → fails
    with pytest.raises(BrokerError):
        svc.check_sell_available(db_session, test_account, "AAPL", Decimal("120"))

    # Settlement
    svc.settle_all(db_session)
    assert position.available_quantity == Decimal("150")

    # Now can sell 120
    svc.check_sell_available(db_session, test_account, "AAPL", Decimal("120"))
