"""add fee columns to executions

Revision ID: 0002
Revises: 0001
Create Date: 2026-05-26
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("executions") as batch_op:
        batch_op.add_column(sa.Column("commission", sa.Numeric(20, 4), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("stamp_tax", sa.Numeric(20, 4), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("transfer_fee", sa.Numeric(20, 4), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("net_amount", sa.Numeric(20, 4), nullable=False, server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("executions") as batch_op:
        batch_op.drop_column("net_amount")
        batch_op.drop_column("transfer_fee")
        batch_op.drop_column("stamp_tax")
        batch_op.drop_column("commission")
