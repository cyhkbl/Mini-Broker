"""Trading service integration tests with in-memory SQLite."""
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from minibroker.core.models.trade import OrderCreate, OrderSide, OrderStatus, OrderType
from minibroker.core.services import FeeService, MatchingEngine, TradingService
from minibroker.database import crud, models


@pytest.fixture()
def db_session() -> Session:
    """Provide a fresh in-memory database session per test."""

    engine = create_engine("sqlite:///:memory:", future=True)
    models.Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with TestingSession() as session:
        yield session


def _fund_buyer(db: Session, account_id: str, balance: Decimal = Decimal("100000")) -> models.Account:
    """Create a buyer account with available balance."""
    acct = crud.create_account(db, account_id=account_id, name=f"Buyer {account_id}")
    crud.update_account_balances(db, account=acct, available_balance=balance, total_equity=balance)
    return acct


def _fund_seller(db: Session, account_id: str, symbol: str, qty: Decimal) -> models.Account:
    """Create a seller account with pre-existing position."""
    acct = crud.create_account(db, account_id=account_id, name=f"Seller {account_id}")
    pos = crud.ensure_position(db, account=acct, symbol=symbol)
    crud.update_position(db, position=pos, quantity=qty, available_quantity=qty, average_price=Decimal("5"), market_value=qty * 5)
    return acct


def test_order_submission_and_execution(db_session: Session):
    matching_engine = MatchingEngine()
    fee_service = FeeService()
    service = TradingService(matching_engine=matching_engine, fee_service=fee_service)

    buyer = _fund_buyer(db_session, "buyer-1")
    seller = _fund_seller(db_session, "seller-1", "AAPL", Decimal("100"))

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

    # Seller received proceeds minus fees: 300 - sell_fees
    sell_fees = fee_service.calculate(OrderSide.SELL, Decimal("30"), Decimal("10"))
    db_session.refresh(seller)
    assert seller.available_balance == Decimal("300") - sell_fees.total

    # Seller position: 100 total, 30 sold, 70 still resting (frozen)
    seller_pos = crud.get_position(db_session, account=seller, symbol="AAPL")
    assert seller_pos.quantity == Decimal("70")
    assert seller_pos.available_quantity == Decimal("0")  # 70 frozen in resting order

    # Buyer fully filled at $10: frozen is released, net cost = fill + buy_fees
    buy_fees = fee_service.calculate(OrderSide.BUY, Decimal("30"), Decimal("10"))
    db_session.refresh(buyer)
    assert buyer.frozen_balance == Decimal("0")
    expected_buyer_balance = Decimal("100000") - Decimal("300") - buy_fees.total
    assert buyer.available_balance == expected_buyer_balance

    # Executions persisted for both sides
    all_execs = service.list_executions(db_session)
    assert len(all_execs) == 2


def test_cancel_removes_order_from_book(db_session: Session):
    """Cancelled orders must not be matched (ghost order bug regression)."""

    matching_engine = MatchingEngine()
    service = TradingService(matching_engine=matching_engine)

    seller = _fund_seller(db_session, "seller-2", "XYZ", Decimal("100"))
    buyer = _fund_buyer(db_session, "buyer-2")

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

    # Seller's position should be fully released
    db_session.refresh(seller)
    seller_pos = crud.get_position(db_session, account=seller, symbol="XYZ")
    assert seller_pos.available_quantity == Decimal("100")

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


def test_insufficient_balance_rejects_buy(db_session: Session):
    """Buy order with insufficient balance should be rejected."""

    service = TradingService()
    poor_buyer = crud.create_account(db_session, account_id="poor", name="Poor")
    # available_balance defaults to 0

    payload = OrderCreate(
        account_id="poor",
        symbol="AAPL",
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=Decimal("100"),
        price=Decimal("50"),
    )
    with pytest.raises(Exception, match="insufficient"):
        service.submit_order(db_session, payload)


def test_insufficient_position_rejects_sell(db_session: Session):
    """Sell order without shares should be rejected."""

    service = TradingService()
    empty_seller = crud.create_account(db_session, account_id="empty", name="Empty")

    payload = OrderCreate(
        account_id="empty",
        symbol="AAPL",
        side=OrderSide.SELL,
        order_type=OrderType.LIMIT,
        quantity=Decimal("100"),
        price=Decimal("50"),
    )
    with pytest.raises(Exception, match="insufficient"):
        service.submit_order(db_session, payload)
