"""Tests for risk rule DSL engine."""
from decimal import Decimal

from minibroker.core.services.risk_dsl import RiskRuleEngine, RuleContext


def test_add_and_list_rules():
    engine = RiskRuleEngine()
    engine.add_rule("max_qty", "order.quantity > 1000", "Max order quantity")
    engine.add_rule("min_balance", "account.balance < 100", "Min balance")

    rules = engine.list_rules()
    assert len(rules) == 2
    assert rules[0]["name"] == "max_qty"
    assert rules[1]["expression"] == "account.balance < 100"


def test_remove_rule():
    engine = RiskRuleEngine()
    engine.add_rule("max_qty", "order.quantity > 1000")
    assert engine.remove_rule("max_qty") is True
    assert engine.remove_rule("nonexistent") is False
    assert len(engine.list_rules()) == 0


def test_evaluate_no_violations():
    engine = RiskRuleEngine()
    engine.add_rule("max_qty", "order.quantity > 1000")

    ctx = RuleContext(order_quantity=Decimal("500"))
    violations = engine.evaluate(ctx)
    assert violations == []


def test_evaluate_with_violations():
    engine = RiskRuleEngine()
    engine.add_rule("max_qty", "order.quantity > 1000")

    ctx = RuleContext(order_quantity=Decimal("1500"))
    violations = engine.evaluate(ctx)
    assert violations == ["max_qty"]


def test_multiple_rules_mixed_results():
    engine = RiskRuleEngine()
    engine.add_rule("max_qty", "order.quantity > 1000")
    engine.add_rule("min_balance", "account.balance < 100")

    ctx = RuleContext(order_quantity=Decimal("1500"), account_balance=Decimal("5000"))
    violations = engine.evaluate(ctx)
    assert violations == ["max_qty"]  # balance rule passes (5000 not < 100)


def test_field_to_field_comparison():
    engine = RiskRuleEngine()
    engine.add_rule("no_overspend", "order.quantity > account.balance")

    ctx = RuleContext(order_quantity=Decimal("100"), account_balance=Decimal("500"))
    assert engine.evaluate(ctx) == []  # 100 not > 500

    ctx = RuleContext(order_quantity=Decimal("600"), account_balance=Decimal("500"))
    assert engine.evaluate(ctx) == ["no_overspend"]  # 600 > 500


def test_all_operators():
    engine = RiskRuleEngine()
    engine.add_rule("gt", "order.quantity > 100")
    engine.add_rule("ge", "order.quantity >= 100")
    engine.add_rule("lt", "order.quantity < 100")
    engine.add_rule("le", "order.quantity <= 100")
    engine.add_rule("eq", "order.quantity == 100")
    engine.add_rule("ne", "order.quantity != 100")

    ctx = RuleContext(order_quantity=Decimal("100"))
    violations = engine.evaluate(ctx)
    # Rule is violated when condition is True: 100>100=F, 100>=100=T, 100<100=F, 100<=100=T, 100==100=T, 100!=100=F
    assert "gt" not in violations
    assert "ge" in violations
    assert "lt" not in violations
    assert "le" in violations
    assert "eq" in violations
    assert "ne" not in violations


def test_invalid_expression():
    engine = RiskRuleEngine()
    try:
        engine.add_rule("bad", "order.quantity > 100 extra")
        assert False, "Should raise ValueError"
    except ValueError:
        pass


def test_unknown_operator():
    engine = RiskRuleEngine()
    try:
        engine.add_rule("bad", "order.quantity ** 100")
        assert False, "Should raise ValueError"
    except ValueError:
        pass


def test_validate_raises_on_violation():
    from minibroker.core.exceptions import BrokerError

    engine = RiskRuleEngine()
    engine.add_rule("max_qty", "order.quantity > 1000")

    ctx = RuleContext(order_quantity=Decimal("500"))
    engine.validate(ctx)  # Should not raise

    ctx = RuleContext(order_quantity=Decimal("1500"))
    try:
        engine.validate(ctx)
        assert False, "Should raise BrokerError"
    except BrokerError as e:
        assert "max_qty" in str(e)


def test_position_quantity_rule():
    engine = RiskRuleEngine()
    engine.add_rule("max_position", "position.quantity > 5000")

    ctx = RuleContext(position_quantity=Decimal("3000"))
    assert engine.evaluate(ctx) == []

    ctx = RuleContext(position_quantity=Decimal("6000"))
    assert engine.evaluate(ctx) == ["max_position"]
