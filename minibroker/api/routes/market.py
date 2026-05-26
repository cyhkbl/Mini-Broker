"""Market data endpoints."""
from __future__ import annotations

from decimal import Decimal
from typing import Dict, List, Optional

from fastapi import APIRouter
from pydantic import BaseModel

from minibroker.core.services.market_data import MarketDataService

router = APIRouter()

# Singleton market data service
market_data = MarketDataService()


class QuoteResponse(BaseModel):
    """L1 quote response."""
    symbol: str
    bid_price: Decimal
    bid_size: Decimal
    ask_price: Decimal
    ask_size: Decimal
    last_price: Decimal
    last_size: Decimal
    timestamp: float


class PriceResponse(BaseModel):
    """Simple price response."""
    symbol: str
    last_price: Decimal


@router.get("/quote/{symbol}", response_model=QuoteResponse, summary="Get L1 quote")
def get_quote(symbol: str):
    """Get current Level 1 quote for a symbol."""
    quote = market_data.get_quote(symbol.upper())
    if not quote:
        return {"error": f"No quote available for {symbol}"}
    return QuoteResponse(
        symbol=quote.symbol,
        bid_price=quote.bid_price,
        bid_size=quote.bid_size,
        ask_price=quote.ask_price,
        ask_size=quote.ask_size,
        last_price=quote.last_price,
        last_size=quote.last_size,
        timestamp=quote.timestamp,
    )


@router.get("/price/{symbol}", response_model=PriceResponse, summary="Get last price")
def get_price(symbol: str):
    """Get last traded price for a symbol."""
    price = market_data.get_last_price(symbol.upper())
    if price is None:
        return {"error": f"No price available for {symbol}"}
    return PriceResponse(symbol=symbol.upper(), last_price=price)


@router.get("/quotes", response_model=Dict[str, QuoteResponse], summary="Get all quotes")
def get_all_quotes():
    """Get all cached L1 quotes."""
    quotes = market_data.get_all_quotes()
    return {
        sym: QuoteResponse(
            symbol=q.symbol,
            bid_price=q.bid_price,
            bid_size=q.bid_size,
            ask_price=q.ask_price,
            ask_size=q.ask_size,
            last_price=q.last_price,
            last_size=q.last_size,
            timestamp=q.timestamp,
        )
        for sym, q in quotes.items()
    }
