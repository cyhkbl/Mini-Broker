"""T+1 settlement service for A-share markets.

In A-share markets, shares bought today cannot be sold until the next
trading day (T+1 rule). This service:
- Tracks which shares are available (settled) vs frozen (unsettled)
- Provides end-of-day settlement to make T-1 shares available
- Enforces available_quantity checks on sell orders
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

import structlog
from sqlalchemy.orm import Session

from minibroker.database import crud, models

logger = structlog.get_logger(__name__)


class SettlementService:
    """Handles T+1 position settlement."""

    def apply_buy_fill(
        self,
        db: Session,
        position: models.Position,
        quantity: Decimal,
    ) -> None:
        """After a buy fill, increase total quantity but NOT available quantity.

        The bought shares will become available after settlement (end of day).
        """
        new_qty = position.quantity + quantity
        # available_quantity stays unchanged — shares are unsettled
        crud.update_position(
            db,
            position=position,
            quantity=new_qty,
            # available_quantity NOT updated — stays at previous value
        )
        logger.info(
            "t1_buy_settled",
            symbol=position.symbol,
            bought=str(quantity),
            total=str(new_qty),
            available=str(position.available_quantity),
        )

    def apply_sell_fill(
        self,
        db: Session,
        position: models.Position,
        quantity: Decimal,
    ) -> None:
        """After a sell fill, decrease both total and available quantity."""
        new_qty = position.quantity - quantity
        new_available = position.available_quantity - quantity
        crud.update_position(
            db,
            position=position,
            quantity=new_qty,
            available_quantity=max(new_available, Decimal("0")),
        )

    def check_sell_available(
        self,
        db: Session,
        account: models.Account,
        symbol: str,
        quantity: Decimal,
    ) -> None:
        """Verify that available_quantity is sufficient for a sell order.

        Raises BrokerError if insufficient available shares.
        """
        from minibroker.core.exceptions import BrokerError

        position = crud.get_position(db, account=account, symbol=symbol)
        if not position:
            raise BrokerError(f"No position in {symbol}", status_code=400)

        available = Decimal(position.available_quantity)
        if available < quantity:
            raise BrokerError(
                f"Insufficient available shares for {symbol}: "
                f"need {quantity}, available {available} "
                f"(total={position.quantity}, T+1 frozen={Decimal(position.quantity) - available})",
                status_code=400,
            )

    def settle_all(self, db: Session, as_of_date: Optional[date] = None) -> int:
        """End-of-day settlement: make all unsettled shares available.

        This should be called once per trading day (e.g., at market open).
        Returns the number of positions settled.
        """
        as_of = as_of_date or date.today()
        positions = db.query(models.Position).filter(
            models.Position.quantity != models.Position.available_quantity
        ).all()

        settled = 0
        for pos in positions:
            old_available = Decimal(pos.available_quantity)
            total = Decimal(pos.quantity)
            if old_available < total:
                pos.available_quantity = total
                settled += 1
                logger.info(
                    "t1_position_settled",
                    symbol=pos.symbol,
                    available_before=str(old_available),
                    available_after=str(total),
                    as_of=str(as_of),
                )

        if settled > 0:
            db.flush()
            logger.info("t1_settlement_complete", count=settled, date=str(as_of))

        return settled
