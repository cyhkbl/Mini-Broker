"""Trade-related Pydantic models for request/response validation."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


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
    IOC = "ioc"  # Immediate or Cancel: fill what's possible, cancel rest
    FOK = "fok"  # Fill or Kill: fill completely or cancel entirely


class OrderCreate(BaseModel):
    """Payload to submit a new order."""

    account_id: str = Field(..., min_length=1, max_length=32)
    symbol: str = Field(..., min_length=1, max_length=16)
    side: OrderSide
    order_type: OrderType = OrderType.LIMIT
    quantity: Decimal = Field(..., gt=0)
    price: Optional[Decimal] = Field(default=None, gt=0)
    time_in_force: TimeInForce = TimeInForce.DAY
    valid_until: Optional[datetime] = None
    cl_ord_id: Optional[str] = Field(default=None, max_length=64, description="Client order ID for idempotency")

    @model_validator(mode="after")
    def price_required_for_limit(self) -> "OrderCreate":
        """Require price for limit orders; forbid price for market orders."""
        order_type = self.order_type.value if isinstance(self.order_type, OrderType) else self.order_type
        if order_type == OrderType.LIMIT.value and self.price is None:
            raise ValueError("price is required for limit orders")
        if order_type == OrderType.MARKET.value and self.price is not None:
            raise ValueError("price must be omitted for market orders")
        return self


class OrderSummary(BaseModel):
    """Public order view for API responses."""

    model_config = ConfigDict(use_enum_values=True, from_attributes=True)

    order_id: str
    cl_ord_id: Optional[str] = None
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

    @model_validator(mode="before")
    @classmethod
    def _from_orm(cls, data):
        # Resolve account FK to public code; ORM model has int account_id, schema expects string.
        if isinstance(data, dict) or not hasattr(data, "account"):
            return data
        return {
            "order_id": data.order_id,
            "cl_ord_id": data.cl_ord_id,
            "account_id": data.account.account_id,
            "symbol": data.symbol,
            "side": data.side,
            "order_type": data.order_type,
            "quantity": data.quantity,
            "filled_quantity": data.filled_quantity,
            "status": data.status,
            "time_in_force": data.time_in_force,
            "price": data.price,
            "average_price": getattr(data, "average_price", None),
            "created_at": data.created_at,
            "updated_at": data.updated_at,
        }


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
    commission: Decimal = Decimal("0")
    stamp_tax: Decimal = Decimal("0")
    transfer_fee: Decimal = Decimal("0")
    net_amount: Decimal = Decimal("0")
    executed_at: datetime

    @model_validator(mode="before")
    @classmethod
    def _from_orm(cls, data):
        if isinstance(data, dict) or not hasattr(data, "order"):
            return data
        return {
            "execution_id": data.execution_id,
            "order_id": data.order.order_id,
            "account_id": data.account.account_id,
            "symbol": data.symbol,
            "side": data.side,
            "quantity": data.quantity,
            "price": data.price,
            "commission": data.commission,
            "stamp_tax": data.stamp_tax,
            "transfer_fee": data.transfer_fee,
            "net_amount": data.net_amount,
            "executed_at": data.executed_at,
        }


class OrderListResponse(BaseModel):
    """Paginated order list response."""

    orders: List[OrderSummary]


class ExecutionListResponse(BaseModel):
    """Execution list response."""

    executions: List[Execution]
