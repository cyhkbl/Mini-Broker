"""Tests for TWAP/VWAP algorithmic orders."""
from decimal import Decimal

from minibroker.core.models.trade import OrderSide
from minibroker.core.services.algo import AlgoService


def _setup_engine_with_liquidity():
    """Create algo service with resting sell liquidity."""
    from minibroker.core.services.matching import MatchingEngine, OrderType
    engine = MatchingEngine()
    # Rest some sell orders
    engine.submit_order(
        order_id="s1", account_id="seller", symbol="AAPL",
        side=OrderSide.SELL, order_type=OrderType.LIMIT,
        quantity=Decimal("1000"), price=Decimal("100"),
        time_in_force="day",
    )
    return AlgoService(matching_engine=engine)


def test_twap_creates_equal_slices():
    """TWAP should split quantity equally across slices."""
    svc = AlgoService()
    order = svc.create_twap(
        symbol="AAPL",
        side=OrderSide.BUY,
        total_quantity=Decimal("100"),
        price=Decimal("100"),
        num_slices=5,
    )
    assert order.num_slices == 5
    assert len(order.slices) == 5
    total = sum(s.quantity for s in order.slices)
    assert total == Decimal("100")


def test_twap_handles_remainder():
    """TWAP should put remainder in last slice."""
    svc = AlgoService()
    order = svc.create_twap(
        symbol="AAPL",
        side=OrderSide.BUY,
        total_quantity=Decimal("100"),
        price=Decimal("100"),
        num_slices=3,
    )
    # 100 / 3 = 33.33, last slice = 33.34
    assert order.slices[0].quantity == Decimal("33.33")
    assert order.slices[1].quantity == Decimal("33.33")
    assert order.slices[2].quantity == Decimal("33.34")
    total = sum(s.quantity for s in order.slices)
    assert total == Decimal("100")


def test_vwap_weighted_by_volume():
    """VWAP should split quantity proportional to volume profile."""
    svc = AlgoService()
    order = svc.create_vwap(
        symbol="AAPL",
        side=OrderSide.BUY,
        total_quantity=Decimal("100"),
        price=Decimal("100"),
        volume_profile=[Decimal("10"), Decimal("20"), Decimal("30"), Decimal("40")],
    )
    assert order.num_slices == 4
    total = sum(s.quantity for s in order.slices)
    assert total == Decimal("100")
    # Higher volume = more allocation
    assert order.slices[3].quantity > order.slices[0].quantity


def test_execute_all_pending():
    """Execute all pending slices."""
    svc = _setup_engine_with_liquidity()
    order = svc.create_twap(
        symbol="AAPL",
        side=OrderSide.BUY,
        total_quantity=Decimal("50"),
        price=Decimal("100"),
        num_slices=5,
    )

    results = svc.execute_all_pending(order.algo_order_id)
    assert len(results) == 5

    updated = svc.get_algo_order(order.algo_order_id)
    assert updated.status == "completed"
    assert updated.filled_quantity == Decimal("50")


def test_cancel_algo():
    """Cancel should mark all pending slices as cancelled."""
    svc = AlgoService()
    order = svc.create_twap(
        symbol="AAPL",
        side=OrderSide.BUY,
        total_quantity=Decimal("100"),
        price=Decimal("100"),
        num_slices=5,
    )

    assert svc.cancel_algo(order.algo_order_id) is True
    updated = svc.get_algo_order(order.algo_order_id)
    assert updated.status == "cancelled"
    assert all(s.status == "cancelled" for s in updated.slices)
