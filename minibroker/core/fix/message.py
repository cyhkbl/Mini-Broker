"""FIX 4.4 message parsing and construction."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Dict, Optional


class MsgType(str, Enum):
    """FIX 4.4 message types."""
    HEARTBEAT = "0"
    TEST_REQUEST = "1"
    RESEND_REQUEST = "2"
    REJECT = "3"
    SEQUENCE_RESET = "4"
    LOGOUT = "5"
    LOGON = "A"
    NEW_ORDER_SINGLE = "D"
    EXECUTION_REPORT = "8"
    ORDER_CANCEL_REQUEST = "F"
    ORDER_CANCEL_REJECT = "9"

# FIX 4.4 standard tags
class Tag:
    BEGIN_STRING = 8
    BODY_LENGTH = 9
    MSG_SEQ_NUM = 34
    MSG_TYPE = 35
    SENDER_COMP_ID = 49
    TARGET_COMP_ID = 56
    SENDING_TIME = 52
    CHECKSUM = 10
    TEXT = 58

    # Order tags
    CL_ORD_ID = 11
    SYMBOL = 55
    SIDE = 54
    ORDER_QTY = 38
    PRICE = 44
    ORD_TYPE = 40
    TIME_IN_FORCE = 59
    TRANSACT_TIME = 60

    # Execution report tags
    ORDER_ID = 37
    EXEC_ID = 17
    EXEC_TYPE = 150
    ORD_STATUS = 39
    LEAVES_QTY = 151
    CUM_QTY = 14
    AVG_PX = 6
    LAST_QTY = 32
    LAST_PX = 31

    # Cancel tags
    ORIG_CL_ORD_ID = 41
    CXL_REJ_RESPONSE_TO = 434


SOH = "\x01"


class FIXMessage:
    """A parsed FIX message."""

    def __init__(self, fields: Dict[int, str]) -> None:
        # Convert enum values to their underlying string value
        self.fields = {}
        for k, v in fields.items():
            self.fields[k] = v.value if isinstance(v, Enum) else v

    def get(self, tag: int) -> Optional[str]:
        return self.fields.get(tag)

    def get_int(self, tag: int) -> Optional[int]:
        v = self.fields.get(tag)
        return int(v) if v is not None else None

    def get_decimal(self, tag: int) -> Optional[Decimal]:
        v = self.fields.get(tag)
        return Decimal(v) if v is not None else None

    def set(self, tag: int, value) -> None:
        # Store enum values as their underlying value
        self.fields[tag] = value.value if isinstance(value, Enum) else value

    @property
    def msg_type(self) -> Optional[MsgType]:
        raw = self.get(Tag.MSG_TYPE)
        if raw is None:
            return None
        try:
            return MsgType(raw)
        except ValueError:
            return raw

    @classmethod
    def parse(cls, raw: str) -> FIXMessage:
        """Parse a raw FIX message string."""
        fields: Dict[int, str] = {}
        for part in raw.split(SOH):
            if "=" not in part:
                continue
            tag_str, value = part.split("=", 1)
            fields[int(tag_str)] = value
        return cls(fields)

    def encode(self) -> str:
        """Encode to FIX wire format with correct body length and checksum."""
        # Build body (tags 35 onwards, excluding 8, 9, 10)
        body_parts = []
        for tag in sorted(self.fields.keys()):
            if tag in (Tag.BEGIN_STRING, Tag.BODY_LENGTH, Tag.CHECKSUM):
                continue
            body_parts.append(f"{tag}={self.fields[tag]}")
        body = SOH.join(body_parts) + SOH

        # Set header
        self.fields[Tag.BEGIN_STRING] = "FIX.4.4"
        self.fields[Tag.BODY_LENGTH] = str(len(body.encode("ascii")))

        # Build full message without checksum
        header = f"{Tag.BEGIN_STRING}=FIX.4.4{SOH}{Tag.BODY_LENGTH}={self.fields[Tag.BODY_LENGTH]}{SOH}"
        msg_no_checksum = header + body

        # Calculate checksum
        checksum = sum(ord(c) for c in msg_no_checksum) % 256
        self.fields[Tag.CHECKSUM] = f"{checksum:03d}"

        return msg_no_checksum + f"{Tag.CHECKSUM}={self.fields[Tag.CHECKSUM]}{SOH}"

    @staticmethod
    def validate_checksum(raw: str) -> bool:
        """Validate FIX message checksum."""
        # Find the checksum field
        checksum_pos = raw.rfind(f"{Tag.CHECKSUM}=")
        if checksum_pos < 0:
            return False
        msg_without_checksum = raw[:checksum_pos]
        expected_checksum = int(raw[checksum_pos + len(f"{Tag.CHECKSUM}="):].split(SOH)[0])
        actual_checksum = sum(ord(c) for c in msg_without_checksum) % 256
        return actual_checksum == expected_checksum

    def __repr__(self) -> str:
        return f"FIXMessage({self.fields})"


def now_fix_format() -> str:
    """Return current UTC time in FIX format: YYYYMMDD-HH:MM:SS.sss"""
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H:%M:%S.") + f"{datetime.now(timezone.utc).microsecond // 1000:03d}"
