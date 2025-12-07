"""Reconciliation and account portfolio services."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from minibroker.core.exceptions import BrokerError
from minibroker.core.models.account import (
    AccountBalance,
    AccountPortfolio,
    AccountStatement,
    CashFlowEntry,
    PositionSnapshot,
)
from minibroker.database import crud, models


class ReconciliationService:
    """Account views and day-end reconciliation helpers."""

    def get_portfolio(self, db: Session, *, account_id: str) -> AccountPortfolio:
        """Return current balances and positions."""

        account = crud.get_account_by_code(db, account_id)
        if not account:
            raise BrokerError(f"account {account_id} not found", status_code=404)

        balances = AccountBalance.model_validate(account, from_attributes=True)
        positions = [PositionSnapshot.model_validate(p, from_attributes=True) for p in account.positions]
        return AccountPortfolio(account_id=account_id, balances=balances, positions=positions)

    def get_statement(self, db: Session, *, account_id: str, as_of: Optional[date] = None) -> AccountStatement:
        """Return a simple statement with balances, positions, and cash flows."""

        account = crud.get_account_by_code(db, account_id)
        if not account:
            raise BrokerError(f"account {account_id} not found", status_code=404)

        statement_date = as_of or date.today()
        balances = AccountBalance.model_validate(account, from_attributes=True)
        positions = [PositionSnapshot.model_validate(p, from_attributes=True) for p in account.positions]
        cash_flows = [
            CashFlowEntry.model_validate(cf, from_attributes=True)
            for cf in account.cash_flows
            if cf.created_at.date() == statement_date
        ]
        return AccountStatement(
            account_id=account_id,
            as_of_date=statement_date,
            balances=balances,
            positions=positions,
            cash_flows=cash_flows,
        )

    def reconcile(
        self,
        db: Session,
        *,
        account_id: str,
        as_of: Optional[date] = None,
    ) -> models.ReconciliationRecord:
        """Create a reconciliation record with basic consistency checks."""

        account = crud.get_account_by_code(db, account_id)
        if not account:
            raise BrokerError(f"account {account_id} not found", status_code=404)

        as_of_date = as_of or date.today()

        cash_opening = Decimal("0")
        cash_closing = account.available_balance + account.frozen_balance
        net_deposit = sum(cf.amount for cf in account.cash_flows if cf.created_at.date() == as_of_date)
        executions = self._executions_for_date(db, account, as_of_date)
        realized_pnl = self._realized_pnl(executions, account)
        net_trade_pnl = realized_pnl
        is_balanced = cash_closing == cash_opening + net_deposit + net_trade_pnl

        existing_stmt = select(models.ReconciliationRecord).where(
            models.ReconciliationRecord.account_id == account.id,
            models.ReconciliationRecord.as_of_date == as_of_date,
        )
        existing = db.scalar(existing_stmt)
        if existing:
            db.delete(existing)
            db.commit()

        record = models.ReconciliationRecord(
            account_id=account.id,
            as_of_date=as_of_date,
            cash_opening=cash_opening,
            cash_closing=cash_closing,
            net_deposit=net_deposit,
            net_trade_pnl=net_trade_pnl,
            is_balanced=is_balanced,
            notes="auto-generated",
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record

    def _executions_for_date(self, db: Session, account: models.Account, as_of_date: date) -> List[models.Execution]:
        """Return executions for an account on a given date."""

        start = datetime.combine(as_of_date, datetime.min.time())
        end = start + timedelta(days=1)
        stmt = select(models.Execution).where(
            models.Execution.account_id == account.id,
            models.Execution.executed_at >= start,
            models.Execution.executed_at < end,
        )
        return list(db.scalars(stmt).all())

    def _realized_pnl(self, executions: List[models.Execution], account: models.Account) -> Decimal:
        """Compute simple realized PnL from executions using current average prices."""

        avg_price_map = {p.symbol: Decimal(p.average_price) for p in account.positions}
        pnl = Decimal("0")
        for exe in executions:
            avg_price = avg_price_map.get(exe.symbol, Decimal("0"))
            qty = Decimal(exe.quantity)
            price = Decimal(exe.price)
            if exe.side.lower() == "sell":
                pnl += (price - avg_price) * qty
        return pnl
