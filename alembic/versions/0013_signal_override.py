import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """보류 기록 표를 담당자가 정한 단계 표로 넓힘"""
    op.rename_table("signal_holds", "signal_overrides")
    op.alter_column("signal_overrides", "held_by_id", new_column_name="set_by_id")
    op.add_column(
        "signal_overrides",
        sa.Column("tier", postgresql.ENUM(name="tier", create_type=False), server_default="lowered", nullable=False),
    )
    op.alter_column("signal_overrides", "tier", server_default=None)
    return None


def downgrade() -> None:
    """담당자가 정한 단계 표를 보류 기록 표로 되돌림"""
    op.execute("DELETE FROM signal_overrides WHERE tier <> 'lowered'")
    op.drop_column("signal_overrides", "tier")
    op.alter_column("signal_overrides", "set_by_id", new_column_name="held_by_id")
    op.rename_table("signal_overrides", "signal_holds")
    return None
