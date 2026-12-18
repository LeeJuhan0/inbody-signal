import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """기사를 묶고 뺀 기록 표 추가"""
    op.create_table(
        "signal_cluster_edits",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("signal_id", sa.Uuid(), sa.ForeignKey("signals.id"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("action", sa.Enum("auto", "merge", "split", name="cluster_action"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_signal_cluster_edits_created_at", "signal_cluster_edits", ["created_at"])
    return None


def downgrade() -> None:
    """기사를 묶고 뺀 기록 표 삭제"""
    op.drop_index("ix_signal_cluster_edits_created_at", table_name="signal_cluster_edits")
    op.drop_table("signal_cluster_edits")
    sa.Enum(name="cluster_action").drop(op.get_bind())
    return None
