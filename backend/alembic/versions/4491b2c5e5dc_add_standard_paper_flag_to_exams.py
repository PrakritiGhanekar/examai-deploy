"""add standard_paper flag to exams

Revision ID: 4491b2c5e5dc
Revises: f275843821f9
Create Date: 2026-09-02 08:43:22.352692

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4491b2c5e5dc'
down_revision: Union[str, Sequence[str], None] = 'f275843821f9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # server_default is required, not optional: exams is already populated and
    # the column is NOT NULL, so existing rows need a value. It must be the SQL
    # literal `false` — sa.text('0') is rejected by PostgreSQL for a boolean.
    # Existing exams therefore default to the unconstrained shape, which is
    # what keeps every already-built exam publishable.
    op.add_column('exams', sa.Column('standard_paper', sa.Boolean(), server_default=sa.text('false'), nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('exams', 'standard_paper')
