"""FIX session management."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional

from .message import FIXMessage, MsgType, Tag, now_fix_format

logger = logging.getLogger(__name__)


@dataclass
class SessionConfig:
    """FIX session configuration."""
    sender_comp_id: str = "BROKER"
    target_comp_id: str = "CLIENT"
    heart_bt_int: int = 30


class FIXSession:
    """FIX session handler with sequence number management."""

    def __init__(
        self,
        config: SessionConfig,
        message_handler: Callable[[FIXMessage], Optional[FIXMessage]],
    ) -> None:
        self.config = config
        self._handler = message_handler
        self._out_seq_num = 1
        self._in_seq_num = 1

    def handle_message(self, raw: str) -> Optional[str]:
        """Process incoming FIX message, return response (if any)."""
        # Validate checksum
        if not FIXMessage.validate_checksum(raw):
            logger.warning("invalid_checksum")
            return self._reject("Invalid checksum")

        msg = FIXMessage.parse(raw)

        # Validate sequence number
        seq_num = msg.get_int(Tag.MSG_SEQ_NUM)
        if seq_num is not None and seq_num < self._in_seq_num:
            logger.warning("sequence_too_low", expected=self._in_seq_num, received=seq_num)
            return self._reject(f"Sequence number too low: expected {self._in_seq_num}")
        self._in_seq_num = (seq_num or self._in_seq_num) + 1

        # Handle based on message type
        msg_type = msg.msg_type
        if msg_type == MsgType.LOGON:
            return self._handle_logon(msg)
        elif msg_type == MsgType.HEARTBEAT:
            return None
        elif msg_type == MsgType.TEST_REQUEST:
            return self._handle_test_request(msg)
        elif msg_type == MsgType.LOGOUT:
            return self._handle_logout(msg)
        else:
            # Delegate to business handler
            response = self._handler(msg)
            if response:
                return self._send(response)
            return None

    def _handle_logon(self, msg: FIXMessage) -> str:
        """Handle Logon message."""
        logger.info("fix_logon", sender=msg.get(Tag.SENDER_COMP_ID))

        # Create logon response
        response = FIXMessage({
            Tag.MSG_TYPE: MsgType.LOGON,
            Tag.SENDER_COMP_ID: self.config.sender_comp_id,
            Tag.TARGET_COMP_ID: self.config.target_comp_id,
            Tag.MSG_SEQ_NUM: str(self._out_seq_num),
            Tag.SENDING_TIME: now_fix_format(),
            Tag.TEXT: "Logon accepted",
        })
        self._out_seq_num += 1
        return response.encode()

    def _handle_test_request(self, msg: FIXMessage) -> str:
        """Respond to TestRequest with Heartbeat."""
        response = FIXMessage({
            Tag.MSG_TYPE: MsgType.HEARTBEAT,
            Tag.SENDER_COMP_ID: self.config.sender_comp_id,
            Tag.TARGET_COMP_ID: self.config.target_comp_id,
            Tag.MSG_SEQ_NUM: str(self._out_seq_num),
            Tag.SENDING_TIME: now_fix_format(),
        })
        self._out_seq_num += 1
        return response.encode()

    def _handle_logout(self, msg: FIXMessage) -> str:
        """Handle Logout message."""
        logger.info("fix_logout")
        response = FIXMessage({
            Tag.MSG_TYPE: MsgType.LOGOUT,
            Tag.SENDER_COMP_ID: self.config.sender_comp_id,
            Tag.TARGET_COMP_ID: self.config.target_comp_id,
            Tag.MSG_SEQ_NUM: str(self._out_seq_num),
            Tag.SENDING_TIME: now_fix_format(),
        })
        self._out_seq_num += 1
        return response.encode()

    def _send(self, msg: FIXMessage) -> str:
        """Set headers and encode outgoing message."""
        msg.set(Tag.SENDER_COMP_ID, self.config.sender_comp_id)
        msg.set(Tag.TARGET_COMP_ID, self.config.target_comp_id)
        msg.set(Tag.MSG_SEQ_NUM, str(self._out_seq_num))
        msg.set(Tag.SENDING_TIME, now_fix_format())
        self._out_seq_num += 1
        return msg.encode()

    def _reject(self, reason: str) -> str:
        """Send a Reject message."""
        response = FIXMessage({
            Tag.MSG_TYPE: MsgType.REJECT,
            Tag.SENDER_COMP_ID: self.config.sender_comp_id,
            Tag.TARGET_COMP_ID: self.config.target_comp_id,
            Tag.MSG_SEQ_NUM: str(self._out_seq_num),
            Tag.SENDING_TIME: now_fix_format(),
            Tag.TEXT: reason,
        })
        self._out_seq_num += 1
        return response.encode()
