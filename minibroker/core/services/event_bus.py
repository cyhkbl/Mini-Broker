"""Event bus abstraction for publishing order events.

Supports pluggable backends:
- InMemoryEventBus (default, for testing)
- KafkaEventBus (production, requires kafka-python)
"""
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

import structlog

logger = structlog.get_logger(__name__)


@dataclass
class Event:
    """An event published to the bus."""
    topic: str
    key: str
    payload: Dict[str, Any]
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    headers: Dict[str, str] = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps({
            "topic": self.topic,
            "key": self.key,
            "payload": self.payload,
            "timestamp": self.timestamp.isoformat(),
            "headers": self.headers,
        })


class EventBus(ABC):
    """Abstract event bus interface."""

    @abstractmethod
    def publish(self, event: Event) -> None:
        """Publish an event to a topic."""
        ...

    @abstractmethod
    def subscribe(self, topic: str, handler: Callable[[Event], None]) -> None:
        """Subscribe to a topic with a handler."""
        ...

    @abstractmethod
    def close(self) -> None:
        """Clean up resources."""
        ...


class InMemoryEventBus(EventBus):
    """In-memory event bus for testing and single-process deployments."""

    def __init__(self) -> None:
        self._handlers: Dict[str, List[Callable[[Event], None]]] = {}
        self._history: List[Event] = []

    def publish(self, event: Event) -> None:
        self._history.append(event)
        for handler in self._handlers.get(event.topic, []):
            try:
                handler(event)
            except Exception:
                logger.exception("event_handler_error", topic=event.topic, key=event.key)

    def subscribe(self, topic: str, handler: Callable[[Event], None]) -> None:
        self._handlers.setdefault(topic, []).append(handler)

    def close(self) -> None:
        self._handlers.clear()

    @property
    def history(self) -> List[Event]:
        return list(self._history)


class KafkaEventBus(EventBus):
    """Kafka-backed event bus for production deployments.

    Requires: pip install kafka-python
    """

    def __init__(
        self,
        bootstrap_servers: str = "localhost:9092",
        client_id: str = "mini-broker",
    ) -> None:
        try:
            from kafka import KafkaProducer, KafkaConsumer
        except ImportError:
            raise ImportError(
                "kafka-python is required for KafkaEventBus. "
                "Install with: pip install kafka-python"
            )

        self._producer = KafkaProducer(
            bootstrap_servers=bootstrap_servers,
            client_id=client_id,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            key_serializer=lambda k: k.encode("utf-8") if k else None,
        )
        self._consumers: List = []
        self._bootstrap_servers = bootstrap_servers
        logger.info("kafka_event_bus_created", servers=bootstrap_servers)

    def publish(self, event: Event) -> None:
        future = self._producer.send(
            topic=event.topic,
            key=event.key,
            value=event.payload,
        )
        future.add_callback(lambda metadata: logger.debug(
            "kafka_event_published",
            topic=metadata.topic,
            partition=metadata.partition,
            offset=metadata.offset,
        ))
        future.add_errback(lambda exc: logger.error(
            "kafka_publish_error", topic=event.topic, error=str(exc),
        ))

    def subscribe(self, topic: str, handler: Callable[[Event], None]) -> None:
        from kafka import KafkaConsumer

        consumer = KafkaConsumer(
            topic,
            bootstrap_servers=self._bootstrap_servers,
            value_deserializer=lambda v: json.loads(v.decode("utf-8")),
            key_deserializer=lambda k: k.decode("utf-8") if k else None,
            group_id="mini-broker-consumer",
            auto_offset_reset="earliest",
        )
        self._consumers.append((consumer, handler))
        logger.info("kafka_subscribed", topic=topic)

    def close(self) -> None:
        self._producer.close()
        for consumer, _ in self._consumers:
            consumer.close()
        self._consumers.clear()


# Topic constants
TOPIC_ORDER_EVENTS = "order-events"
TOPIC_EXECUTION_EVENTS = "execution-events"
TOPIC_MARKET_DATA = "market-data"
