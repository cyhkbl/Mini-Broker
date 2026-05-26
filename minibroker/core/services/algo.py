"""Algorithmic order execution: TWAP and VWAP.

TWAP (Time-Weighted Average Price): splits a parent order into equal
child orders executed at regular time intervals.

VWAP (Volume-Weighted Average Price): splits a parent order proportional
to historical volume profile, executing more during high-volume periods.

Both produce a parent order with child order tracking for transparency.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import List, Optional

import structlog

from minibroker.core.models.trade import OrderCreate, OrderSide, OrderType
from minibroker.core.services.matching import MatchingEngine, MatchingResult

logger = structlog.get_logger(__name__)


class AlgoType(str, Enum):
    TWAP = "twap"
    VWAP = "vwap"


@dataclass
class AlgoSlice:
    """A single child order slice within an algo order."""
    slice_id: str
    parent_order_id: str
    quantity: Decimal
    target_time: datetime
    status: str = "pending"  # pending/filled/cancelled
    order_id: Optional[str] = None
    filled_quantity: Decimal = Decimal("0")
    filled_price: Optional[Decimal] = None


@dataclass
class AlgoOrder:
    """Parent algorithmic order."""
    algo_order_id: str
    algo_type: AlgoType
    symbol: str
    side: OrderSide
    total_quantity: Decimal
    price: Optional[Decimal]
    num_slices: int
    interval_seconds: int
    slices: List[AlgoSlice] = field(default_factory=list)
    status: str = "active"  # active/completed/cancelled
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def filled_quantity(self) -> Decimal:
        return sum(s.filled_quantity for s in self.slices)

    @property
    def remaining_quantity(self) -> Decimal:
        return self.total_quantity - self.filled_quantity


@dataclass
class AlgoResult:
    """Result of processing an algo order."""
    algo_order: AlgoOrder
    executed_slices: List[AlgoSlice]
    matching_results: List[MatchingResult]


class AlgoService:
    """Manages algorithmic order execution."""

    def __init__(self, matching_engine: Optional[MatchingEngine] = None) -> None:
        self.matching_engine = matching_engine or MatchingEngine()
        self._algo_orders: dict[str, AlgoOrder] = {}

    def create_twap(
        self,
        *,
        symbol: str,
        side: OrderSide,
        total_quantity: Decimal,
        price: Optional[Decimal],
        num_slices: int,
        interval_seconds: int = 60,
    ) -> AlgoOrder:
        """Create a TWAP order that splits into equal slices over time."""
        algo_id = f"twap-{uuid.uuid4().hex[:8]}"
        now = datetime.now(timezone.utc)

        slice_qty = (total_quantity / num_slices).quantize(Decimal("0.01"))
        # Last slice gets remainder to handle rounding
        remainder = total_quantity - slice_qty * num_slices

        slices = []
        for i in range(num_slices):
            qty = slice_qty + (remainder if i == num_slices - 1 else Decimal("0"))
            slices.append(AlgoSlice(
                slice_id=f"{algo_id}-s{i}",
                parent_order_id=algo_id,
                quantity=qty,
                target_time=now,  # In production, stagger by interval_seconds
            ))

        order = AlgoOrder(
            algo_order_id=algo_id,
            algo_type=AlgoType.TWAP,
            symbol=symbol,
            side=side,
            total_quantity=total_quantity,
            price=price,
            num_slices=num_slices,
            interval_seconds=interval_seconds,
            slices=slices,
        )
        self._algo_orders[algo_id] = order

        logger.info(
            "twap_created",
            algo_order_id=algo_id,
            symbol=symbol,
            side=str(side),
            total_quantity=str(total_quantity),
            num_slices=num_slices,
        )
        return order

    def create_vwap(
        self,
        *,
        symbol: str,
        side: OrderSide,
        total_quantity: Decimal,
        price: Optional[Decimal],
        volume_profile: List[Decimal],
    ) -> AlgoOrder:
        """Create a VWAP order weighted by historical volume profile.

        Args:
            volume_profile: List of relative volume weights per time period.
                           E.g., [10, 20, 30, 20, 10] for 5 periods.
        """
        algo_id = f"vwap-{uuid.uuid4().hex[:8]}"
        now = datetime.now(timezone.utc)

        total_volume = sum(volume_profile)
        slices = []
        allocated = Decimal("0")

        for i, vol in enumerate(volume_profile):
            weight = vol / total_volume
            if i == len(volume_profile) - 1:
                # Last slice gets remainder
                qty = total_quantity - allocated
            else:
                qty = (total_quantity * weight).quantize(Decimal("0.01"))
                allocated += qty

            slices.append(AlgoSlice(
                slice_id=f"{algo_id}-s{i}",
                parent_order_id=algo_id,
                quantity=qty,
                target_time=now,
            ))

        order = AlgoOrder(
            algo_order_id=algo_id,
            algo_type=AlgoType.VWAP,
            symbol=symbol,
            side=side,
            total_quantity=total_quantity,
            price=price,
            num_slices=len(slices),
            interval_seconds=0,
            slices=slices,
        )
        self._algo_orders[algo_id] = order

        logger.info(
            "vwap_created",
            algo_order_id=algo_id,
            symbol=symbol,
            side=str(side),
            total_quantity=str(total_quantity),
            num_slices=len(slices),
        )
        return order

    def execute_slice(
        self,
        algo_order_id: str,
        slice_id: str,
        account_id: str = "algo",
    ) -> Optional[MatchingResult]:
        """Execute a single slice of an algo order."""
        algo = self._algo_orders.get(algo_order_id)
        if not algo:
            return None

        target_slice = None
        for s in algo.slices:
            if s.slice_id == slice_id:
                target_slice = s
                break

        if not target_slice or target_slice.status != "pending":
            return None

        order_id = f"{slice_id}-{uuid.uuid4().hex[:6]}"
        target_slice.order_id = order_id

        result = self.matching_engine.submit_order(
            order_id=order_id,
            account_id=account_id,
            symbol=algo.symbol,
            side=algo.side,
            order_type=OrderType.LIMIT if algo.price else OrderType.MARKET,
            quantity=target_slice.quantity,
            price=algo.price,
            time_in_force="day",
        )

        # Update slice status
        filled = sum(e.quantity for e in result.executions)
        target_slice.filled_quantity = filled
        if filled > 0:
            target_slice.filled_price = result.executions[0].price
        target_slice.status = "filled" if filled >= target_slice.quantity else "partial"

        # Check if algo is complete
        if algo.filled_quantity >= algo.total_quantity:
            algo.status = "completed"

        logger.info(
            "algo_slice_executed",
            algo_order_id=algo_order_id,
            slice_id=slice_id,
            filled=str(filled),
            algo_status=algo.status,
        )
        return result

    def execute_all_pending(self, algo_order_id: str, account_id: str = "algo") -> List[MatchingResult]:
        """Execute all pending slices immediately (for backtesting/testing)."""
        algo = self._algo_orders.get(algo_order_id)
        if not algo:
            return []

        results = []
        for s in algo.slices:
            if s.status == "pending":
                result = self.execute_slice(algo_order_id, s.slice_id, account_id)
                if result:
                    results.append(result)
        return results

    def get_algo_order(self, algo_order_id: str) -> Optional[AlgoOrder]:
        """Get algo order by ID."""
        return self._algo_orders.get(algo_order_id)

    def cancel_algo(self, algo_order_id: str) -> bool:
        """Cancel all pending slices of an algo order."""
        algo = self._algo_orders.get(algo_order_id)
        if not algo:
            return False

        cancelled = 0
        for s in algo.slices:
            if s.status == "pending":
                s.status = "cancelled"
                cancelled += 1

        algo.status = "cancelled"
        logger.info("algo_cancelled", algo_order_id=algo_order_id, slices_cancelled=cancelled)
        return True
