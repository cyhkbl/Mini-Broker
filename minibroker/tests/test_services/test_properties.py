"""Property-based tests using Hypothesis."""
from decimal import Decimal

import hypothesis.strategies as st
from hypothesis import given, settings

from minibroker.core.models.trade import OrderSide, OrderType
from minibroker.core.services.matching import MatchingEngine


# Strategies for generating valid order parameters
prices = st.decimals(min_value=Decimal("0.01"), max_value=Decimal("10000"), places=2)
quantities = st.decimals(min_value=Decimal("1"), max_value=Decimal("10000"), places=0)
sides = st.sampled_from([OrderSide.BUY, OrderSide.SELL])


def _submit(engine: MatchingEngine, side: OrderSide, price: Decimal, qty: Decimal, oid: str):
    return engine.submit_order(
        order_id=oid,
        account_id="test",
        symbol="SYM",
        side=side,
        order_type=OrderType.LIMIT,
        quantity=qty,
        price=price,
        time_in_force="day",
    )


@given(price=prices, qty=quantities)
@settings(max_examples=100)
def test_single_order_always_rests(price, qty):
    """A single order with no counterparty should always rest in the book."""
    engine = MatchingEngine()
    result = _submit(engine, OrderSide.BUY, price, qty, "b1")
    assert result.resting_order is not None
    assert result.executions == []


@given(sell_price=prices, buy_price=prices, sell_qty=quantities, buy_qty=quantities)
@settings(max_examples=100)
def test_buy_crossing_sell_produces_execution(sell_price, buy_price, sell_qty, buy_qty):
    """When buy price >= sell price, an execution should occur."""
    # Ensure buy crosses sell
    assume_buy_crosses = buy_price >= sell_price
    if not assume_buy_crosses:
        return

    engine = MatchingEngine()
    _submit(engine, OrderSide.SELL, sell_price, sell_qty, "s1")
    result = _submit(engine, OrderSide.BUY, buy_price, buy_qty, "b1")

    assert len(result.executions) >= 1
    # Execution price should be the resting order's price (price-time priority)
    assert result.executions[0].price == sell_price


@given(sell_qty=quantities, buy_qty=quantities)
@settings(max_examples=100)
def test_fill_quantity_never_exceeds_either_order(sell_qty, buy_qty):
    """Fill quantity should be min of buy and sell quantities."""
    engine = MatchingEngine()
    _submit(engine, OrderSide.SELL, Decimal("100"), sell_qty, "s1")
    result = _submit(engine, OrderSide.BUY, Decimal("100"), buy_qty, "b1")

    if result.executions:
        total_filled = sum(e.quantity for e in result.executions)
        assert total_filled <= sell_qty
        assert total_filled <= buy_qty


@given(price=prices, qty=quantities)
@settings(max_examples=100)
def test_cancel_removes_order(price, qty):
    """Cancelling an order should remove it from the book."""
    engine = MatchingEngine()
    result = _submit(engine, OrderSide.BUY, price, qty, "b1")
    assert result.resting_order is not None

    cancelled = engine.cancel_order("b1")
    assert cancelled is True

    # Should not match against the cancelled order
    result2 = _submit(engine, OrderSide.SELL, price, qty, "s1")
    assert result2.executions == []
