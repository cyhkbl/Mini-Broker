"""Trade-related Pydantic models for request/response validation."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class OrderSide(str, Enum):
    """Order side."""

    BUY = "buy"
    SELL = "sell"


class OrderType(str, Enum):
    """Supported order types."""

    LIMIT = "limit"
    MARKET = "market"


class OrderStatus(str, Enum):
    """Lifecycle status for an order."""

    PENDING = "pending"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELLED = "cancelled"


class TimeInForce(str, Enum):
    """Order validity duration."""

    DAY = "day"
    GTC = "gtc"


class OrderCreate(BaseModel):
    """Payload to submit a new order."""

    model_config = ConfigDict(use_enum_values=True)

    account_id: str = Field(..., min_length=1, max_length=32)
    symbol: str = Field(..., min_length=1, max_length=16)
    side: OrderSide
    order_type: OrderType = OrderType.LIMIT
    quantity: Decimal = Field(..., gt=0)
    price: Optional[Decimal] = Field(default=None, gt=0)
    time_in_force: TimeInForce = TimeInForce.DAY
    valid_until: Optional[datetime] = None

    @field_validator("price")
    @classmethod
    def price_required_for_limit(cls, value: Optional[Decimal], values: dict) -> Optional[Decimal]:
        """Require price for limit orders; forbid price for market orders."""
        order_type = values.get("order_type")
        if isinstance(order_type, OrderType):
            order_type = order_type.value
        if order_type == OrderType.LIMIT.value and value is None:
            raise ValueError("price is required for limit orders")
        if order_type == OrderType.MARKET.value and value is not None:
            raise ValueError("price must be omitted for market orders")
        return value


class OrderSummary(BaseModel):
    """Public order view for API responses."""

    model_config = ConfigDict(use_enum_values=True, from_attributes=True)

    order_id: str
    account_id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: Decimal
    filled_quantity: Decimal
    status: OrderStatus
    time_in_force: TimeInForce
    price: Optional[Decimal] = None
    average_price: Optional[Decimal] = None
    created_at: datetime
    updated_at: datetime


class OrderCancelResponse(BaseModel):
    """Response returned after cancel attempt."""

    order_id: str
    status: OrderStatus
    cancelled: bool


class Execution(BaseModel):
    """Execution fill representation."""

    model_config = ConfigDict(use_enum_values=True, from_attributes=True)

    execution_id: str
    order_id: str
    account_id: str
    symbol: str
    side: OrderSide
    quantity: Decimal = Field(..., gt=0)
    price: Decimal = Field(..., gt=0)
    executed_at: datetime


class OrderListResponse(BaseModel):
    """Paginated order list response."""

    orders: List[OrderSummary]


class ExecutionListResponse(BaseModel):
    """Execution list response."""

    executions: List[Execution]
