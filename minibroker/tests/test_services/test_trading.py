"""Trading service integration tests with in-memory SQLite."""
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


def test_order_submission_and_execution(db_session: Session):
    matching_engine = MatchingEngine()
    service = TradingService(matching_engine=matching_engine)

    # Create buyer and seller accounts
    buyer = crud.create_account(db_session, account_id="buyer-1", name="Buyer One")
    seller = crud.create_account(db_session, account_id="seller-1", name="Seller One")

    # Submit resting sell order
    sell_payload = OrderCreate(
        account_id=seller.account_id,
        symbol="AAPL",
        side=OrderSide.SELL,
        order_type=OrderType.LIMIT,
        quantity=Decimal("100"),
        price=Decimal("10"),
    )
    sell_order, sell_execs = service.submit_order(db_session, sell_payload)
    assert sell_order.status == OrderStatus.PENDING.value
    assert sell_execs == []

    # Submit buy order that crosses
    buy_payload = OrderCreate(
        account_id=buyer.account_id,
        symbol="AAPL",
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=Decimal("30"),
        price=Decimal("11"),
    )
    buy_order, buy_execs = service.submit_order(db_session, buy_payload)

    assert buy_order.status == OrderStatus.FILLED.value
    assert len(buy_execs) == 1
    assert buy_execs[0].price == Decimal("10")
    assert buy_execs[0].quantity == Decimal("30")

    # Seller order should now be partially filled
    refreshed_sell = crud.get_order_by_order_id(db_session, sell_order.order_id)
    assert refreshed_sell is not None
    assert refreshed_sell.filled_quantity == Decimal("30")
    assert refreshed_sell.status == OrderStatus.PARTIALLY_FILLED.value

    # Buyer position should reflect the fill
    buyer_position = crud.get_position(db_session, account=buyer, symbol="AAPL")
    assert buyer_position is not None
    assert buyer_position.quantity == Decimal("30")
    assert buyer_position.average_price == Decimal("10")

    # Executions persisted for both sides
    all_execs = service.list_executions(db_session)
    assert len(all_execs) == 2


def test_cancel_removes_order_from_book(db_session: Session):
    """Cancelled orders must not be matched (ghost order bug regression)."""

    matching_engine = MatchingEngine()
    service = TradingService(matching_engine=matching_engine)

    seller = crud.create_account(db_session, account_id="seller-2", name="Seller Two")
    buyer = crud.create_account(db_session, account_id="buyer-2", name="Buyer Two")

    # Rest a sell order
    sell_payload = OrderCreate(
        account_id=seller.account_id,
        symbol="XYZ",
        side=OrderSide.SELL,
        order_type=OrderType.LIMIT,
        quantity=Decimal("100"),
        price=Decimal("10"),
    )
    sell_order, _ = service.submit_order(db_session, sell_payload)
    assert sell_order.status == OrderStatus.PENDING.value

    # Cancel the sell order
    cancelled = service.cancel_order(db_session, sell_order.order_id)
    assert cancelled.status == OrderStatus.CANCELLED.value

    # Submit a buy order that would have crossed the cancelled sell
    buy_payload = OrderCreate(
        account_id=buyer.account_id,
        symbol="XYZ",
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=Decimal("50"),
        price=Decimal("11"),
    )
    buy_order, buy_execs = service.submit_order(db_session, buy_payload)

    # Should NOT match — the sell was cancelled
    assert buy_execs == []
    assert buy_order.status == OrderStatus.PENDING.value
