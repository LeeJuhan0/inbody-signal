import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """평가 데이터에 매체와 본문 칸 추가"""
    op.add_column("signal_evals", sa.Column("publisher", sa.String(length=100), nullable=True))
    op.add_column("signal_evals", sa.Column("body", sa.Text(), nullable=True))
    return None


def downgrade() -> None:
    """평가 데이터에 매체와 본문 칸 추가 되돌리기"""
    op.drop_column("signal_evals", "body")
    op.drop_column("signal_evals", "publisher")
    return None
