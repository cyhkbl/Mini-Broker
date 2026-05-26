"""Fee service unit tests."""
from decimal import Decimal

from minibroker.core.models.trade import OrderSide
from minibroker.core.services.fee import FeeConfig, FeeService


def test_buy_fees_no_stamp_tax():
    """Buy side should not have stamp tax."""
    svc = FeeService()
    fees = svc.calculate(OrderSide.BUY, Decimal("100"), Decimal("10"))

    # Commission: max(1000 * 0.00025, 5) = max(0.25, 5) = 5
    assert fees.commission == Decimal("5")
    # No stamp tax on buy
    assert fees.stamp_tax == Decimal("0")
    # Transfer fee: 1000 * 0.00001 = 0.01
    assert fees.transfer_fee == Decimal("0.01")
    assert fees.total == Decimal("5.01")


def test_sell_fees_with_stamp_tax():
    """Sell side should include stamp tax."""
    svc = FeeService()
    fees = svc.calculate(OrderSide.SELL, Decimal("100"), Decimal("10"))

    trade_amount = Decimal("1000")
    # Commission: max(1000 * 0.00025, 5) = 5
    assert fees.commission == Decimal("5")
    # Stamp tax: 1000 * 0.0005 = 0.5
    assert fees.stamp_tax == Decimal("0.5")
    # Transfer fee: 1000 * 0.00001 = 0.01
    assert fees.transfer_fee == Decimal("0.01")
    assert fees.total == Decimal("5.51")


def test_commission_minimum_enforced():
    """Commission should have a minimum floor of 5 CNY."""
    svc = FeeService()
    # Very small trade: 10 * 1 = 10 CNY → commission = 0.0025, but min is 5
    fees = svc.calculate(OrderSide.BUY, Decimal("10"), Decimal("1"))
    assert fees.commission == Decimal("5")


def test_large_trade_commission_scales():
    """Large trades should pay proportional commission, not the minimum."""
    svc = FeeService()
    # 10000 shares at 100 = 1,000,000 CNY → commission = 250
    fees = svc.calculate(OrderSide.BUY, Decimal("10000"), Decimal("100"))
    assert fees.commission == Decimal("250")


def test_custom_config():
    """FeeConfig should allow overriding rates."""
    config = FeeConfig(
        commission_rate=Decimal("0.001"),   # 0.1%
        commission_min=Decimal("10"),
        stamp_tax_rate=Decimal("0.001"),    # 0.1%
        transfer_fee_rate=Decimal("0.0001"),  # 0.01%
    )
    svc = FeeService(config)

    fees = svc.calculate(OrderSide.SELL, Decimal("1000"), Decimal("50"))
    trade_amount = Decimal("50000")
    assert fees.commission == Decimal("50")       # 50000 * 0.001 = 50
    assert fees.stamp_tax == Decimal("50")         # 50000 * 0.001 = 50
    assert fees.transfer_fee == Decimal("5")       # 50000 * 0.0001 = 5
    assert fees.total == Decimal("105")
