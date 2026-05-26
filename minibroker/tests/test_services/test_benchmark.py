"""Performance benchmarks for the matching engine."""
from decimal import Decimal

from minibroker.core.models.trade import OrderSide, OrderType
from minibroker.core.services.matching import MatchingEngine


def _submit_limit(engine: MatchingEngine, side: OrderSide, price: str, qty: str, oid: str):
    return engine.submit_order(
        order_id=oid,
        account_id="bench",
        symbol="AAPL",
        side=side,
        order_type=OrderType.LIMIT,
        quantity=Decimal(qty),
        price=Decimal(price),
        time_in_force="day",
    )


def test_benchmark_submit_and_match(benchmark):
    """Benchmark a single buy crossing a resting sell."""

    def run():
        engine = MatchingEngine()
        _submit_limit(engine, OrderSide.SELL, "100", "100", "s1")
        _submit_limit(engine, OrderSide.BUY, "100", "100", "b1")

    benchmark(run)


def test_benchmark_many_resting_orders(benchmark):
    """Benchmark adding many resting orders to the book."""

    def run():
        engine = MatchingEngine()
        for i in range(1000):
            _submit_limit(engine, OrderSide.SELL, str(100 + i), "10", f"s{i}")

    benchmark(run)


def test_benchmark_matching_throughput(benchmark):
    """Benchmark matching 100 orders against a deep book."""

    def run():
        engine = MatchingEngine()
        # Build a deep ask book
        for i in range(100):
            _submit_limit(engine, OrderSide.SELL, str(100 + i), "10", f"s{i}")
        # Match against all levels
        _submit_limit(engine, OrderSide.BUY, "200", "1000", "b1")

    benchmark(run)
