import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """기사에 중복 묶음 칸 추가, 기존 기사는 혼자인 묶음"""
    op.add_column("signals", sa.Column("cluster_id", sa.Uuid(), nullable=True))
    op.execute("UPDATE signals SET cluster_id = id")
    op.alter_column("signals", "cluster_id", nullable=False)
    op.create_index("ix_signals_cluster_id", "signals", ["cluster_id"])
    return None


def downgrade() -> None:
    """기사의 중복 묶음 칸 추가 되돌리기"""
    op.drop_index("ix_signals_cluster_id", table_name="signals")
    op.drop_column("signals", "cluster_id")
    return None
