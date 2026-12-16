import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """분석 값 이력 테이블 추가"""
    op.create_table("signal_analysis_histories",
    sa.Column("id", sa.Uuid(), nullable=False),
    sa.Column("signal_id", sa.Uuid(), nullable=False),
    sa.Column("org_name", sa.String(length=100), nullable=True),
    sa.Column("organization_id", sa.Uuid(), nullable=True),
    sa.Column("facility_type", sa.String(length=30), nullable=True),
    sa.Column("topic_type", postgresql.ENUM("planning", "opening", "operating", "other", name="topic_type", create_type=False), nullable=True),
    sa.Column("evidence_sentence", sa.Text(), nullable=True),
    sa.Column("keywords", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column("expected_open_text", sa.String(length=100), nullable=True),
    sa.Column("expected_open_date", sa.Date(), nullable=True),
    sa.Column("budget_stage", sa.Integer(), nullable=True),
    sa.Column("budget_amount_krw", sa.BigInteger(), nullable=True),
    sa.Column("dept_name", sa.String(length=100), nullable=True),
    sa.Column("dept_evidence", sa.Text(), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ),
    sa.ForeignKeyConstraint(["signal_id"], ["signals.id"], ),
    sa.PrimaryKeyConstraint("id")
    )
    op.create_index("ix_signal_analysis_histories_signal_id_created_at", "signal_analysis_histories", ["signal_id", "created_at"], unique=False)
    return None


def downgrade() -> None:
    """분석 값 이력 테이블 추가 되돌리기"""
    op.drop_index("ix_signal_analysis_histories_signal_id_created_at", table_name="signal_analysis_histories")
    op.drop_table("signal_analysis_histories")
    return None
