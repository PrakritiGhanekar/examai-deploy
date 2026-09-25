"""add image annotation notes

Revision ID: a784e19f0c42
Revises: 62d9a5b73e11
Create Date: 2026-09-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a784e19f0c42"
down_revision: Union[str, Sequence[str], None] = "62d9a5b73e11"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("answers", sa.Column("image_annotation_notes", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("answers", "image_annotation_notes")
