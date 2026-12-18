import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """기사별 적재 시도 횟수와 마지막 결과 표 추가"""
    op.create_table(
        "signal_ingests",
        sa.Column("signal_id", sa.Uuid(), sa.ForeignKey("signals.id"), primary_key=True),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_reason", sa.String(length=200), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_signal_ingests_finished_at", "signal_ingests", ["finished_at"])
    return None


def downgrade() -> None:
    """기사별 적재 결과 표 삭제"""
    op.drop_index("ix_signal_ingests_finished_at", table_name="signal_ingests")
    op.drop_table("signal_ingests")
    return None
