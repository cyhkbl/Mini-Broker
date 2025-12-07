"""Account-related Pydantic models."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class AccountCreate(BaseModel):
    """Payload to open a new account."""

    account_id: str = Field(..., min_length=1, max_length=32)
    name: str = Field(..., min_length=1, max_length=128)
    currency: str = Field(default="USD", min_length=3, max_length=8)


class AccountBalance(BaseModel):
    """Balance snapshot for an account."""

    model_config = ConfigDict(from_attributes=True)

    account_id: str = Field(..., min_length=1)
    available_balance: Decimal = Field(..., ge=0)
    frozen_balance: Decimal = Field(..., ge=0)
    total_equity: Decimal = Field(..., ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=8)
    updated_at: datetime


class PositionSnapshot(BaseModel):
    """Holding snapshot for a symbol."""

    model_config = ConfigDict(from_attributes=True)

    symbol: str = Field(..., min_length=1, max_length=16)
    quantity: Decimal = Field(..., ge=0)
    available_quantity: Decimal = Field(..., ge=0)
    average_price: Decimal = Field(..., ge=0)
    market_value: Decimal = Field(..., ge=0)
    updated_at: datetime


class CashFlowEntry(BaseModel):
    """Cash flow record."""

    model_config = ConfigDict(from_attributes=True)

    flow_type: str = Field(..., min_length=1, max_length=32)
    amount: Decimal
    currency: str = Field(default="USD", min_length=3, max_length=8)
    description: Optional[str] = Field(default=None, max_length=255)
    balance_after: Optional[Decimal] = None
    created_at: datetime


class AccountPortfolio(BaseModel):
    """Aggregated portfolio view of an account."""

    model_config = ConfigDict(populate_by_name=True, from_attributes=True)

    account_id: str
    balances: AccountBalance
    positions: List[PositionSnapshot]


class AccountStatement(BaseModel):
    """Daily statement view combining balances, positions and cash flows."""

    model_config = ConfigDict(from_attributes=True)

    account_id: str
    as_of_date: date
    balances: AccountBalance
    positions: List[PositionSnapshot]
    cash_flows: List[CashFlowEntry]
