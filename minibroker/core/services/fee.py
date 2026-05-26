"""Fee calculation service for A-share market trades.

Fee types:
- Commission (佣金): broker fee, both sides, min 5 CNY
- Stamp tax (印花税): government tax, sell-only (0.05% since 2023-08-28)
- Transfer fee (过户费): clearing fee, both sides (0.001%)
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from minibroker.core.models.trade import OrderSide


@dataclass(frozen=True)
class FeeBreakdown:
    """Itemised fees for a single execution."""

    commission: Decimal
    stamp_tax: Decimal
    transfer_fee: Decimal

    @property
    def total(self) -> Decimal:
        return self.commission + self.stamp_tax + self.transfer_fee


class FeeConfig:
    """Configurable fee rates. Defaults match current A-share market rules."""

    def __init__(
        self,
        commission_rate: Decimal = Decimal("0.00025"),  # 0.025%
        commission_min: Decimal = Decimal("5"),          # min 5 CNY
        stamp_tax_rate: Decimal = Decimal("0.0005"),     # 0.05%, sell only
        transfer_fee_rate: Decimal = Decimal("0.00001"), # 0.001%
    ) -> None:
        self.commission_rate = commission_rate
        self.commission_min = commission_min
        self.stamp_tax_rate = stamp_tax_rate
        self.transfer_fee_rate = transfer_fee_rate


_DEFAULT_CONFIG = FeeConfig()


class FeeService:
    """Calculate fees for trade executions."""

    def __init__(self, config: FeeConfig | None = None) -> None:
        self._config = config or _DEFAULT_CONFIG

    def calculate(
        self,
        side: OrderSide,
        quantity: Decimal,
        price: Decimal,
    ) -> FeeBreakdown:
        """Return itemised fees for a single fill."""

        trade_amount = quantity * price
        cfg = self._config

        # Commission: rate-based, with minimum floor
        commission = (trade_amount * cfg.commission_rate).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        if commission < cfg.commission_min:
            commission = cfg.commission_min

        # Stamp tax: sell side only
        stamp_tax = Decimal("0")
        if side == OrderSide.SELL:
            stamp_tax = (trade_amount * cfg.stamp_tax_rate).quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP
            )

        # Transfer fee: both sides
        transfer_fee = (trade_amount * cfg.transfer_fee_rate).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )

        return FeeBreakdown(
            commission=commission,
            stamp_tax=stamp_tax,
            transfer_fee=transfer_fee,
        )
