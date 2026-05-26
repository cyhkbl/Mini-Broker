"""Idempotency tests for cl_ord_id."""
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from minibroker.core.models.trade import OrderCreate, OrderSide, OrderStatus, OrderType
from minibroker.core.services import MatchingEngine, TradingService
from minibroker.database import crud, models


@pytest.fixture()
def db_session() -> Session:
    """Provide a fresh in-memory database session per test."""
    engine = create_engine("sqlite:///:memory:", future=True)
    models.Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with TestingSession() as session:
        yield session


def _fund_buyer(db: Session, account_id: str) -> models.Account:
    acct = crud.create_account(db, account_id=account_id, name=f"Buyer {account_id}")
    crud.update_account_balances(db, account=acct, available_balance=Decimal("100000"), total_equity=Decimal("100000"))
    return acct


def test_duplicate_cl_ord_id_returns_existing(db_session: Session):
    """Submitting the same cl_ord_id twice should return the existing order."""

    service = TradingService()
    _fund_buyer(db_session, "buyer-1")

    payload = OrderCreate(
        account_id="buyer-1",
        symbol="AAPL",
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=Decimal("10"),
        price=Decimal("100"),
        cl_ord_id="my-order-001",
    )

    order1, execs1 = service.submit_order(db_session, payload)
    order2, execs2 = service.submit_order(db_session, payload)

    assert order1.order_id == order2.order_id
    assert order1.cl_ord_id == "my-order-001"


def test_different_cl_ord_ids_create_separate_orders(db_session: Session):
    """Different cl_ord_ids should create different orders."""

    service = TradingService()
    _fund_buyer(db_session, "buyer-1")

    for i in range(2):
        payload = OrderCreate(
            account_id="buyer-1",
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            quantity=Decimal("10"),
            price=Decimal("100"),
            cl_ord_id=f"order-{i}",
        )
        service.submit_order(db_session, payload)

    orders = crud.list_orders(db_session)
    assert len(orders) == 2


def test_no_cl_ord_id_always_creates(db_session: Session):
    """Orders without cl_ord_id should always create new orders."""

    service = TradingService()
    _fund_buyer(db_session, "buyer-1")

    payload = OrderCreate(
        account_id="buyer-1",
        symbol="AAPL",
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=Decimal("10"),
        price=Decimal("100"),
    )

    service.submit_order(db_session, payload)
    service.submit_order(db_session, payload)

    orders = crud.list_orders(db_session)
    assert len(orders) == 2
