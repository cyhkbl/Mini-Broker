"""Algorithmic order endpoints: TWAP and VWAP."""
from __future__ import annotations

from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from minibroker.core.models.trade import OrderSide
from minibroker.core.services.algo import AlgoService

router = APIRouter()
algo_service = AlgoService()


class TWAPRequest(BaseModel):
    """TWAP order request."""
    symbol: str
    side: OrderSide
    total_quantity: Decimal
    price: Optional[Decimal] = None
    num_slices: int = 5
    interval_seconds: int = 60


class VWAPRequest(BaseModel):
    """VWAP order request."""
    symbol: str
    side: OrderSide
    total_quantity: Decimal
    price: Optional[Decimal] = None
    volume_profile: List[Decimal]


class AlgoSliceResponse(BaseModel):
    """Slice response."""
    slice_id: str
    quantity: Decimal
    status: str
    filled_quantity: Decimal
    filled_price: Optional[Decimal] = None


class AlgoOrderResponse(BaseModel):
    """Algo order response."""
    algo_order_id: str
    algo_type: str
    symbol: str
    side: str
    total_quantity: Decimal
    filled_quantity: Decimal
    status: str
    num_slices: int
    slices: List[AlgoSliceResponse]


@router.post("/twap", response_model=AlgoOrderResponse, summary="Create TWAP order")
def create_twap(payload: TWAPRequest):
    """Create a Time-Weighted Average Price order."""
    order = algo_service.create_twap(
        symbol=payload.symbol.upper(),
        side=payload.side,
        total_quantity=payload.total_quantity,
        price=payload.price,
        num_slices=payload.num_slices,
        interval_seconds=payload.interval_seconds,
    )
    return _to_response(order)


@router.post("/vwap", response_model=AlgoOrderResponse, summary="Create VWAP order")
def create_vwap(payload: VWAPRequest):
    """Create a Volume-Weighted Average Price order."""
    order = algo_service.create_vwap(
        symbol=payload.symbol.upper(),
        side=payload.side,
        total_quantity=payload.total_quantity,
        price=payload.price,
        volume_profile=payload.volume_profile,
    )
    return _to_response(order)


@router.post("/{algo_order_id}/execute", response_model=AlgoOrderResponse, summary="Execute all pending slices")
def execute_algo(algo_order_id: str):
    """Execute all pending slices of an algo order."""
    results = algo_service.execute_all_pending(algo_order_id)
    order = algo_service.get_algo_order(algo_order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Algo order not found")
    return _to_response(order)


@router.get("/{algo_order_id}", response_model=AlgoOrderResponse, summary="Get algo order")
def get_algo(algo_order_id: str):
    """Get algo order status."""
    order = algo_service.get_algo_order(algo_order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Algo order not found")
    return _to_response(order)


@router.post("/{algo_order_id}/cancel", summary="Cancel algo order")
def cancel_algo(algo_order_id: str):
    """Cancel all pending slices."""
    success = algo_service.cancel_algo(algo_order_id)
    if not success:
        raise HTTPException(status_code=404, detail="Algo order not found")
    return {"algo_order_id": algo_order_id, "status": "cancelled"}


def _to_response(order) -> AlgoOrderResponse:
    return AlgoOrderResponse(
        algo_order_id=order.algo_order_id,
        algo_type=order.algo_type.value,
        symbol=order.symbol,
        side=order.side.value,
        total_quantity=order.total_quantity,
        filled_quantity=order.filled_quantity,
        status=order.status,
        num_slices=order.num_slices,
        slices=[
            AlgoSliceResponse(
                slice_id=s.slice_id,
                quantity=s.quantity,
                status=s.status,
                filled_quantity=s.filled_quantity,
                filled_price=s.filled_price,
            )
            for s in order.slices
        ],
    )
