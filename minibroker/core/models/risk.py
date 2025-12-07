"""Risk-related Pydantic models."""
from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RiskRuleBase(BaseModel):
    """Base fields shared by risk rules."""

    rule_key: str = Field(..., min_length=1, max_length=64)
    description: Optional[str] = Field(default=None, max_length=255)
    enabled: bool = True
    max_position_per_symbol: Optional[Decimal] = Field(default=None, ge=0)
    max_total_position: Optional[Decimal] = Field(default=None, ge=0)
    max_order_quantity: Optional[Decimal] = Field(default=None, ge=0)
    daily_loss_limit: Optional[Decimal] = Field(default=None, ge=0)
    daily_loss_limit_pct: Optional[Decimal] = Field(default=None, ge=0)
    daily_trade_count_limit: Optional[int] = Field(default=None, ge=0)
    price_deviation_limit: Optional[Decimal] = Field(default=None, ge=0)
    trading_start_time: Optional[time] = None
    trading_end_time: Optional[time] = None

    @model_validator(mode="after")
    def validate_trading_window(self) -> "RiskRuleBase":
        """Ensure trading window start precedes end when both provided."""
        if self.trading_start_time and self.trading_end_time:
            if self.trading_start_time >= self.trading_end_time:
                raise ValueError("trading_start_time must be earlier than trading_end_time")
        return self


class RiskRuleCreate(RiskRuleBase):
    """Payload to create a risk rule."""

    pass


class RiskRuleUpdate(BaseModel):
    """Partial update payload for a risk rule."""

    description: Optional[str] = Field(default=None, max_length=255)
    enabled: Optional[bool] = None
    max_position_per_symbol: Optional[Decimal] = Field(default=None, ge=0)
    max_total_position: Optional[Decimal] = Field(default=None, ge=0)
    max_order_quantity: Optional[Decimal] = Field(default=None, ge=0)
    daily_loss_limit: Optional[Decimal] = Field(default=None, ge=0)
    daily_loss_limit_pct: Optional[Decimal] = Field(default=None, ge=0)
    daily_trade_count_limit: Optional[int] = Field(default=None, ge=0)
    price_deviation_limit: Optional[Decimal] = Field(default=None, ge=0)
    trading_start_time: Optional[time] = None
    trading_end_time: Optional[time] = None

    @model_validator(mode="after")
    def validate_trading_window(self) -> "RiskRuleUpdate":
        """Ensure trading window start precedes end when both provided."""
        if self.trading_start_time and self.trading_end_time:
            if self.trading_start_time >= self.trading_end_time:
                raise ValueError("trading_start_time must be earlier than trading_end_time")
        return self


class RiskRule(RiskRuleBase):
    """Risk rule with identifiers and timestamps."""

    id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RiskRuleListResponse(BaseModel):
    """Response containing a list of rules."""

    rules: List[RiskRule]


class RiskLimitUsage(BaseModel):
    """Per-account risk limit consumption."""

    account_id: str = Field(..., min_length=1, max_length=32)
    rule_key: str = Field(..., min_length=1, max_length=64)
    limit_value: Optional[Decimal] = Field(default=None, ge=0)
    used_value: Decimal = Field(default=0, ge=0)
    as_of_date: date
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RiskLimitListResponse(BaseModel):
    """Response for limits query."""

    limits: List[RiskLimitUsage]
