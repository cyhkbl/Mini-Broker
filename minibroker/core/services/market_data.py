"""Market data service with mock quote feed and L1 cache."""
from __future__ import annotations

import random
import threading
import time
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Callable, Dict, List, Optional

import structlog

logger = structlog.get_logger(__name__)


@dataclass
class Quote:
    """Level 1 quote snapshot."""
    symbol: str
    bid_price: Decimal
    bid_size: Decimal
    ask_price: Decimal
    ask_size: Decimal
    last_price: Decimal
    last_size: Decimal
    timestamp: float


@dataclass
class MarketDataService:
    """Mock market data service with L1 quote cache.

    Generates synthetic price movements for demo/testing purposes.
    In production, replace with real feed handler (e.g., ITCH, OUCH, or vendor API).
    """

    _quotes: Dict[str, Quote] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _running: bool = False
    _thread: Optional[threading.Thread] = None
    _subscribers: List[Callable[[Quote], None]] = field(default_factory=list)

    def get_quote(self, symbol: str) -> Optional[Quote]:
        """Get current L1 quote for a symbol."""
        with self._lock:
            return self._quotes.get(symbol)

    def get_last_price(self, symbol: str) -> Optional[Decimal]:
        """Get last traded price for a symbol."""
        quote = self.get_quote(symbol)
        return quote.last_price if quote else None

    def get_all_quotes(self) -> Dict[str, Quote]:
        """Get all cached quotes."""
        with self._lock:
            return dict(self._quotes)

    def update_quote(self, symbol: str, quote: Quote) -> None:
        """Update quote cache (called by feed handler)."""
        with self._lock:
            self._quotes[symbol] = quote
        for sub in self._subscribers:
            try:
                sub(quote)
            except Exception:
                pass

    def subscribe(self, callback: Callable[[Quote], None]) -> None:
        """Subscribe to quote updates."""
        self._subscribers.append(callback)

    def start_mock_feed(self, symbols: List[str], interval: float = 1.0) -> None:
        """Start a background thread generating mock quotes."""
        if self._running:
            return
        self._running = True

        # Initialize quotes with seed prices
        seed_prices = {
            "AAPL": Decimal("175.50"),
            "MSFT": Decimal("420.30"),
            "GOOG": Decimal("141.20"),
            "AMZN": Decimal("185.60"),
            "TSLA": Decimal("245.80"),
        }
        for sym in symbols:
            base = seed_prices.get(sym, Decimal("100.00"))
            spread = base * Decimal("0.001")  # 0.1% spread
            self._quotes[sym] = Quote(
                symbol=sym,
                bid_price=base - spread,
                bid_size=Decimal("100"),
                ask_price=base + spread,
                ask_size=Decimal("100"),
                last_price=base,
                last_size=Decimal("0"),
                timestamp=time.time(),
            )

        def _run():
            while self._running:
                with self._lock:
                    for sym, quote in self._quotes.items():
                        # Random walk: ±0.5% per tick
                        change_pct = Decimal(str(random.uniform(-0.005, 0.005)))
                        new_price = quote.last_price * (1 + change_pct)
                        new_price = new_price.quantize(Decimal("0.01"))
                        spread = new_price * Decimal("0.001")

                        updated = Quote(
                            symbol=sym,
                            bid_price=new_price - spread,
                            bid_size=Decimal(str(random.randint(100, 1000))),
                            ask_price=new_price + spread,
                            ask_size=Decimal(str(random.randint(100, 1000))),
                            last_price=new_price,
                            last_size=Decimal(str(random.randint(1, 500))),
                            timestamp=time.time(),
                        )
                        self._quotes[sym] = updated
                        for sub in self._subscribers:
                            try:
                                sub(updated)
                            except Exception:
                                pass
                time.sleep(interval)

        self._thread = threading.Thread(target=_run, daemon=True)
        self._thread.start()
        logger.info("mock_feed_started", symbols=symbols, interval=interval)

    def stop_mock_feed(self) -> None:
        """Stop the mock feed."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=2)
            self._thread = None
        logger.info("mock_feed_stopped")
