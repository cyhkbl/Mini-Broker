"""Redis-backed order book store for multi-process deployments.

Implements the OrderBookStore protocol from matching.py using Redis
Sorted Sets for price-level ordering and Lists for order queues.

Requires: pip install redis
"""
from __future__ import annotations

import json
from decimal import Decimal
from typing import Dict, List, Optional

import structlog

from minibbroker.core.services.matching import BookOrder, OrderBook, OrderBookStore, _SideBook
from minibroker.core.models.trade import OrderSide

logger = structlog.get_logger(__name__)


class RedisOrderBookStore(OrderBookStore):
    """Redis-backed order book store using Sorted Sets + Lists.

    Key schema:
        book:{symbol}:bids:prices  → Sorted Set (price as score)
        book:{symbol}:asks:prices  → Sorted Set (price as score)
        book:{symbol}:bids:{price} → List of order JSON
        book:{symbol}:asks:{price} → List of order JSON
        book:{symbol}:locations:{order_id} → Hash {side, price}

    For high-throughput production, consider sharding by symbol.
    """

    def __init__(self, redis_url: str = "redis://localhost:6379/0") -> None:
        try:
            import redis
        except ImportError:
            raise ImportError(
                "redis is required for RedisOrderBookStore. "
                "Install with: pip install redis"
            )
        self._redis = redis.from_url(redis_url, decode_responses=True)
        self._prefix = "book"
        logger.info("redis_order_book_store_created", url=redis_url)

    def _key(self, *parts: str) -> str:
        return f"{self._prefix}:" + ":".join(parts)

    def get_or_create(self, symbol: str) -> OrderBook:
        """Load or create an order book from Redis.

        NOTE: Returns an in-memory OrderBook snapshot. For true multi-process
        sharing, the matching engine would need to operate directly on Redis
        atomic operations (MULTI/EXEC or Lua scripts).
        """
        book = OrderBook(symbol)

        for side, side_book in [("bids", book.bids), ("asks", book.asks)]:
            prices_key = self._key(symbol, side, "prices")
            prices = self._redis.zrange(prices_key, 0, -1)
            for price_str in prices:
                price = Decimal(price_str)
                orders_key = self._key(symbol, side, price_str)
                order_jsons = self._redis.lrange(orders_key, 0, -1)
                for oj in order_jsons:
                    data = json.loads(oj)
                    order = BookOrder(
                        order_id=data["order_id"],
                        account_id=data["account_id"],
                        symbol=symbol,
                        side=OrderSide.BUY if side == "bids" else OrderSide.SELL,
                        price=price,
                        quantity=Decimal(data["quantity"]),
                        remaining=Decimal(data["remaining"]),
                        time_in_force=data.get("time_in_force", "day"),
                        seq=data.get("seq", 0),
                    )
                    side_book.add(order)

        return book

    def save_order(self, symbol: str, order: BookOrder) -> None:
        """Persist a single resting order to Redis."""
        side = "bids" if order.side == OrderSide.BUY else "asks"
        price_str = str(order.price)

        # Add price to sorted set
        self._redis.zadd(self._key(symbol, side, "prices"), {price_str: float(order.price)})

        # Add order to price-level list
        order_json = json.dumps({
            "order_id": order.order_id,
            "account_id": order.account_id,
            "quantity": str(order.quantity),
            "remaining": str(order.remaining),
            "time_in_force": order.time_in_force,
            "seq": order.seq,
        })
        self._redis.rpush(self._key(symbol, side, price_str), order_json)

        # Store location for fast cancel
        self._redis.hset(
            self._key(symbol, "locations", order.order_id),
            mapping={"side": side, "price": price_str},
        )

    def remove_order(self, symbol: str, order_id: str) -> bool:
        """Remove a resting order from Redis."""
        loc_key = self._key(symbol, "locations", order_id)
        loc = self._redis.hgetall(loc_key)
        if not loc:
            return False

        side = loc["side"]
        price = loc["price"]
        orders_key = self._key(symbol, side, price)

        # Find and remove the order from the list
        order_jsons = self._redis.lrange(orders_key, 0, -1)
        for oj in order_jsons:
            data = json.loads(oj)
            if data["order_id"] == order_id:
                self._redis.lrem(orders_key, 1, oj)
                break

        # Clean up location
        self._redis.delete(loc_key)

        # Remove price level if empty
        if self._redis.llen(orders_key) == 0:
            self._redis.delete(orders_key)
            self._redis.zrem(self._key(symbol, side, "prices"), price)

        return True

    def list_symbols(self) -> List[str]:
        """List all symbols with active order books."""
        pattern = self._key("*", "bids", "prices")
        keys = self._redis.keys(pattern)
        symbols = []
        for key in keys:
            parts = key.split(":")
            if len(parts) >= 2:
                symbols.append(parts[1])
        return sorted(set(symbols))

    def snapshot(self, symbol: str) -> Dict:
        """Take a point-in-time snapshot of the order book for debugging."""
        book = self.get_or_create(symbol)
        snapshot = {
            "symbol": symbol,
            "bids": [],
            "asks": [],
        }
        for price in book.bids.prices:
            orders = book.bids.levels.get(price, [])
            snapshot["bids"].append({
                "price": str(price),
                "orders": len(orders),
                "total_remaining": str(sum(o.remaining for o in orders)),
            })
        for price in book.asks.prices:
            orders = book.asks.levels.get(price, [])
            snapshot["asks"].append({
                "price": str(price),
                "orders": len(orders),
                "total_remaining": str(sum(o.remaining for o in orders)),
            })
        return snapshot
