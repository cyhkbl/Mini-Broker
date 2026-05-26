"""Operational endpoints: health, readiness, and metrics."""
from fastapi import APIRouter, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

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
