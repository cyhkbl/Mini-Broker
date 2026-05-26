"""Risk management service to evaluate orders against configured rules."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import List, Optional

import structlog
from sqlalchemy.orm import Session

from minibroker.core.exceptions import BrokerError
from minibroker.core.models.trade import OrderCreate, OrderSide
from minibroker.database import crud, models

logger = structlog.get_logger(__name__)


class RiskService:
    """Simple rule-based risk checks with usage tracking."""

    def __init__(self) -> None:
        pass

    def validate_order(
        self,
        db: Session,
        order: OrderCreate,
        *,
        reference_price: Optional[Decimal] = None,
        now: Optional[datetime] = None,
    ) -> None:
        """Validate an order against risk rules; raises BrokerError on violation."""

        account = crud.get_account_by_code(db, order.account_id)
        if not account:
            raise BrokerError(f"account {order.account_id} not found", status_code=404)

        current_time = now or datetime.now(timezone.utc)
        rules = crud.list_risk_rules(db, enabled=True, limit=500)
        positions = {p.symbol: p for p in account.positions}  # eager if loaded
        trade_count_today = self._get_trade_count_today(account, current_time.date())

        for rule in rules:
            self._check_rule(rule, order, positions, trade_count_today, current_time, reference_price)

    def _check_rule(
        self,
        rule: models.RiskRule,
        order: OrderCreate,
        positions: dict,
        trade_count_today: int,
        now: datetime,
        reference_price: Optional[Decimal],
    ) -> None:
        """Check a single rule; raises on violation."""

        # Max order quantity
        if rule.max_order_quantity is not None and Decimal(order.quantity) > rule.max_order_quantity:
            raise BrokerError(f"order quantity exceeds limit {rule.max_order_quantity}", status_code=400)

        # Per-symbol position limit (buy only increases)
        if rule.max_position_per_symbol is not None and order.side == OrderSide.BUY:
            pos = positions.get(order.symbol)
            current_qty = pos.quantity if pos else Decimal("0")
            if current_qty + Decimal(order.quantity) > rule.max_position_per_symbol:
                raise BrokerError("position limit exceeded for symbol", status_code=400)

        # Total position limit (buy only increases)
        if rule.max_total_position is not None and order.side == OrderSide.BUY:
            total_qty = sum(p.quantity for p in positions.values())
            if total_qty + Decimal(order.quantity) > rule.max_total_position:
                raise BrokerError("total position limit exceeded", status_code=400)

        # Daily trade count
        if rule.daily_trade_count_limit is not None and trade_count_today >= rule.daily_trade_count_limit:
            raise BrokerError("daily trade count limit reached", status_code=400)

        # Price deviation check if reference price provided
        if rule.price_deviation_limit is not None and order.price is not None and reference_price:
            deviation = abs(Decimal(order.price) - reference_price) / reference_price
            if deviation > rule.price_deviation_limit:
                raise BrokerError("order price deviation exceeds limit", status_code=400)

        # Trading window check
        if rule.trading_start_time and rule.trading_end_time:
            current_t = now.time()
            if not (rule.trading_start_time <= current_t <= rule.trading_end_time):
                raise BrokerError("order outside trading window", status_code=400)

    def _get_trade_count_today(self, account: models.Account, today: date) -> int:
        """Count orders created today for the account."""

        return sum(1 for o in account.orders if o.created_at.date() == today)

    def list_rules(self, db: Session) -> List[models.RiskRule]:
        """Return all risk rules."""

        return crud.list_risk_rules(db, limit=500)

    def update_rule(self, db: Session, rule_key: str, **updates) -> models.RiskRule:
        """Update a risk rule with provided fields."""

        rule = crud.get_risk_rule(db, rule_key)
        if not rule:
            raise BrokerError("risk rule not found", status_code=404)
        result = crud.update_risk_rule(db, rule=rule, **updates)
        db.commit()
        return result

    def record_limit_usage(
        self,
        db: Session,
        *,
        account: models.Account,
        rule_key: str,
        used_value: Decimal,
        as_of_date: Optional[date] = None,
        limit_value: Optional[Decimal] = None,
    ) -> models.RiskLimitUsage:
        """Upsert per-rule usage consumption."""

        return crud.upsert_risk_limit_usage(
            db,
            account=account,
            rule_key=rule_key,
            as_of_date=as_of_date,
            limit_value=limit_value,
            used_value=used_value,
        )
