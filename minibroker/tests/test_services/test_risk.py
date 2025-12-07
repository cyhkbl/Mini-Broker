"""Risk service validation tests."""
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from minibroker.core.exceptions import BrokerError
from minibroker.core.models.trade import OrderCreate, OrderSide, OrderType
from minibroker.core.services import RiskService
from minibroker.database import crud, models


@pytest.fixture()
def db_session() -> Session:
    """Provide a fresh in-memory database session per test."""

    engine = create_engine("sqlite:///:memory:", future=True)
    models.Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with TestingSession() as session:
        yield session


def test_order_quantity_limit(db_session: Session):
    risk = RiskService()
    account = crud.create_account(db_session, account_id="acc-risk", name="Risk Account")
    crud.create_risk_rule(db_session, rule_key="max_order_qty", max_order_quantity=Decimal("100"))

    payload = OrderCreate(
        account_id=account.account_id,
        symbol="ABC",
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=Decimal("101"),
        price=Decimal("10"),
    )

    with pytest.raises(BrokerError):
        risk.validate_order(db_session, payload)


def test_position_per_symbol_limit(db_session: Session):
    risk = RiskService()
    account = crud.create_account(db_session, account_id="acc-pos", name="Position Account")
    crud.create_risk_rule(db_session, rule_key="pos_limit", max_position_per_symbol=Decimal("60"))

    position = crud.ensure_position(db_session, account=account, symbol="XYZ")
    crud.update_position(
        db_session,
        position=position,
        quantity=Decimal("50"),
        available_quantity=Decimal("50"),
        average_price=Decimal("10"),
        market_value=Decimal("500"),
    )

    payload = OrderCreate(
        account_id=account.account_id,
        symbol="XYZ",
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=Decimal("15"),  # would exceed 60
        price=Decimal("11"),
    )

    with pytest.raises(BrokerError):
        risk.validate_order(db_session, payload)
