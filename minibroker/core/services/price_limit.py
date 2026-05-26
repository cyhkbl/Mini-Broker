"""Price limit (涨跌停板) checking for A-share markets.

Rules:
- Main board (主板): ±10% from previous close
- ChiNext (创业板 30x) / STAR (科创板 68x): ±20%
- ST stocks: ±5%
- New listing first day: exempt (configurable)
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Optional

import structlog

from minibroker.core.exceptions import BrokerError

logger = structlog.get_logger(__name__)


class BoardType(str, Enum):
    MAIN = "main"          # 主板 ±10%
    CHINEXT = "chinext"    # 创业板 ±20%
    STAR = "star"          # 科创板 ±20%
    ST = "st"              # ST ±5%


# Default limit percentages by board type
DEFAULT_LIMITS: dict[BoardType, Decimal] = {
    BoardType.MAIN: Decimal("0.10"),
    BoardType.CHINEXT: Decimal("0.20"),
    BoardType.STAR: Decimal("0.20"),
    BoardType.ST: Decimal("0.05"),
}


@dataclass
class PriceLimitConfig:
    """Configuration for a symbol's price limits."""
    symbol: str
    board_type: BoardType
    previous_close: Decimal
    is_new_listing: bool = False


class PriceLimitService:
    """Validates order prices against daily price limits."""

    def __init__(self) -> None:
        self._configs: dict[str, PriceLimitConfig] = {}

    def register(
        self,
        symbol: str,
        previous_close: Decimal,
        board_type: BoardType = BoardType.MAIN,
        is_new_listing: bool = False,
    ) -> None:
        """Register a symbol with its price limit configuration."""
        self._configs[symbol] = PriceLimitConfig(
            symbol=symbol,
            board_type=board_type,
            previous_close=previous_close,
            is_new_listing=is_new_listing,
        )

    def get_limits(self, symbol: str) -> Optional[tuple[Decimal, Decimal]]:
        """Get (lower_limit, upper_limit) prices for a symbol. None if not registered."""
        cfg = self._configs.get(symbol)
        if not cfg:
            return None

        if cfg.is_new_listing:
            return None  # No limits for new listings

        limit_pct = DEFAULT_LIMITS[cfg.board_type]
        base = cfg.previous_close
        lower = (base * (1 - limit_pct)).quantize(Decimal("0.01"))
        upper = (base * (1 + limit_pct)).quantize(Decimal("0.01"))
        return (lower, upper)

    def check_price(self, symbol: str, price: Decimal) -> None:
        """Validate price against limits. Raises BrokerError if violated."""
        limits = self.get_limits(symbol)
        if not limits:
            return  # No config or new listing — skip check

        lower, upper = limits
        if price < lower or price > upper:
            cfg = self._configs[symbol]
            raise BrokerError(
                f"Price {price} outside limit [{lower}, {upper}] for {symbol} "
                f"({cfg.board_type.value}, prev_close={cfg.previous_close})",
                status_code=400,
            )

    def is_at_limit(self, symbol: str, side: str, price: Decimal) -> bool:
        """Check if price is at the limit (涨停/跌停). Useful for call auction."""
        limits = self.get_limits(symbol)
        if not limits:
            return False
        lower, upper = limits
        if side == "buy" and price >= upper:
            return True
        if side == "sell" and price <= lower:
            return True
        return False
