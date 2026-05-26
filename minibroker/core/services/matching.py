"""Simple FIFO price/time priority matching engine.

IMPORTANT: The MatchingEngine maintains all order books in-process memory.
It MUST run as a single instance (single worker). Running multiple uvicorn
workers will create separate books per process, causing orders to never match
across workers. Use ``--workers 1`` or deploy behind a single-process ASGI
server.  For horizontal scaling, replace the in-memory book with a shared
store (e.g. Redis Sorted Sets) via the OrderBookStore protocol.
"""
from __future__ import annotations

import itertools
import threading
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Deque, Dict, List, Optional, Protocol, Tuple

import structlog
from sortedcontainers import SortedList

from minibroker.core.models.trade import OrderSide, OrderType

_seq = itertools.count()

logger = structlog.get_logger(__name__)


@dataclass
class BookOrder:
    """Represents a resting order in the book."""

    order_id: str
    account_id: str
    symbol: str
    side: OrderSide
    price: Decimal
    quantity: Decimal
    remaining: Decimal
    time_in_force: str
    seq: int = field(default_factory=lambda: next(_seq))
    received_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class ExecutionRecord:
    """Execution result of a match."""

    buy_order_id: str
    sell_order_id: str
    symbol: str
    price: Decimal
    quantity: Decimal
    executed_at: datetime
    taker_side: OrderSide


@dataclass
class MatchingResult:
    """Result of submitting an order."""

    executions: List[ExecutionRecord]
    resting_order: Optional[BookOrder]


class _SideBook:
    """Maintains price-level queues for one side of the book."""

    def __init__(self, ascending: bool) -> None:
        self.ascending = ascending  # asks are ascending, bids descending
        self.levels: Dict[Decimal, Deque[BookOrder]] = {}
        # SortedList maintains O(log n) insertion order for prices.
        # For asks: ascending (best = lowest). For bids: descending (best = highest).
        self.prices = SortedList()

    def add(self, order: BookOrder) -> None:
        """Insert order at its price level. O(log n) via SortedList."""

        if order.price not in self.levels:
            self.levels[order.price] = deque()
            self.prices.add(order.price)
        self.levels[order.price].append(order)

    def best(self) -> Optional[BookOrder]:
        """Peek best order without removal."""

        if not self.prices:
            return None
        best_price = self.prices[-1] if not self.ascending else self.prices[0]
        queue = self.levels[best_price]
        if not queue:
            self._remove_level(best_price)
            return self.best()
        return queue[0]

    def pop_best(self) -> Optional[BookOrder]:
        """Remove and return the best order."""

        if not self.prices:
            return None
        best_price = self.prices[-1] if not self.ascending else self.prices[0]
        queue = self.levels[best_price]
        if not queue:
            self._remove_level(best_price)
            return self.pop_best()
        order = queue.popleft()
        if not queue:
            self._remove_level(best_price)
        return order

    def remove_by_id(self, order_id: str, price: Decimal) -> bool:
        """Remove an order by ID at the given price level. Returns True if found."""

        queue = self.levels.get(price)
        if not queue:
            return False
        for i, order in enumerate(queue):
            if order.order_id == order_id:
                del queue[i]
                if not queue:
                    self._remove_level(price)
                return True
        return False

    def _remove_level(self, price: Decimal) -> None:
        """Remove an empty price level."""

        self.levels.pop(price, None)
        self.prices.discard(price)

    def __len__(self) -> int:  # pragma: no cover - utility
        return sum(len(q) for q in self.levels.values())


class OrderBook:
    """Order book per symbol with basic price-time priority matching."""

    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        self.bids = _SideBook(ascending=False)
        self.asks = _SideBook(ascending=True)

    def add_order(self, order: BookOrder) -> None:
        """Add a resting order to the appropriate side."""

        book = self.bids if order.side == OrderSide.BUY else self.asks
        book.add(order)

    def best_bid(self) -> Optional[BookOrder]:
        """Return top of book bid."""

        return self.bids.best()

    def best_ask(self) -> Optional[BookOrder]:
        """Return top of book ask."""

        return self.asks.best()

    def pop_best_bid(self) -> Optional[BookOrder]:
        """Pop best bid."""

        return self.bids.pop_best()

    def pop_best_ask(self) -> Optional[BookOrder]:
        """Pop best ask."""

        return self.asks.pop_best()

    def cancel(self, order_id: str, side: OrderSide, price: Decimal) -> bool:
        """Cancel a resting order. Returns True if found and removed."""

        book = self.bids if side == OrderSide.BUY else self.asks
        return book.remove_by_id(order_id, price)


class OrderBookStore(ABC):
    """Abstract interface for order book persistence.

    Implementations: InMemoryOrderBookStore (default), RedisOrderBookStore (future).
    """

    @abstractmethod
    def get_or_create(self, symbol: str) -> OrderBook:
        ...

    @abstractmethod
    def list_symbols(self) -> List[str]:
        ...


class InMemoryOrderBookStore(OrderBookStore):
    """Default in-process order book store."""

    def __init__(self) -> None:
        self._books: Dict[str, OrderBook] = {}

    def get_or_create(self, symbol: str) -> OrderBook:
        return self._books.setdefault(symbol, OrderBook(symbol))

    def list_symbols(self) -> List[str]:
        return list(self._books.keys())


class MatchingEngine:
    """In-memory matching engine with thread-safe order submission.

    Uses a ``threading.Lock`` so it is safe to share across async tasks
    within a single process.  It is NOT safe across processes — see module
    docstring for details.
    """

    def __init__(self, store: Optional[OrderBookStore] = None) -> None:
        self._store = store or InMemoryOrderBookStore()
        self._lock = threading.Lock()
        # order_id → (symbol, side, price) for fast cancel lookup
        self._locations: Dict[str, Tuple[str, OrderSide, Decimal]] = {}

    def _book_for(self, symbol: str) -> OrderBook:
        return self._store.get_or_create(symbol)

    def submit_order(
        self,
        *,
        order_id: str,
        account_id: str,
        symbol: str,
        side: OrderSide,
        order_type: OrderType,
        quantity: Decimal,
        price: Optional[Decimal],
        time_in_force: str,
    ) -> MatchingResult:
        """Match an incoming order and optionally add residual to the book.

        Time-in-force handling:
        - DAY/GTC: resting order added for unfilled quantity
        - IOC (Immediate or Cancel): fill what's possible, cancel rest
        - FOK (Fill or Kill): fill completely or cancel entirely
        """

        is_fok = time_in_force == "fok"
        is_ioc = time_in_force == "ioc"

        with self._lock:
            book = self._book_for(symbol)
            remaining = Decimal(quantity)
            executions: List[ExecutionRecord] = []
            taker_side = side
            now = datetime.now(timezone.utc)

            # FOK pre-check: scan available liquidity without executing
            if is_fok:
                available = self._scan_available(book, side, order_type, price, quantity)
                if available < quantity:
                    # Not enough liquidity — cancel entire order
                    logger.debug("fok_insufficient_liquidity", order_id=order_id, available=str(available), requested=str(quantity))
                    return MatchingResult(executions=[], resting_order=None)

            while remaining > 0:
                best_opposite = book.best_ask() if side == OrderSide.BUY else book.best_bid()
                if not best_opposite:
                    break

                # Price check: market crosses always; limit must be favorable.
                if order_type == OrderType.LIMIT:
                    if side == OrderSide.BUY and price is not None and price < best_opposite.price:
                        break
                    if side == OrderSide.SELL and price is not None and price > best_opposite.price:
                        break

                match_qty = min(remaining, best_opposite.remaining)
                execution_price = best_opposite.price
                executions.append(
                    ExecutionRecord(
                        buy_order_id=order_id if side == OrderSide.BUY else best_opposite.order_id,
                        sell_order_id=order_id if side == OrderSide.SELL else best_opposite.order_id,
                        symbol=symbol,
                        price=execution_price,
                        quantity=match_qty,
                        executed_at=now,
                        taker_side=taker_side,
                    )
                )

                remaining -= match_qty
                best_opposite.remaining -= match_qty

                # Remove fully filled resting order.
                if best_opposite.remaining <= 0:
                    if side == OrderSide.BUY:
                        book.pop_best_ask()
                    else:
                        book.pop_best_bid()

        resting_order: Optional[BookOrder] = None
        # IOC/FOK: never rest unfilled quantity
        if remaining > 0 and order_type == OrderType.LIMIT and not is_ioc and not is_fok:
            resting_order = BookOrder(
                order_id=order_id,
                account_id=account_id,
                symbol=symbol,
                side=side,
                price=price if price is not None else Decimal("0"),
                quantity=quantity,
                remaining=remaining,
                time_in_force=time_in_force,
                received_at=now,
            )
            book.add_order(resting_order)
            self._locations[order_id] = (symbol, side, resting_order.price)

        logger.debug(
            "order_matched",
            order_id=order_id,
            side=str(side),
            quantity=str(quantity),
            remaining=str(remaining),
            execution_count=len(executions),
        )
        return MatchingResult(executions=executions, resting_order=resting_order)

    def _scan_available(
        self,
        book: OrderBook,
        side: OrderSide,
        order_type: OrderType,
        price: Optional[Decimal],
        quantity: Decimal,
    ) -> Decimal:
        """Scan available liquidity without modifying the book (for FOK pre-check)."""

        available = Decimal("0")
        # Iterate through price levels
        side_book = book.asks if side == OrderSide.BUY else book.bids
        for p in list(side_book.prices):
            if available >= quantity:
                break
            if order_type == OrderType.LIMIT and price is not None:
                if side == OrderSide.BUY and price < p:
                    break
                if side == OrderSide.SELL and price > p:
                    break
            queue = side_book.levels.get(p, deque())
            for order in queue:
                available += order.remaining
                if available >= quantity:
                    break
        return available

    def cancel_order(self, order_id: str) -> bool:
        """Cancel a resting order by ID. Returns True if found and removed."""

        with self._lock:
            loc = self._locations.pop(order_id, None)
            if not loc:
                return False
            symbol, side, price = loc
            book = self._book_for(symbol)
            return book.cancel(order_id, side, price)
