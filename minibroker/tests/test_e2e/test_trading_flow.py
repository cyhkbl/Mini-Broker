"""End-to-end trading flow tests.

Requires: docker-compose up -d
Run: pytest minibbroker/tests/test_e2e/ -v -m e2e
"""
import uuid
from decimal import Decimal

import pytest

pytestmark = pytest.mark.e2e


def test_health_and_ready(api):
    """Service is healthy and ready."""
    assert api.get("/ops/healthz").status_code == 200
    assert api.get("/ops/readyz").status_code == 200


def test_auth_flow(api):
    """Login and access protected endpoint."""
    token = api.login()
    assert token
    assert api.get("/account/statement", params={"account_id": "test"}).status_code in (200, 404)


def test_full_trading_flow(api):
    """Create account → deposit → submit order → check execution."""
    api.login()
    acct_id = f"e2e-{uuid.uuid4().hex[:8]}"

    # Create account
    resp = api.post("/account/create", json={
        "account_id": acct_id,
        "name": "E2E Test Account",
    })
    assert resp.status_code == 200

    # Deposit funds
    resp = api.post(f"/account/{acct_id}/deposit", json={
        "amount": "100000",
        "currency": "CNY",
    })
    assert resp.status_code == 200

    # Submit buy order
    resp = api.post("/trade/order", json={
        "account_id": acct_id,
        "symbol": "600000",
        "side": "buy",
        "order_type": "limit",
        "quantity": "100",
        "price": "10.50",
        "time_in_force": "day",
    })
    assert resp.status_code == 200
    order = resp.json()
    assert order["symbol"] == "600000"
    assert order["side"] == "buy"

    # Check order in list
    resp = api.get("/trade/orders", params={"account_id": acct_id})
    assert resp.status_code == 200
    assert len(resp.json()) >= 1

    # Check account statement
    resp = api.get("/account/statement", params={"account_id": acct_id})
    assert resp.status_code == 200
    statement = resp.json()
    assert statement["account_id"] == acct_id


def test_market_data(api):
    """Market data endpoints return quotes."""
    api.login()
    resp = api.get("/market/quotes")
    assert resp.status_code == 200


def test_risk_dsl_flow(api):
    """Add rule → validate order."""
    api.login()

    # Add rule
    resp = api.post("/risk-dsl/rule", json={
        "name": "max_qty_e2e",
        "expression": "order.quantity > 500",
        "description": "E2E test rule",
    })
    assert resp.status_code == 200

    # List rules
    resp = api.get("/risk-dsl/rules")
    assert resp.status_code == 200

    # Validate against rule
    resp = api.post("/risk-dsl/validate", json={
        "order_quantity": "100",
        "order_price": "10",
        "order_side": "buy",
    })
    assert resp.status_code == 200
    assert resp.json()["passed"] is True

    resp = api.post("/risk-dsl/validate", json={
        "order_quantity": "600",
        "order_price": "10",
        "order_side": "buy",
    })
    assert resp.status_code == 200
    assert resp.json()["passed"] is False
    assert "max_qty_e2e" in resp.json()["violations"]


def test_metrics_endpoint(api):
    """Prometheus metrics are exposed."""
    resp = api.get("/ops/metrics")
    assert resp.status_code == 200
    assert "orders_submitted" in resp.text or "python_info" in resp.text
