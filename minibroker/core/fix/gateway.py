"""FIX gateway bridging FIX messages to the trading service."""
from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Optional

import structlog
from sqlalchemy.orm import Session

from minibroker.core.models.trade import (
    OrderCreate,
    OrderSide,
    OrderType,
    TimeInForce,
)
from minibroker.core.services.trading import TradingService

from .message import FIXMessage, MsgType, Tag
from .session import FIXSession, SessionConfig

logger = structlog.get_logger(__name__)

# FIX Side values: 1=Buy, 2=Sell
FIX_SIDE_MAP = {
    "1": OrderSide.BUY,
    "2": OrderSide.SELL,
}

# FIX OrdType values: 1=Market, 2=Limit
FIX_ORD_TYPE_MAP = {
    "1": OrderType.MARKET,
    "2": OrderType.LIMIT,
}

# FIX TimeInForce values: 0=Day, 1=GTC, 3=IOC, 4=FOK
FIX_TIF_MAP = {
    "0": TimeInForce.DAY,
    "1": TimeInForce.GTC,
    "3": TimeInForce.IOC,
    "4": TimeInForce.FOK,
}


class FIXGateway:
    """FIX 4.4 gateway that converts FIX messages to trading API calls."""

    def __init__(
        self,
        trading_service: TradingService,
        db_session_factory,
    ) -> None:
        self._trading_service = trading_service
        self._db_session_factory = db_session_factory
        self._session = FIXSession(
            config=SessionConfig(),
            message_handler=self._handle_message,
        )

    def handle_raw_message(self, raw: str) -> Optional[str]:
        """Process a raw FIX message and return response."""
        return self._session.handle_message(raw)

    def _handle_message(self, msg: FIXMessage) -> Optional[FIXMessage]:
        """Route business messages to handlers."""
        msg_type = msg.msg_type

        if msg_type == MsgType.NEW_ORDER_SINGLE:
            return self._handle_new_order(msg)
        elif msg_type == MsgType.ORDER_CANCEL_REQUEST:
            return self._handle_cancel_request(msg)
        else:
            logger.warning("unhandled_fix_msg_type", msg_type=msg_type)
            return self._reject(msg, f"Unsupported message type: {msg_type}")

    def _handle_new_order(self, msg: FIXMessage) -> FIXMessage:
        """Handle NewOrderSingle (MsgType=D)."""
        cl_ord_id = msg.get(Tag.CL_ORD_ID)
        symbol = msg.get(Tag.SYMBOL)
        side_val = msg.get(Tag.SIDE)
        qty_val = msg.get_decimal(Tag.ORDER_QTY)
        price_val = msg.get_decimal(Tag.PRICE)
        ord_type_val = msg.get(Tag.ORD_TYPE)
        tif_val = msg.get(Tag.TIME_IN_FORCE)

        # Validate required fields
        if not all([cl_ord_id, symbol, side_val, qty_val, ord_type_val]):
            return self._reject(msg, "Missing required fields")

        side = FIX_SIDE_MAP.get(side_val)
        order_type = FIX_ORD_TYPE_MAP.get(ord_type_val)
        tif = FIX_TIF_MAP.get(tif_val, TimeInForce.DAY)

        if not side or not order_type:
            return self._reject(msg, f"Invalid side={side_val} or ordType={ord_type_val}")

        try:
            payload = OrderCreate(
                account_id="fix-client",  # Default account for FIX
                symbol=symbol,
                side=side,
                order_type=order_type,
                quantity=qty_val,
                price=price_val,
                time_in_force=tif,
                cl_ord_id=cl_ord_id,
            )

            with self._db_session_factory() as db:
                order, executions = self._trading_service.submit_order(db, payload)

                # Build ExecutionReport response
                exec_report = FIXMessage({
                    Tag.MSG_TYPE: MsgType.EXECUTION_REPORT,
                    Tag.ORDER_ID: order.order_id,
                    Tag.CL_ORD_ID: cl_ord_id,
                    Tag.EXEC_ID: str(uuid.uuid4())[:8],
                    Tag.SYMBOL: symbol,
                    Tag.SIDE: side_val,
                    Tag.ORDER_QTY: str(qty_val),
                    Tag.ORD_TYPE: ord_type_val,
                    Tag.TIME_IN_FORCE: tif_val or "0",
                    Tag.PRICE: str(price_val) if price_val else "",
                    Tag.ORD_STATUS: self._map_order_status(order.status),
                    Tag.EXEC_TYPE: self._map_exec_type(order.status),
                    Tag.LEAVES_QTY: str(order.quantity - order.filled_quantity),
                    Tag.CUM_QTY: str(order.filled_quantity),
                    Tag.AVG_PX: str(order.filled_quantity and (executions[0].price if executions else 0)),
                })

                if executions:
                    ex = executions[0]
                    exec_report.set(Tag.LAST_QTY, str(ex.quantity))
                    exec_report.set(Tag.LAST_PX, str(ex.price))

                logger.info(
                    "fix_new_order",
                    cl_ord_id=cl_ord_id,
                    order_id=order.order_id,
                    status=order.status,
                    fills=len(executions),
                )
                return exec_report

        except Exception as e:
            logger.error("fix_new_order_error", error=str(e))
            return self._reject(msg, str(e))

    def _handle_cancel_request(self, msg: FIXMessage) -> FIXMessage:
        """Handle OrderCancelRequest (MsgType=F)."""
        cl_ord_id = msg.get(Tag.CL_ORD_ID)
        orig_cl_ord_id = msg.get(Tag.ORIG_CL_ORD_ID)
        symbol = msg.get(Tag.SYMBOL)
        side_val = msg.get(Tag.SIDE)

        if not orig_cl_ord_id:
            return self._reject(msg, "Missing OrigClOrdID")

        try:
            with self._db_session_factory() as db:
                # Find original order by cl_ord_id
                from minibroker.database import crud
                account = crud.get_account_by_code(db, "fix-client")
                if not account:
                    return self._reject(msg, "Account not found")

                orig_order = crud.get_order_by_cl_ord_id(db, account.id, orig_cl_ord_id)
                if not orig_order:
                    return self._reject(msg, f"Original order not found: {orig_cl_ord_id}")

                order = self._trading_service.cancel_order(db, orig_order.order_id)

                # Build ExecutionReport for cancellation
                exec_report = FIXMessage({
                    Tag.MSG_TYPE: MsgType.EXECUTION_REPORT,
                    Tag.ORDER_ID: order.order_id,
                    Tag.CL_ORD_ID: cl_ord_id or orig_cl_ord_id,
                    Tag.ORIG_CL_ORD_ID: orig_cl_ord_id,
                    Tag.EXEC_ID: str(uuid.uuid4())[:8],
                    Tag.SYMBOL: symbol or order.symbol,
                    Tag.SIDE: side_val or ("1" if order.side == "buy" else "2"),
                    Tag.ORDER_QTY: str(order.quantity),
                    Tag.ORD_STATUS: "4",  # Cancelled
                    Tag.EXEC_TYPE: "4",   # Cancelled
                    Tag.LEAVES_QTY: "0",
                    Tag.CUM_QTY: str(order.filled_quantity),
                    Tag.AVG_PX: "0",
                })

                logger.info("fix_cancel_order", order_id=order.order_id, status=order.status)
                return exec_report

        except Exception as e:
            logger.error("fix_cancel_error", error=str(e))
            return self._reject(msg, str(e))

    def _reject(self, msg: FIXMessage, reason: str) -> FIXMessage:
        """Build a reject response."""
        return FIXMessage({
            Tag.MSG_TYPE: MsgType.ORDER_CANCEL_REJECT if msg.msg_type == MsgType.ORDER_CANCEL_REQUEST else MsgType.REJECT,
            Tag.CL_ORD_ID: msg.get(Tag.CL_ORD_ID) or "",
            Tag.TEXT: reason,
            Tag.ORD_STATUS: "8",  # Rejected
        })

    @staticmethod
    def _map_order_status(status: str) -> str:
        """Map internal status to FIX OrdStatus."""
        mapping = {
            "pending": "0",           # New
            "partially_filled": "1",  # Partially filled
            "filled": "2",            # Filled
            "cancelled": "4",         # Cancelled
        }
        return mapping.get(status, "8")  # 8 = Rejected

    @staticmethod
    def _map_exec_type(status: str) -> str:
        """Map internal status to FIX ExecType."""
        mapping = {
            "pending": "0",           # New
            "partially_filled": "1",  # Partial fill
            "filled": "2",            # Fill
            "cancelled": "4",         # Cancelled
        }
        return mapping.get(status, "0")
