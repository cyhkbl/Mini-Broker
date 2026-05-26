"""API integration tests for trading and account endpoints."""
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


def test_trade_order_flow(client_with_db):
    client, SessionLocal = client_with_db

    # Seed accounts with balance/positions
    with SessionLocal() as db:
        buyer = crud.create_account(db, account_id="buyer-1", name="Buyer One")
        crud.update_account_balances(db, account=buyer, available_balance=Decimal("100000"), total_equity=Decimal("100000"))
        seller = crud.create_account(db, account_id="seller-1", name="Seller One")
        pos = crud.ensure_position(db, account=seller, symbol="AAPL")
        crud.update_position(db, position=pos, quantity=Decimal("100"), available_quantity=Decimal("100"), average_price=Decimal("5"), market_value=Decimal("500"))
        db.commit()

    # Rest a sell order
    sell_payload = {
        "account_id": "seller-1",
        "symbol": "AAPL",
        "side": "sell",
        "order_type": "limit",
        "quantity": "100",
        "price": "10",
        "time_in_force": "day",
    }
    sell_resp = client.post("/api/v1/trade/order", json=sell_payload)
    assert sell_resp.status_code == 200
    sell_body = sell_resp.json()
    assert sell_body["order"]["status"] == "pending"
    assert sell_body["executions"] == []

    # Submit crossing buy order
    buy_payload = {
        "account_id": "buyer-1",
        "symbol": "AAPL",
        "side": "buy",
        "order_type": "limit",
        "quantity": "30",
        "price": "11",
        "time_in_force": "day",
    }
    buy_resp = client.post("/api/v1/trade/order", json=buy_payload)
    assert buy_resp.status_code == 200
    buy_body = buy_resp.json()
    assert buy_body["order"]["status"] == "filled"
    assert len(buy_body["executions"]) == 1
    assert Decimal(buy_body["executions"][0]["price"]) == Decimal("10")
    assert Decimal(buy_body["executions"][0]["quantity"]) == Decimal("30")
    # Verify fee fields present
    assert "commission" in buy_body["executions"][0]
    assert "stamp_tax" in buy_body["executions"][0]
    assert "transfer_fee" in buy_body["executions"][0]
    assert "net_amount" in buy_body["executions"][0]

    # Each side gets one execution; buyer sees only their side
    exec_resp = client.get("/api/v1/trade/executions", params={"account_id": "buyer-1"})
    assert exec_resp.status_code == 200
    execs = exec_resp.json()["executions"]
    assert len(execs) == 1

    # Buyer positions should reflect filled quantity
    pos_resp = client.get("/api/v1/account/positions", params={"account_id": "buyer-1"})
    assert pos_resp.status_code == 200
    portfolio = pos_resp.json()
    assert portfolio["account_id"] == "buyer-1"
    assert len(portfolio["positions"]) == 1
    assert Decimal(portfolio["positions"][0]["quantity"]) == Decimal("30")
