"""add candidate review flags to answers

Revision ID: 4c39bb832c0a
Revises: d91a82f64b10
Create Date: 2026-09-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4c39bb832c0a"
down_revision: Union[str, Sequence[str], None] = "d91a82f64b10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "answers",
        sa.Column("is_flagged", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("answers", "is_flagged")
