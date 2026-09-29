"""add saved question translations and answer language

Revision ID: b61f5aebc209
Revises: a784e19f0c42
Create Date: 2026-09-28
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b61f5aebc209"
down_revision: Union[str, Sequence[str], None] = "a784e19f0c42"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("question_bank", sa.Column("translations", sa.JSON(), nullable=True))
    op.add_column("answers", sa.Column("answer_language", sa.String(length=8), nullable=True))


def downgrade() -> None:
    op.drop_column("answers", "answer_language")
    op.drop_column("question_bank", "translations")
