"""Tests for IOC and FOK order types."""
from decimal import Decimal

from minibroker.core.models.trade import OrderSide, OrderType
from minibroker.core.services.matching import MatchingEngine


def _submit(engine: MatchingEngine, side: OrderSide, price: str, qty: str, oid: str, tif: str = "day"):
    return engine.submit_order(
        order_id=oid,
        account_id="test",
        symbol="AAPL",
        side=side,
        order_type=OrderType.LIMIT,
        quantity=Decimal(qty),
        price=Decimal(price),
        time_in_force=tif,
    )


def test_ioc_fills_available_and_cancels_rest():
    """IOC should fill what's possible and not rest the remainder."""
    engine = MatchingEngine()
    _submit(engine, OrderSide.SELL, "100", "50", "s1")

    result = _submit(engine, OrderSide.BUY, "100", "100", "b1", tif="ioc")
    assert len(result.executions) == 1
    assert result.executions[0].quantity == Decimal("50")
    assert result.resting_order is None  # unfilled 50 should NOT rest


def test_ioc_no_match_when_no_liquidity():
    """IOC with no matching liquidity should cancel immediately."""
    engine = MatchingEngine()
    result = _submit(engine, OrderSide.BUY, "100", "100", "b1", tif="ioc")
    assert result.executions == []
    assert result.resting_order is None


def test_fok_fills_completely_when_liquidity_available():
    """FOK should fill completely when enough liquidity exists."""
    engine = MatchingEngine()
    _submit(engine, OrderSide.SELL, "100", "100", "s1")

    result = _submit(engine, OrderSide.BUY, "100", "100", "b1", tif="fok")
    assert len(result.executions) == 1
    assert result.executions[0].quantity == Decimal("100")
    assert result.resting_order is None


def test_fok_cancels_entirely_when_insufficient_liquidity():
    """FOK should cancel entirely when not enough liquidity exists."""
    engine = MatchingEngine()
    _submit(engine, OrderSide.SELL, "100", "50", "s1")

    result = _submit(engine, OrderSide.BUY, "100", "100", "b1", tif="fok")
    assert result.executions == []
    assert result.resting_order is None


def test_fok_cancels_when_price_wont_cross():
    """FOK should cancel when price doesn't cross."""
    engine = MatchingEngine()
    _submit(engine, OrderSide.SELL, "100", "100", "s1")

    result = _submit(engine, OrderSide.BUY, "90", "100", "b1", tif="fok")
    assert result.executions == []
    assert result.resting_order is None


def test_day_order_still_rests():
    """DAY orders should still rest unfilled quantity (regression check)."""
    engine = MatchingEngine()
    _submit(engine, OrderSide.SELL, "100", "50", "s1")

    result = _submit(engine, OrderSide.BUY, "100", "100", "b1", tif="day")
    assert len(result.executions) == 1
    assert result.executions[0].quantity == Decimal("50")
    assert result.resting_order is not None
    assert result.resting_order.remaining == Decimal("50")
