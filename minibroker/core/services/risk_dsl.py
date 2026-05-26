"""Risk rule DSL for flexible rule definitions.

Supports simple expressions like:
- order.quantity > 1000
- position.quantity + order.quantity > 5000
- order.price > reference_price * 1.1
- account.balance < order.quantity * order.price
"""
from __future__ import annotations

import operator
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Callable, Dict, Optional

import structlog

from minibroker.core.exceptions import BrokerError

logger = structlog.get_logger(__name__)

# Supported operators
OPS: Dict[str, Callable] = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne,
}


@dataclass
class RuleContext:
    """Context variables available to rule expressions."""
    order_quantity: Decimal = Decimal("0")
    order_price: Decimal = Decimal("0")
    order_side: str = ""
    position_quantity: Decimal = Decimal("0")
    position_avg_price: Decimal = Decimal("0")
    account_balance: Decimal = Decimal("0")
    account_equity: Decimal = Decimal("0")
    reference_price: Decimal = Decimal("0")
    daily_trade_count: int = 0
    symbol: str = ""


@dataclass
class RiskRule:
    """A compiled risk rule."""
    name: str
    description: str
    expression: str
    _check: Callable[[RuleContext], bool] = None

    def evaluate(self, ctx: RuleContext) -> bool:
        """Evaluate rule against context. Returns True if rule is violated."""
        if self._check:
            return self._check(ctx)
        return False


def compile_rule(expression: str) -> Callable[[RuleContext], bool]:
    """Compile a rule expression into a callable.

    The expression defines a violation condition. When the expression
    evaluates to True, the rule is considered violated.

    Supported expressions:
        field op value
        field op field

    Where field is one of:
        order.quantity, order.price, order.side
        position.quantity, position.avg_price
        account.balance, account.equity
        reference_price, daily_trade_count
        symbol

    And op is one of: >, >=, <, <=, ==, !=

    Example: "order.quantity > 1000" means the rule is violated when
    order quantity exceeds 1000.
    """
    parts = expression.strip().split()
    if len(parts) != 3:
        raise ValueError(f"Invalid expression (expected 'field op value'): {expression}")

    left_str, op_str, right_str = parts

    if op_str not in OPS:
        raise ValueError(f"Unsupported operator: {op_str}")

    op_func = OPS[op_str]

    def resolve(token: str, ctx: RuleContext) -> Any:
        """Resolve a token to a value from context."""
        field_map = {
            "order.quantity": ctx.order_quantity,
            "order.price": ctx.order_price,
            "order.side": ctx.order_side,
            "position.quantity": ctx.position_quantity,
            "position.avg_price": ctx.position_avg_price,
            "account.balance": ctx.account_balance,
            "account.equity": ctx.account_equity,
            "reference_price": ctx.reference_price,
            "daily_trade_count": ctx.daily_trade_count,
            "symbol": ctx.symbol,
        }
        if token in field_map:
            return field_map[token]
        # Try as literal
        try:
            return Decimal(token)
        except Exception:
            return token

    def check(ctx: RuleContext) -> bool:
        left = resolve(left_str, ctx)
        right = resolve(right_str, ctx)
        try:
            return op_func(left, right)
        except TypeError:
            return True  # Incomparable types = pass

    return check


class RiskRuleEngine:
    """DSL-based risk rule engine."""

    def __init__(self) -> None:
        self._rules: list[RiskRule] = []

    def add_rule(self, name: str, expression: str, description: str = "") -> RiskRule:
        """Add a rule from expression string."""
        check_fn = compile_rule(expression)
        rule = RiskRule(
            name=name,
            description=description,
            expression=expression,
            _check=check_fn,
        )
        self._rules.append(rule)
        logger.info("risk_rule_added", name=name, expression=expression)
        return rule

    def remove_rule(self, name: str) -> bool:
        """Remove a rule by name."""
        before = len(self._rules)
        self._rules = [r for r in self._rules if r.name != name]
        return len(self._rules) < before

    def evaluate(self, ctx: RuleContext) -> list[str]:
        """Evaluate all rules. Returns list of violated rule names."""
        violations = []
        for rule in self._rules:
            if rule.evaluate(ctx):
                violations.append(rule.name)
                logger.warning("risk_rule_violated", rule=rule.name, expression=rule.expression)
        return violations

    def validate(self, ctx: RuleContext) -> None:
        """Validate against all rules, raise BrokerError on first violation."""
        violations = self.evaluate(ctx)
        if violations:
            raise BrokerError(
                f"Risk rule violations: {', '.join(violations)}",
                status_code=400,
            )

    def list_rules(self) -> list[dict]:
        """List all rules."""
        return [
            {"name": r.name, "expression": r.expression, "description": r.description}
            for r in self._rules
        ]
