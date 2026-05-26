"""FIX gateway tests."""
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from minibroker.core.fix.message import FIXMessage, MsgType, Tag, SOH
from minibroker.core.fix.gateway import FIXGateway
from minibroker.core.services import MatchingEngine, TradingService
from minibroker.database import crud, models


@pytest.fixture()
def db_factory():
    engine = create_engine("sqlite:///:memory:", future=True)
    models.Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

    # Seed test account
    with Session() as db:
        acct = crud.create_account(db, account_id="fix-client", name="FIX Client")
        crud.update_account_balances(db, account=acct, available_balance=Decimal("1000000"), total_equity=Decimal("1000000"))
        db.commit()

    return Session


@pytest.fixture()
def gateway(db_factory):
    matching_engine = MatchingEngine()
    trading_service = TradingService(matching_engine=matching_engine)
    return FIXGateway(trading_service=trading_service, db_session_factory=db_factory)


def _build_new_order(cl_ord_id: str, side: str = "1", price: str = "100", qty: str = "10"):
    """Build a NewOrderSingle FIX message."""
    fields = {
        Tag.MSG_TYPE: MsgType.NEW_ORDER_SINGLE,
        Tag.CL_ORD_ID: cl_ord_id,
        Tag.SYMBOL: "AAPL",
        Tag.SIDE: side,
        Tag.ORDER_QTY: qty,
        Tag.PRICE: price,
        Tag.ORD_TYPE: "2",  # Limit
        Tag.TIME_IN_FORCE: "0",  # Day
        Tag.TRANSACT_TIME: "20260101-00:00:00",
    }
    msg = FIXMessage(fields)
    return msg.encode()


def _build_cancel(orig_cl_ord_id: str, cl_ord_id: str):
    """Build an OrderCancelRequest FIX message."""
    fields = {
        Tag.MSG_TYPE: MsgType.ORDER_CANCEL_REQUEST,
        Tag.CL_ORD_ID: cl_ord_id,
        Tag.ORIG_CL_ORD_ID: orig_cl_ord_id,
        Tag.SYMBOL: "AAPL",
        Tag.SIDE: "1",
        Tag.ORDER_QTY: "10",
        Tag.TRANSACT_TIME: "20260101-00:00:00",
    }
    msg = FIXMessage(fields)
    return msg.encode()


def test_fix_new_order(gateway):
    """NewOrderSingle should return ExecutionReport."""
    raw = _build_new_order("ord-001")
    response = gateway.handle_raw_message(raw)
    assert response is not None

    msg = FIXMessage.parse(response)
    assert msg.msg_type == MsgType.EXECUTION_REPORT
    assert msg.get(Tag.CL_ORD_ID) == "ord-001"
    assert msg.get(Tag.SYMBOL) == "AAPL"


def test_fix_cancel_order(gateway):
    """OrderCancelRequest should cancel existing order."""
    # First, submit an order
    raw = _build_new_order("ord-002")
    gateway.handle_raw_message(raw)

    # Then cancel it
    raw = _build_cancel("ord-002", "cancel-001")
    response = gateway.handle_raw_message(raw)
    assert response is not None

    msg = FIXMessage.parse(response)
    assert msg.msg_type == MsgType.EXECUTION_REPORT
    assert msg.get(Tag.ORD_STATUS) == "4"  # Cancelled


def test_fix_duplicate_cl_ord_id(gateway):
    """Duplicate ClOrdID should return existing order (idempotency)."""
    raw = _build_new_order("ord-003")
    response1 = gateway.handle_raw_message(raw)
    response2 = gateway.handle_raw_message(raw)

    msg1 = FIXMessage.parse(response1)
    msg2 = FIXMessage.parse(response2)
    assert msg1.get(Tag.ORDER_ID) == msg2.get(Tag.ORDER_ID)


def test_fix_message_parse_encode():
    """FIX message should round-trip parse/encode."""
    fields = {
        Tag.MSG_TYPE: MsgType.HEARTBEAT,
        Tag.SENDER_COMP_ID: "TEST",
        Tag.TARGET_COMP_ID: "BROKER",
        Tag.MSG_SEQ_NUM: "1",
    }
    msg = FIXMessage(fields)
    encoded = msg.encode()

    # Re-parse
    parsed = FIXMessage.parse(encoded)
    assert parsed.msg_type == MsgType.HEARTBEAT
    assert parsed.get(Tag.SENDER_COMP_ID) == "TEST"
    assert FIXMessage.validate_checksum(encoded)
