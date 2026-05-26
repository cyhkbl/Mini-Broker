"""Call auction (集合竞价) engine for opening and closing prices.

A-share call auction rules:
- Opening: 9:15–9:25 (orders accumulate, match at 9:25)
- Closing: 14:57–15:00 (orders accumulate, match at 15:00)
- Determines the price that maximizes executable quantity
- Orders at the determined price all fill at that single price
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional

import structlog

from minibroker.core.models.trade import OrderSide

logger = structlog.get_logger(__name__)


@dataclass
class AuctionOrder:
    """An order submitted during a call auction period."""
    order_id: str
    account_id: str
    symbol: str
    side: OrderSide
    price: Decimal
    quantity: Decimal
    received_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class AuctionResult:
    """Result of call auction matching."""
    symbol: str
    opening_price: Optional[Decimal]
    matched_quantity: Decimal
    unmatched_buy: Decimal
    unmatched_sell: Decimal
    executions: List[dict]


class CallAuction:
    """Accumulates orders and determines the single clearing price.

    Algorithm:
    For each candidate price (from all order prices), calculate:
    - matched_qty = min(total_buy_qty_at_or_above, total_sell_qty_at_or_below)
    - Select the price that maximizes matched_qty
    - Tie-break: highest matched surplus (most aggressive)
    """

    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        self._orders: List[AuctionOrder] = []

    def add_order(self, order: AuctionOrder) -> None:
        """Add an order to the auction pool."""
        self._orders.append(order)

    def clear(self) -> None:
        """Remove all orders."""
        self._orders.clear()

    @property
    def order_count(self) -> int:
        return len(self._orders)

    def determine_price(self) -> tuple[Optional[Decimal], Decimal]:
        """Find the price that maximizes executable quantity.

        Returns (clearing_price, matched_quantity) or (None, 0) if no match.
        """
        if not self._orders:
            return None, Decimal("0")

        # Collect all candidate prices
        prices = sorted({o.price for o in self._orders}, reverse=True)
        if not prices:
            return None, Decimal("0")

        best_price: Optional[Decimal] = None
        best_matched = Decimal("0")

        for candidate in prices:
            buy_qty = sum(o.quantity for o in self._orders
                         if o.side == OrderSide.BUY and o.price >= candidate)
            sell_qty = sum(o.quantity for o in self._orders
                          if o.side == OrderSide.SELL and o.price <= candidate)
            matched = min(buy_qty, sell_qty)

            if matched > best_matched:
                best_matched = matched
                best_price = candidate

        return best_price, best_matched

    def execute(self) -> AuctionResult:
        """Execute the auction at the determined clearing price."""
        clearing_price, matched_qty = self.determine_price()

        if clearing_price is None or matched_qty <= 0:
            logger.info("auction_no_match", symbol=self.symbol)
            return AuctionResult(
                symbol=self.symbol,
                opening_price=None,
                matched_quantity=Decimal("0"),
                unmatched_buy=Decimal("0"),
                unmatched_sell=Decimal("0"),
                executions=[],
            )

        # Match orders at the clearing price
        buy_orders = sorted(
            [o for o in self._orders if o.side == OrderSide.BUY and o.price >= clearing_price],
            key=lambda o: (-o.price, o.received_at),
        )
        sell_orders = sorted(
            [o for o in self._orders if o.side == OrderSide.SELL and o.price <= clearing_price],
            key=lambda o: (o.price, o.received_at),
        )

        executions = []
        remaining_buy = list(buy_orders)
        remaining_sell = list(sell_orders)
        buy_idx = sell_idx = 0
        buy_remaining = remaining_buy[0].quantity if remaining_buy else Decimal("0")
        sell_remaining = remaining_sell[0].quantity if remaining_sell else Decimal("0")

        while buy_idx < len(remaining_buy) and sell_idx < len(remaining_sell):
            fill_qty = min(buy_remaining, sell_remaining)
            if fill_qty <= 0:
                break

            executions.append({
                "buy_order_id": remaining_buy[buy_idx].order_id,
                "sell_order_id": remaining_sell[sell_idx].order_id,
                "price": str(clearing_price),
                "quantity": str(fill_qty),
            })

            buy_remaining -= fill_qty
            sell_remaining -= fill_qty

            if buy_remaining <= 0:
                buy_idx += 1
                if buy_idx < len(remaining_buy):
                    buy_remaining = remaining_buy[buy_idx].quantity
            if sell_remaining <= 0:
                sell_idx += 1
                if sell_idx < len(remaining_sell):
                    sell_remaining = remaining_sell[sell_idx].quantity

        total_buy = sum(o.quantity for o in self._orders if o.side == OrderSide.BUY)
        total_sell = sum(o.quantity for o in self._orders if o.side == OrderSide.SELL)
        executed_qty = sum(Decimal(e["quantity"]) for e in executions)

        logger.info(
            "auction_executed",
            symbol=self.symbol,
            clearing_price=str(clearing_price),
            matched_quantity=str(executed_qty),
            executions=len(executions),
        )

        return AuctionResult(
            symbol=self.symbol,
            opening_price=clearing_price,
            matched_quantity=executed_qty,
            unmatched_buy=total_buy - executed_qty,
            unmatched_sell=total_sell - executed_qty,
            executions=executions,
        )
