"""Tests for the in-memory matching engine."""
from decimal import Decimal

from minibroker.core.models.trade import OrderSide, OrderType
from minibroker.core.services.matching import MatchingEngine


def test_limit_order_matches_and_leaves_resting_order():
    engine = MatchingEngine()

    # Rest a sell order at 10.00
    result_rest = engine.submit_order(
        order_id="sell-1",
        account_id="acc-seller",
        symbol="XYZ",
        side=OrderSide.SELL,
        order_type=OrderType.LIMIT,
        quantity=Decimal("100"),
        price=Decimal("10"),
        time_in_force="day",
    )
    assert len(result_rest.executions) == 0
    assert result_rest.resting_order is not None

    # Incoming buy at 11.00 should cross at 10.00
    result_buy = engine.submit_order(
        order_id="buy-1",
        account_id="acc-buyer",
        symbol="XYZ",
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=Decimal("50"),
        price=Decimal("11"),
        time_in_force="day",
    )
    assert len(result_buy.executions) == 1
    exec_fill = result_buy.executions[0]
    assert exec_fill.price == Decimal("10")
    assert exec_fill.quantity == Decimal("50")
    assert result_buy.resting_order is None

    # Remaining resting order should now have 50 left
    best_ask = engine._book_for("XYZ").best_ask()
    assert best_ask is not None
    assert best_ask.remaining == Decimal("50")
