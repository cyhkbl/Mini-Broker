"""add cl_ord_id to orders

Revision ID: 0003
Revises: 0002
Create Date: 2026-05-26
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("orders") as batch_op:
        batch_op.add_column(sa.Column("cl_ord_id", sa.String(64), nullable=True))
        batch_op.create_unique_constraint("uq_orders_account_cl_ord_id", ["account_id", "cl_ord_id"])
        batch_op.create_index("ix_orders_cl_ord_id", ["cl_ord_id"])


def downgrade() -> None:
    with op.batch_alter_table("orders") as batch_op:
        batch_op.drop_index("ix_orders_cl_ord_id")
        batch_op.drop_constraint("uq_orders_account_cl_ord_id", type_="unique")
        batch_op.drop_column("cl_ord_id")
