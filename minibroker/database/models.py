
"""SQLAlchemy models for the mini broker domain."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Account(Base):
    """Brokerage account with balances and ownership metadata."""

    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True)
    account_id = Column(String(32), unique=True, nullable=False, index=True)
    name = Column(String(128), nullable=False)
    currency = Column(String(8), nullable=False, default="USD")
    available_balance = Column(Numeric(20, 4), nullable=False, default=0)
    frozen_balance = Column(Numeric(20, 4), nullable=False, default=0)
    total_equity = Column(Numeric(20, 4), nullable=False, default=0)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    positions = relationship("Position", back_populates="account", cascade="all, delete-orphan")
    orders = relationship("Order", back_populates="account", cascade="all, delete-orphan")
    cash_flows = relationship("CashFlow", back_populates="account", cascade="all, delete-orphan")


class Position(Base):
    """Per-account holdings for a given symbol."""

    __tablename__ = "positions"
    __table_args__ = (
        UniqueConstraint("account_id", "symbol", name="uq_positions_account_symbol"),
    )

    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False, index=True)
    symbol = Column(String(16), nullable=False, index=True)
    quantity = Column(Numeric(20, 4), nullable=False, default=0)
    available_quantity = Column(Numeric(20, 4), nullable=False, default=0)
    average_price = Column(Numeric(20, 4), nullable=False, default=0)
    market_value = Column(Numeric(20, 4), nullable=False, default=0)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    account = relationship("Account", back_populates="positions")


class Order(Base):
    """Order record capturing intent, state, and lifecycle timestamps."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_orders_quantity_positive"),
        CheckConstraint("filled_quantity >= 0", name="ck_orders_filled_nonnegative"),
        CheckConstraint(
            "(order_type = 'market' and price IS NULL) or (order_type = 'limit' and price > 0)",
            name="ck_orders_price_valid",
        ),
        UniqueConstraint("account_id", "cl_ord_id", name="uq_orders_account_cl_ord_id"),
        Index("ix_orders_symbol_status", "symbol", "status"),
    )

    id = Column(Integer, primary_key=True)
    order_id = Column(String(36), unique=True, nullable=False, index=True)
    cl_ord_id = Column(String(64), nullable=True, index=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False, index=True)
    symbol = Column(String(16), nullable=False, index=True)
    side = Column(String(4), nullable=False)  # buy/sell
    order_type = Column(String(10), nullable=False, default="limit")  # limit/market
    price = Column(Numeric(20, 4), nullable=True)
    quantity = Column(Numeric(20, 4), nullable=False)
    filled_quantity = Column(Numeric(20, 4), nullable=False, default=0)
    status = Column(String(16), nullable=False, default="pending")
    time_in_force = Column(String(8), nullable=False, default="day")  # day/gtc
    valid_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    account = relationship("Account", back_populates="orders")
    executions = relationship("Execution", back_populates="order", cascade="all, delete-orphan")


class Execution(Base):
    """Execution fills against an order."""

    __tablename__ = "executions"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_executions_quantity_positive"),
        CheckConstraint("price > 0", name="ck_executions_price_positive"),
        Index("ix_executions_symbol_time", "symbol", "executed_at"),
    )

    id = Column(Integer, primary_key=True)
    execution_id = Column(String(36), unique=True, nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False, index=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False, index=True)
    symbol = Column(String(16), nullable=False, index=True)
    side = Column(String(4), nullable=False)
    quantity = Column(Numeric(20, 4), nullable=False)
    price = Column(Numeric(20, 4), nullable=False)
    commission = Column(Numeric(20, 4), nullable=False, default=0)
    stamp_tax = Column(Numeric(20, 4), nullable=False, default=0)
    transfer_fee = Column(Numeric(20, 4), nullable=False, default=0)
    net_amount = Column(Numeric(20, 4), nullable=False, default=0)
    executed_at = Column(DateTime, default=_utcnow, nullable=False)

    order = relationship("Order", back_populates="executions")
    account = relationship("Account")


class CashFlow(Base):
    """Cash movement records for an account."""

    __tablename__ = "cash_flows"
    __table_args__ = (
        CheckConstraint("amount <> 0", name="ck_cash_flows_amount_nonzero"),
    )

    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False, index=True)
    flow_type = Column(String(32), nullable=False)  # deposit/withdrawal/trade_pnl/fee/etc
    amount = Column(Numeric(20, 4), nullable=False)
    currency = Column(String(8), nullable=False, default="USD")
    description = Column(String(255), nullable=True)
    balance_after = Column(Numeric(20, 4), nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    account = relationship("Account", back_populates="cash_flows")


class RiskRule(Base):
    """Configurable risk rules applied system-wide."""

    __tablename__ = "risk_rules"

    id = Column(Integer, primary_key=True)
    rule_key = Column(String(64), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    enabled = Column(Boolean, default=True, nullable=False)
    max_position_per_symbol = Column(Numeric(20, 4), nullable=True)
    max_total_position = Column(Numeric(20, 4), nullable=True)
    max_order_quantity = Column(Numeric(20, 4), nullable=True)
    daily_loss_limit = Column(Numeric(20, 4), nullable=True)
    daily_loss_limit_pct = Column(Numeric(8, 4), nullable=True)
    daily_trade_count_limit = Column(Integer, nullable=True)
    price_deviation_limit = Column(Numeric(8, 4), nullable=True)
    trading_start_time = Column(Time, nullable=True)
    trading_end_time = Column(Time, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class RiskLimitUsage(Base):
    """Tracks per-account risk usage against configured limits."""

    __tablename__ = "risk_limits"
    __table_args__ = (
        UniqueConstraint("account_id", "rule_key", "as_of_date", name="uq_risk_limits_account_rule_date"),
    )

    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False, index=True)
    rule_key = Column(String(64), nullable=False)
    limit_value = Column(Numeric(20, 4), nullable=True)
    used_value = Column(Numeric(20, 4), nullable=False, default=0)
    as_of_date = Column(Date, nullable=False, default=date.today)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    account = relationship("Account")


class ReconciliationRecord(Base):
    """Daily reconciliation snapshot and validation results."""

    __tablename__ = "reconciliation"

    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False, index=True)
    as_of_date = Column(Date, nullable=False, default=date.today)
    cash_opening = Column(Numeric(20, 4), nullable=False, default=0)
    cash_closing = Column(Numeric(20, 4), nullable=False, default=0)
    net_deposit = Column(Numeric(20, 4), nullable=False, default=0)
    net_trade_pnl = Column(Numeric(20, 4), nullable=False, default=0)
    is_balanced = Column(Boolean, nullable=False, default=False)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    account = relationship("Account")


class OrderEvent(Base):
    """Immutable event log for order state transitions (event sourcing)."""

    __tablename__ = "order_events"

    id = Column(Integer, primary_key=True)
    event_id = Column(String(36), unique=True, nullable=False, index=True)
    order_id = Column(String(36), nullable=False, index=True)
    account_id = Column(String(32), nullable=False, index=True)
    event_type = Column(String(32), nullable=False)  # created/matched/cancelled/rejected
    symbol = Column(String(16), nullable=False)
    side = Column(String(4), nullable=False)
    quantity = Column(String(32), nullable=False)
    price = Column(String(32), nullable=True)
    filled_quantity = Column(String(32), nullable=True)
    status_before = Column(String(16), nullable=True)
    status_after = Column(String(16), nullable=False)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


__all__ = [
    "Account",
    "Position",
    "Order",
    "Execution",
    "CashFlow",
    "RiskRule",
    "RiskLimitUsage",
    "ReconciliationRecord",
    "OrderEvent",
    "Base",
]
