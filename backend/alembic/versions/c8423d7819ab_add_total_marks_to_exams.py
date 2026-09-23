"""add total marks to exams

Revision ID: c8423d7819ab
Revises: a1c7e94f2d30
Create Date: 2026-09-21
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c8423d7819ab"
down_revision: Union[str, Sequence[str], None] = "a1c7e94f2d30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Existing papers were generally built as 20-mark papers, so 20 is the
    # least surprising compatible value for rows created before this field.
    op.add_column(
        "exams",
        sa.Column("total_marks", sa.Integer(), server_default=sa.text("20"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("exams", "total_marks")
