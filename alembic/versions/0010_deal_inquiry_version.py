import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """영업 건과 문의에 낙관 락 버전 칸 추가"""
    op.add_column("deals", sa.Column("version", sa.Integer(), server_default="1", nullable=False))
    op.add_column("inquiries", sa.Column("version", sa.Integer(), server_default="1", nullable=False))
    return None


def downgrade() -> None:
    """영업 건과 문의의 낙관 락 버전 칸 추가 되돌리기"""
    op.drop_column("inquiries", "version")
    op.drop_column("deals", "version")
    return None
