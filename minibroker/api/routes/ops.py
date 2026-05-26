"""Operational endpoints: health, readiness, metrics, and settlement."""
from fastapi import APIRouter, Depends, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy.orm import Session

from minibroker.database.session import get_db_session

router = APIRouter()


@router.get("/healthz", summary="Liveness probe")
def healthz() -> dict:
    """Return 200 if the process is alive."""
    return {"status": "ok"}


@router.get("/readyz", summary="Readiness probe")
def readyz() -> dict:
    """Return 200 if the service is ready to accept requests."""
    # Could check DB connectivity, matching engine state, etc.
    return {"status": "ready"}


@router.get("/metrics", summary="Prometheus metrics")
def metrics() -> Response:
    """Expose Prometheus metrics."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@router.post("/settle", summary="Run T+1 settlement")
def run_settlement(db: Session = Depends(get_db_session)) -> dict:
    """End-of-day T+1 settlement: make all unsettled shares available for trading.

    Should be called once per trading day (e.g., at market open).
    """
    from minibroker.core.services.settlement import SettlementService

    svc = SettlementService()
    count = svc.settle_all(db)
    return {"settled_positions": count}
