"""CRUD helpers for risk rules and limit usage."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from minibroker.database import models


def create_risk_rule(
    db: Session,
    *,
    rule_key: str,
    description: Optional[str] = None,
    enabled: bool = True,
    max_position_per_symbol: Optional[Decimal] = None,
    max_total_position: Optional[Decimal] = None,
    max_order_quantity: Optional[Decimal] = None,
    daily_loss_limit: Optional[Decimal] = None,
    daily_loss_limit_pct: Optional[Decimal] = None,
    daily_trade_count_limit: Optional[int] = None,
    price_deviation_limit: Optional[Decimal] = None,
    trading_start_time=None,
    trading_end_time=None,
) -> models.RiskRule:
    """Create a new risk rule definition."""

    rule = models.RiskRule(
        rule_key=rule_key,
        description=description,
        enabled=enabled,
        max_position_per_symbol=max_position_per_symbol,
        max_total_position=max_total_position,
        max_order_quantity=max_order_quantity,
        daily_loss_limit=daily_loss_limit,
        daily_loss_limit_pct=daily_loss_limit_pct,
        daily_trade_count_limit=daily_trade_count_limit,
        price_deviation_limit=price_deviation_limit,
        trading_start_time=trading_start_time,
        trading_end_time=trading_end_time,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


def get_risk_rule(db: Session, rule_key: str) -> Optional[models.RiskRule]:
    """Fetch a single risk rule by key."""

    stmt = select(models.RiskRule).where(models.RiskRule.rule_key == rule_key)
    return db.scalar(stmt)


def list_risk_rules(db: Session, *, enabled: Optional[bool] = None, limit: int = 100, offset: int = 0) -> List[models.RiskRule]:
    """List risk rules with optional enabled filter."""

    stmt = select(models.RiskRule)
    if enabled is not None:
        stmt = stmt.where(models.RiskRule.enabled == enabled)
    stmt = stmt.order_by(models.RiskRule.created_at.desc()).offset(offset).limit(limit)
    return list(db.scalars(stmt).all())


def update_risk_rule(
    db: Session,
    *,
    rule: models.RiskRule,
    description: Optional[str] = None,
    enabled: Optional[bool] = None,
    max_position_per_symbol: Optional[Decimal] = None,
    max_total_position: Optional[Decimal] = None,
    max_order_quantity: Optional[Decimal] = None,
    daily_loss_limit: Optional[Decimal] = None,
    daily_loss_limit_pct: Optional[Decimal] = None,
    daily_trade_count_limit: Optional[int] = None,
    price_deviation_limit: Optional[Decimal] = None,
    trading_start_time=None,
    trading_end_time=None,
) -> models.RiskRule:
    """Update fields on a risk rule."""

    fields = {
        "description": description,
        "enabled": enabled,
        "max_position_per_symbol": max_position_per_symbol,
        "max_total_position": max_total_position,
        "max_order_quantity": max_order_quantity,
        "daily_loss_limit": daily_loss_limit,
        "daily_loss_limit_pct": daily_loss_limit_pct,
        "daily_trade_count_limit": daily_trade_count_limit,
        "price_deviation_limit": price_deviation_limit,
        "trading_start_time": trading_start_time,
        "trading_end_time": trading_end_time,
    }
    for attr, value in fields.items():
        if value is not None:
            setattr(rule, attr, value)
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


def upsert_risk_limit_usage(
    db: Session,
    *,
    account: models.Account,
    rule_key: str,
    as_of_date: Optional[date] = None,
    limit_value: Optional[Decimal] = None,
    used_value: Optional[Decimal] = None,
) -> models.RiskLimitUsage:
    """Create or update risk limit usage for an account/rule/date tuple."""

    as_of = as_of_date or date.today()
    stmt = select(models.RiskLimitUsage).where(
        models.RiskLimitUsage.account_id == account.id,
        models.RiskLimitUsage.rule_key == rule_key,
        models.RiskLimitUsage.as_of_date == as_of,
    )
    usage = db.scalar(stmt)
    if usage is None:
        usage = models.RiskLimitUsage(
            account_id=account.id,
            rule_key=rule_key,
            as_of_date=as_of,
            limit_value=limit_value,
            used_value=used_value or Decimal("0"),
        )
    else:
        if limit_value is not None:
            usage.limit_value = limit_value
        if used_value is not None:
            usage.used_value = used_value

    db.add(usage)
    db.commit()
    db.refresh(usage)
    return usage


def list_risk_limit_usage(
    db: Session,
    *,
    account: Optional[models.Account] = None,
    rule_key: Optional[str] = None,
    as_of_date: Optional[date] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[models.RiskLimitUsage]:
    """List risk limit usage entries with optional filters."""

    stmt = select(models.RiskLimitUsage)
    if account:
        stmt = stmt.where(models.RiskLimitUsage.account_id == account.id)
    if rule_key:
        stmt = stmt.where(models.RiskLimitUsage.rule_key == rule_key)
    if as_of_date:
        stmt = stmt.where(models.RiskLimitUsage.as_of_date == as_of_date)
    stmt = stmt.order_by(models.RiskLimitUsage.updated_at.desc()).offset(offset).limit(limit)
    return list(db.scalars(stmt).all())
