"""API integration tests for risk endpoints."""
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


def test_risk_rules_list_and_update(client_with_db):
    client, SessionLocal = client_with_db

    with SessionLocal() as db:
        crud.create_risk_rule(db, rule_key="daily-count", daily_trade_count_limit=10, description="daily cap")
        db.commit()

    list_resp = client.get("/api/v1/risk/rules")
    assert list_resp.status_code == 200
    rules = list_resp.json()["rules"]
    assert len(rules) == 1
    assert rules[0]["rule_key"] == "daily-count"
    assert rules[0]["description"] == "daily cap"

    update_resp = client.put("/api/v1/risk/rules/daily-count", json={"enabled": False, "description": "updated"})
    assert update_resp.status_code == 200
    assert update_resp.json() == {"status": "updated"}

    list_resp = client.get("/api/v1/risk/rules")
    rules = list_resp.json()["rules"]
    assert rules[0]["enabled"] is False
    assert rules[0]["description"] == "updated"
