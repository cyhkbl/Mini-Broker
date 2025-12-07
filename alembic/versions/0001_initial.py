"""initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2025-12-05
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("available_balance", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("frozen_balance", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("total_equity", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_accounts_account_id"), "accounts", ["account_id"], unique=True)

    op.create_table(
        "risk_rules",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("rule_key", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("max_position_per_symbol", sa.Numeric(precision=20, scale=4), nullable=True),
        sa.Column("max_total_position", sa.Numeric(precision=20, scale=4), nullable=True),
        sa.Column("max_order_quantity", sa.Numeric(precision=20, scale=4), nullable=True),
        sa.Column("daily_loss_limit", sa.Numeric(precision=20, scale=4), nullable=True),
        sa.Column("daily_loss_limit_pct", sa.Numeric(precision=8, scale=4), nullable=True),
        sa.Column("daily_trade_count_limit", sa.Integer(), nullable=True),
        sa.Column("price_deviation_limit", sa.Numeric(precision=8, scale=4), nullable=True),
        sa.Column("trading_start_time", sa.Time(), nullable=True),
        sa.Column("trading_end_time", sa.Time(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("rule_key"),
    )

    op.create_table(
        "cash_flows",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("flow_type", sa.String(length=32), nullable=False),
        sa.Column("amount", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("balance_after", sa.Numeric(precision=20, scale=4), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_cash_flows_account_id"), "cash_flows", ["account_id"], unique=False)

    op.create_table(
        "positions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String(length=16), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("available_quantity", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("average_price", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("market_value", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account_id", "symbol", name="uq_positions_account_symbol"),
    )
    op.create_index(op.f("ix_positions_account_id"), "positions", ["account_id"], unique=False)
    op.create_index(op.f("ix_positions_symbol"), "positions", ["symbol"], unique=False)

    op.create_table(
        "reconciliation",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("cash_opening", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("cash_closing", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("net_deposit", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("net_trade_pnl", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("is_balanced", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_reconciliation_account_id"), "reconciliation", ["account_id"], unique=False)

    op.create_table(
        "orders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String(length=16), nullable=False),
        sa.Column("side", sa.String(length=4), nullable=False),
        sa.Column("order_type", sa.String(length=10), nullable=False),
        sa.Column("price", sa.Numeric(precision=20, scale=4), nullable=True),
        sa.Column("quantity", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("filled_quantity", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("time_in_force", sa.String(length=8), nullable=False),
        sa.Column("valid_until", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_id"),
        sa.CheckConstraint("quantity > 0", name="ck_orders_quantity_positive"),
        sa.CheckConstraint("filled_quantity >= 0", name="ck_orders_filled_nonnegative"),
        sa.CheckConstraint(
            "(order_type = 'market' and price IS NULL) or (order_type = 'limit' and price > 0)",
            name="ck_orders_price_valid",
        ),
    )
    op.create_index(op.f("ix_orders_account_id"), "orders", ["account_id"], unique=False)
    op.create_index(op.f("ix_orders_order_id"), "orders", ["order_id"], unique=True)
    op.create_index(op.f("ix_orders_symbol"), "orders", ["symbol"], unique=False)
    op.create_index("ix_orders_symbol_status", "orders", ["symbol", "status"], unique=False)

    op.create_table(
        "risk_limits",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("rule_key", sa.String(length=64), nullable=False),
        sa.Column("limit_value", sa.Numeric(precision=20, scale=4), nullable=True),
        sa.Column("used_value", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account_id", "rule_key", "as_of_date", name="uq_risk_limits_account_rule_date"),
    )
    op.create_index(op.f("ix_risk_limits_account_id"), "risk_limits", ["account_id"], unique=False)

    op.create_table(
        "executions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("execution_id", sa.String(length=36), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String(length=16), nullable=False),
        sa.Column("side", sa.String(length=4), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("price", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("executed_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"]),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("execution_id"),
        sa.CheckConstraint("quantity > 0", name="ck_executions_quantity_positive"),
        sa.CheckConstraint("price > 0", name="ck_executions_price_positive"),
    )
    op.create_index(op.f("ix_executions_account_id"), "executions", ["account_id"], unique=False)
    op.create_index(op.f("ix_executions_order_id"), "executions", ["order_id"], unique=False)
    op.create_index(op.f("ix_executions_symbol"), "executions", ["symbol"], unique=False)
    op.create_index("ix_executions_symbol_time", "executions", ["symbol", "executed_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_executions_symbol_time", table_name="executions")
    op.drop_index(op.f("ix_executions_symbol"), table_name="executions")
    op.drop_index(op.f("ix_executions_order_id"), table_name="executions")
    op.drop_index(op.f("ix_executions_account_id"), table_name="executions")
    op.drop_table("executions")
    op.drop_index(op.f("ix_risk_limits_account_id"), table_name="risk_limits")
    op.drop_table("risk_limits")
    op.drop_index("ix_orders_symbol_status", table_name="orders")
    op.drop_index(op.f("ix_orders_symbol"), table_name="orders")
    op.drop_index(op.f("ix_orders_order_id"), table_name="orders")
    op.drop_index(op.f("ix_orders_account_id"), table_name="orders")
    op.drop_table("orders")
    op.drop_index(op.f("ix_reconciliation_account_id"), table_name="reconciliation")
    op.drop_table("reconciliation")
    op.drop_index(op.f("ix_positions_symbol"), table_name="positions")
    op.drop_index(op.f("ix_positions_account_id"), table_name="positions")
    op.drop_table("positions")
    op.drop_index(op.f("ix_cash_flows_account_id"), table_name="cash_flows")
    op.drop_table("cash_flows")
    op.drop_table("risk_rules")
    op.drop_index(op.f("ix_accounts_account_id"), table_name="accounts")
    op.drop_table("accounts")
