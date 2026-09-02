"""add registration codes

Revision ID: f275843821f9
Revises: fe7edbd263e8
Create Date: 2026-09-02 08:42:28.536397

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'f275843821f9'
down_revision: Union[str, Sequence[str], None] = 'fe7edbd263e8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def role_enum():
    """
    The `role` type is already owned by users.role, created in the initial
    migration. Autogenerate does not know that and emits a plain sa.Enum, which
    on PostgreSQL would try to CREATE TYPE role on upgrade — and, worse, DROP
    TYPE role when this table is dropped on downgrade, taking users.role with
    it. create_type=False tells SQLAlchemy the type is managed elsewhere.

    SQLite has no named enum types at all — sa.Enum becomes VARCHAR plus a
    CHECK constraint — so there is nothing to opt out of there.
    """
    if op.get_bind().dialect.name == "postgresql":
        return postgresql.ENUM("admin", "examiner", "student", name="role", create_type=False)
    return sa.Enum("admin", "examiner", "student", name="role")


def upgrade() -> None:
    """Upgrade schema."""
    # No server_default is needed on the NOT NULL columns: the table is new, so
    # there are no existing rows to backfill.
    op.create_table('registration_codes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(), nullable=False),
    sa.Column('role_granted', role_enum(), nullable=False),
    sa.Column('created_by', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=True),
    sa.Column('expires_at', sa.DateTime(), nullable=True),
    sa.Column('used_by', sa.Integer(), nullable=True),
    sa.Column('used_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
    sa.ForeignKeyConstraint(['used_by'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    # Unique on `code` is what stops two codes colliding; the redemption path
    # relies on looking a code up by exactly one row.
    op.create_index(op.f('ix_registration_codes_code'), 'registration_codes', ['code'], unique=True)
    op.create_index(op.f('ix_registration_codes_id'), 'registration_codes', ['id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_registration_codes_id'), table_name='registration_codes')
    op.drop_index(op.f('ix_registration_codes_code'), table_name='registration_codes')
    op.drop_table('registration_codes')
    # `role` is deliberately not dropped here — users.role still needs it.
