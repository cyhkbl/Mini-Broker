"""API tests for account endpoints."""
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from minibroker.database import crud, models
from minibroker.database.session import get_db_session
from main import app


@pytest.fixture()
def client_with_db():
    """Provide a FastAPI TestClient backed by an in-memory SQLite DB."""

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, future=True, poolclass=StaticPool)
    models.Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

    def override_db_session():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db_session] = override_db_session

    with TestClient(app) as client:
        yield client, TestingSessionLocal

    app.dependency_overrides.clear()


def test_account_statement(client_with_db):
    client, SessionLocal = client_with_db

    with SessionLocal() as db:
        acct = crud.create_account(db, account_id="acct-1", name="Account One")
        crud.create_cash_flow(
            db,
            account=acct,
            flow_type="deposit",
            amount=Decimal("1000"),
            balance_after=Decimal("1000"),
        )
        position = crud.ensure_position(db, account=acct, symbol="ABC")
        crud.update_position(
            db,
            position=position,
            quantity=Decimal("10"),
            available_quantity=Decimal("10"),
            average_price=Decimal("10"),
            market_value=Decimal("100"),
        )
        db.commit()

    resp = client.get("/api/v1/account/statement", params={"account_id": "acct-1"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["account_id"] == "acct-1"
    assert len(body["positions"]) == 1
    assert len(body["cash_flows"]) == 1
    assert Decimal(body["cash_flows"][0]["amount"]) == Decimal("1000")
