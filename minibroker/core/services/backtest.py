"""Simple backtest framework for replaying orders through the matching engine."""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from decimal import Decimal
from typing import List, Optional

import structlog

from minibroker.core.models.trade import OrderSide, OrderType
from minibroker.core.services.matching import ExecutionRecord, MatchingEngine

logger = structlog.get_logger(__name__)


@dataclass
class BacktestTrade:
    """A single trade in backtest results."""
    timestamp: str
    symbol: str
    side: OrderSide
    price: Decimal
    quantity: Decimal
    pnl: Decimal = Decimal("0")


@dataclass
class BacktestResult:
    """Backtest execution results."""
    trades: List[BacktestTrade] = field(default_factory=list)
    total_pnl: Decimal = Decimal("0")
    total_trades: int = 0
    win_trades: int = 0
    loss_trades: int = 0
    max_drawdown: Decimal = Decimal("0")


@dataclass
class BacktestOrder:
    """An order to replay during backtest."""
    timestamp: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: Decimal
    price: Optional[Decimal] = None


class BacktestEngine:
    """Replay historical orders through the matching engine."""

    def __init__(self) -> None:
        self.matching_engine = MatchingEngine()
        self._positions: dict[str, Decimal] = {}  # symbol -> net position
        self._avg_prices: dict[str, Decimal] = {}  # symbol -> avg entry price

    def run(self, orders: List[BacktestOrder]) -> BacktestResult:
        """Execute a list of orders and return results."""
        result = BacktestResult()
        order_counter = 0

        for order in orders:
            order_counter += 1
            order_id = f"bt-{order_counter}"

            match_result = self.matching_engine.submit_order(
                order_id=order_id,
                account_id="backtest",
                symbol=order.symbol,
                side=order.side,
                order_type=order.order_type,
                quantity=order.quantity,
                price=order.price,
                time_in_force="day",
            )

            for ex in match_result.executions:
                pnl = self._calculate_pnl(ex)
                result.trades.append(BacktestTrade(
                    timestamp=order.timestamp,
                    symbol=ex.symbol,
                    side=ex.taker_side,
                    price=ex.price,
                    quantity=ex.quantity,
                    pnl=pnl,
                ))
                result.total_pnl += pnl
                result.total_trades += 1
                if pnl > 0:
                    result.win_trades += 1
                elif pnl < 0:
                    result.loss_trades += 1

        # Calculate max drawdown
        running_pnl = Decimal("0")
        peak_pnl = Decimal("0")
        for trade in result.trades:
            running_pnl += trade.pnl
            if running_pnl > peak_pnl:
                peak_pnl = running_pnl
            drawdown = peak_pnl - running_pnl
            if drawdown > result.max_drawdown:
                result.max_drawdown = drawdown

        return result

    def _calculate_pnl(self, execution: ExecutionRecord) -> Decimal:
        """Calculate P&L for a fill (simplified: buy = cost, sell = revenue)."""
        symbol = execution.symbol
        qty = execution.quantity
        price = execution.price

        if execution.taker_side == OrderSide.BUY:
            # Buying: track position
            current_pos = self._positions.get(symbol, Decimal("0"))
            current_avg = self._avg_prices.get(symbol, Decimal("0"))

            new_pos = current_pos + qty
            if new_pos != 0:
                self._avg_prices[symbol] = (
                    (current_avg * current_pos + price * qty) / new_pos
                )
            self._positions[symbol] = new_pos
            return Decimal("0")  # No P&L on buy (unrealized)
        else:
            # Selling: realize P&L
            avg_price = self._avg_prices.get(symbol, price)
            pnl = (price - avg_price) * qty
            self._positions[symbol] = self._positions.get(symbol, Decimal("0")) - qty
            return pnl


def load_orders_csv(csv_content: str) -> List[BacktestOrder]:
    """Load backtest orders from CSV content.

    Expected columns: timestamp, symbol, side, order_type, quantity, price
    """
    orders = []
    reader = csv.DictReader(io.StringIO(csv_content))
    for row in reader:
        orders.append(BacktestOrder(
            timestamp=row["timestamp"],
            symbol=row["symbol"],
            side=OrderSide(row["side"]),
            order_type=OrderType(row["order_type"]),
            quantity=Decimal(row["quantity"]),
            price=Decimal(row["price"]) if row.get("price") else None,
        ))
    return orders
