"""Backtest API endpoints."""
from __future__ import annotations

from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, UploadFile, File
from pydantic import BaseModel

from minibroker.core.models.trade import OrderSide, OrderType
from minibroker.core.services.backtest import BacktestEngine, BacktestOrder, load_orders_csv

router = APIRouter()


class BacktestOrderRequest(BaseModel):
    """Single order for backtest."""
    timestamp: str
    symbol: str
    side: OrderSide
    order_type: OrderType = OrderType.LIMIT
    quantity: Decimal
    price: Optional[Decimal] = None


class BacktestRequest(BaseModel):
    """Backtest request payload."""
    orders: List[BacktestOrderRequest]


class BacktestResponse(BaseModel):
    """Backtest results."""
    total_trades: int
    total_pnl: Decimal
    win_trades: int
    loss_trades: int
    max_drawdown: Decimal
    trades: List[dict]


@router.post("/run", response_model=BacktestResponse, summary="Run backtest")
def run_backtest(payload: BacktestRequest):
    """Execute orders through the matching engine and return results."""
    engine = BacktestEngine()
    orders = [
        BacktestOrder(
            timestamp=o.timestamp,
            symbol=o.symbol,
            side=o.side,
            order_type=o.order_type,
            quantity=o.quantity,
            price=o.price,
        )
        for o in payload.orders
    ]
    result = engine.run(orders)

    return BacktestResponse(
        total_trades=result.total_trades,
        total_pnl=result.total_pnl,
        win_trades=result.win_trades,
        loss_trades=result.loss_trades,
        max_drawdown=result.max_drawdown,
        trades=[
            {
                "timestamp": t.timestamp,
                "symbol": t.symbol,
                "side": t.side.value,
                "price": str(t.price),
                "quantity": str(t.quantity),
                "pnl": str(t.pnl),
            }
            for t in result.trades
        ],
    )


@router.post("/upload", response_model=BacktestResponse, summary="Run backtest from CSV")
async def upload_backtest(file: UploadFile = File(...)):
    """Upload CSV file with orders and run backtest."""
    content = await file.read()
    orders = load_orders_csv(content.decode("utf-8"))
    engine = BacktestEngine()
    result = engine.run(orders)

    return BacktestResponse(
        total_trades=result.total_trades,
        total_pnl=result.total_pnl,
        win_trades=result.win_trades,
        loss_trades=result.loss_trades,
        max_drawdown=result.max_drawdown,
        trades=[
            {
                "timestamp": t.timestamp,
                "symbol": t.symbol,
                "side": t.side.value,
                "price": str(t.price),
                "quantity": str(t.quantity),
                "pnl": str(t.pnl),
            }
            for t in result.trades
        ],
    )
