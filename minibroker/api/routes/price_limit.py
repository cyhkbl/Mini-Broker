"""Price limit and call auction endpoints."""
from __future__ import annotations

from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from minibroker.core.services.auction import AuctionOrder, CallAuction
from minibroker.core.services.price_limit import BoardType, PriceLimitService

router = APIRouter()
price_service = PriceLimitService()
# Per-symbol call auction pools
_auction_pools: dict[str, CallAuction] = {}


# --- Price Limit ---

class RegisterLimitRequest(BaseModel):
    symbol: str
    previous_close: Decimal
    board_type: BoardType = BoardType.MAIN
    is_new_listing: bool = False


class LimitResponse(BaseModel):
    symbol: str
    lower_limit: Optional[Decimal]
    upper_limit: Optional[Decimal]


class CheckPriceRequest(BaseModel):
    symbol: str
    price: Decimal


@router.post("/limit/register", summary="Register price limit config")
def register_limit(payload: RegisterLimitRequest):
    price_service.register(
        symbol=payload.symbol,
        previous_close=payload.previous_close,
        board_type=payload.board_type,
        is_new_listing=payload.is_new_listing,
    )
    limits = price_service.get_limits(payload.symbol)
    return LimitResponse(
        symbol=payload.symbol,
        lower_limit=limits[0] if limits else None,
        upper_limit=limits[1] if limits else None,
    )


@router.get("/limit/{symbol}", response_model=LimitResponse, summary="Get price limits")
def get_limits(symbol: str):
    limits = price_service.get_limits(symbol)
    if limits is None:
        raise HTTPException(status_code=404, detail="Symbol not registered")
    return LimitResponse(symbol=symbol, lower_limit=limits[0], upper_limit=limits[1])


@router.post("/limit/check", summary="Check price against limits")
def check_price(payload: CheckPriceRequest):
    try:
        price_service.check_price(payload.symbol, payload.price)
        return {"valid": True}
    except Exception as e:
        return {"valid": False, "detail": str(e)}


# --- Call Auction ---

class AuctionOrderRequest(BaseModel):
    order_id: str
    account_id: str
    side: str  # "buy" or "sell"
    price: Decimal
    quantity: Decimal


class AuctionResultResponse(BaseModel):
    symbol: str
    opening_price: Optional[str]
    matched_quantity: str
    unmatched_buy: str
    unmatched_sell: str
    executions: List[dict]


@router.post("/auction/{symbol}/order", summary="Submit order to call auction")
def submit_auction_order(symbol: str, payload: AuctionOrderRequest):
    if symbol not in _auction_pools:
        _auction_pools[symbol] = CallAuction(symbol)

    side = OrderSide.BUY if payload.side.lower() == "buy" else OrderSide.SELL
    order = AuctionOrder(
        order_id=payload.order_id,
        account_id=payload.account_id,
        symbol=symbol,
        side=side,
        price=payload.price,
        quantity=payload.quantity,
    )
    _auction_pools[symbol].add_order(order)
    return {"added": payload.order_id, "pool_size": _auction_pools[symbol].order_count}


@router.post("/auction/{symbol}/execute", response_model=AuctionResultResponse, summary="Execute call auction")
def execute_auction(symbol: str):
    pool = _auction_pools.get(symbol)
    if not pool or pool.order_count == 0:
        raise HTTPException(status_code=400, detail="No orders in auction pool")

    result = pool.execute()
    pool.clear()
    return AuctionResultResponse(
        symbol=result.symbol,
        opening_price=str(result.opening_price) if result.opening_price else None,
        matched_quantity=str(result.matched_quantity),
        unmatched_buy=str(result.unmatched_buy),
        unmatched_sell=str(result.unmatched_sell),
        executions=result.executions,
    )


# Need OrderSide import for the route
from minibroker.core.models.trade import OrderSide  # noqa: E402
