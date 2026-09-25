"""add image answer annotations

Revision ID: 62d9a5b73e11
Revises: 4c39bb832c0a
Create Date: 2026-09-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "62d9a5b73e11"
down_revision: Union[str, Sequence[str], None] = "4c39bb832c0a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("answers", sa.Column("image_annotations", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("answers", "image_annotations")
