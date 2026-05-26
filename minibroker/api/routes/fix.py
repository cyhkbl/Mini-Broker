"""FIX protocol endpoint."""
from fastapi import APIRouter, Request
from fastapi.responses import PlainTextResponse

from minibroker.core.fix.gateway import FIXGateway
from minibroker.core.services import MatchingEngine, TradingService
from minibroker.database.session import SessionLocal

router = APIRouter()

# FIX gateway singleton
matching_engine = MatchingEngine()
trading_service = TradingService(matching_engine=matching_engine)
fix_gateway = FIXGateway(
    trading_service=trading_service,
    db_session_factory=SessionLocal,
)


@router.post("/fix", response_class=PlainTextResponse, summary="FIX protocol endpoint")
async def fix_endpoint(request: Request):
    """Accept raw FIX messages and return responses."""
    body = await request.body()
    raw = body.decode("ascii", errors="replace")

    # FIX messages may be concatenated; split on SOH delimiter
    messages = []
    current = ""
    for char in raw:
        current += char
        if char == "\x01":
            # Check if we have a complete message (has checksum)
            if "10=" in current:
                messages.append(current)
                current = ""

    responses = []
    for msg in messages:
        response = fix_gateway.handle_raw_message(msg)
        if response:
            responses.append(response)

    return "\x01".join(responses) if responses else ""
