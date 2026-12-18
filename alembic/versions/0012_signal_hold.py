import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """담당자가 기사를 보류한 기록 표와 보류 사유 값 추가"""
    op.execute("ALTER TYPE lowered_reason ADD VALUE IF NOT EXISTS 'held'")
    op.create_table(
        "signal_holds",
        sa.Column("signal_id", sa.Uuid(), sa.ForeignKey("signals.id"), primary_key=True),
        sa.Column("held_by_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    return None


def downgrade() -> None:
    """보류 기록 표 삭제, 사유 값은 남긴다"""
    op.drop_table("signal_holds")
    return None
