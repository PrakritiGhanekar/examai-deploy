"""add grading, OCR and proctoring fields

Milestone 2: the marking pipeline (objective auto-scoring, LLM suggestions,
OCR for handwritten answers), server-side auto-submission, and the proctoring
telemetry the suspicion score is built from.

Revision ID: a1c7e94f2d30
Revises: 4491b2c5e5dc
Create Date: 2026-09-12 10:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1c7e94f2d30'
down_revision: Union[str, Sequence[str], None] = '4491b2c5e5dc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Declared once and reused by both add_column and the PostgreSQL type
# management below, so the member lists cannot drift apart.
grading_status = sa.Enum(
    'pending', 'auto_scored', 'ai_suggested', 'human_reviewed', 'skipped',
    name='gradingstatus',
)
review_reason = sa.Enum(
    'subjective', 'handwritten', 'low_confidence', 'ocr_failed', 'flagged_session',
    name='reviewreason',
)
multi_select_scoring = sa.Enum(
    'all_or_nothing', 'partial_credit',
    name='multiselectscoring',
)

NEW_ENUMS = (grading_status, review_reason, multi_select_scoring)


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()

    # On PostgreSQL a named type has to exist before a column can reference it.
    # batch_alter_table on SQLite rebuilds the table and needs no such step, and
    # create(checkfirst=True) is a no-op there.
    if bind.dialect.name == "postgresql":
        for enum_type in NEW_ENUMS:
            enum_type.create(bind, checkfirst=True)

    # --- question_bank: limits and the concept list the grader marks against ---
    with op.batch_alter_table('question_bank', schema=None) as batch_op:
        batch_op.add_column(sa.Column('word_limit', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('key_concepts', sa.JSON(), nullable=True))

    # --- exams: scoring configuration ---
    with op.batch_alter_table('exams', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                'multi_select_scoring',
                multi_select_scoring,
                nullable=False,
                server_default='all_or_nothing',
            )
        )
        batch_op.add_column(
            sa.Column(
                'review_suspicion_threshold',
                sa.Integer(),
                nullable=False,
                server_default='40',
            )
        )

    # --- exam_sessions: auto-submit, liveness, single-active-session, consent ---
    with op.batch_alter_table('exam_sessions', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('auto_submitted', sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(sa.Column('last_heartbeat_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('active_connection_id', sa.String(), nullable=True))
        batch_op.add_column(sa.Column('proctoring_consent_at', sa.DateTime(), nullable=True))

    # --- answers: the marking pipeline ---
    with op.batch_alter_table('answers', schema=None) as batch_op:
        batch_op.add_column(sa.Column('image_thumbnail_url', sa.String(), nullable=True))
        batch_op.add_column(sa.Column('word_count', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('ocr_text', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('ocr_confidence', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('ocr_engine', sa.String(), nullable=True))
        batch_op.add_column(
            sa.Column('grading_status', grading_status, nullable=False, server_default='pending')
        )
        batch_op.add_column(sa.Column('ai_confidence', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('ai_model', sa.String(), nullable=True))
        batch_op.add_column(sa.Column('ai_graded_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('ai_concept_breakdown', sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column('review_reason', review_reason, nullable=True))
        batch_op.add_column(sa.Column('examiner_comment', sa.Text(), nullable=True))
        # The review queue filters on both of these on every page load.
        batch_op.create_index(batch_op.f('ix_answers_grading_status'), ['grading_status'])
        batch_op.create_index(batch_op.f('ix_answers_review_reason'), ['review_reason'])

    # --- results: how the total was arrived at ---
    with op.batch_alter_table('results', schema=None) as batch_op:
        batch_op.add_column(sa.Column('objective_score', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('subjective_score', sa.Float(), nullable=True))
        batch_op.add_column(
            sa.Column('negative_marks_deducted', sa.Float(), nullable=False, server_default='0')
        )
        batch_op.add_column(
            sa.Column('pending_review_count', sa.Integer(), nullable=False, server_default='0')
        )
        batch_op.add_column(sa.Column('auto_scored_at', sa.DateTime(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('results', schema=None) as batch_op:
        batch_op.drop_column('auto_scored_at')
        batch_op.drop_column('pending_review_count')
        batch_op.drop_column('negative_marks_deducted')
        batch_op.drop_column('subjective_score')
        batch_op.drop_column('objective_score')

    with op.batch_alter_table('answers', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_answers_review_reason'))
        batch_op.drop_index(batch_op.f('ix_answers_grading_status'))
        batch_op.drop_column('examiner_comment')
        batch_op.drop_column('review_reason')
        batch_op.drop_column('ai_concept_breakdown')
        batch_op.drop_column('ai_graded_at')
        batch_op.drop_column('ai_model')
        batch_op.drop_column('ai_confidence')
        batch_op.drop_column('grading_status')
        batch_op.drop_column('ocr_engine')
        batch_op.drop_column('ocr_confidence')
        batch_op.drop_column('ocr_text')
        batch_op.drop_column('word_count')
        batch_op.drop_column('image_thumbnail_url')

    with op.batch_alter_table('exam_sessions', schema=None) as batch_op:
        batch_op.drop_column('proctoring_consent_at')
        batch_op.drop_column('active_connection_id')
        batch_op.drop_column('last_heartbeat_at')
        batch_op.drop_column('auto_submitted')

    with op.batch_alter_table('exams', schema=None) as batch_op:
        batch_op.drop_column('review_suspicion_threshold')
        batch_op.drop_column('multi_select_scoring')

    with op.batch_alter_table('question_bank', schema=None) as batch_op:
        batch_op.drop_column('key_concepts')
        batch_op.drop_column('word_limit')

    # Same reasoning as the initial migration: dropping a column that used a
    # named PostgreSQL type leaves the type behind, and the next upgrade then
    # fails with 'type "gradingstatus" already exists'.
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for enum_type in NEW_ENUMS:
            enum_type.drop(bind, checkfirst=True)
