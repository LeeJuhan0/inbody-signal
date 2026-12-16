import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """입찰공고에 상세 주소 칸 추가"""
    op.add_column("bid_notices", sa.Column("notice_url", sa.String(length=500), nullable=True))
    return None


def downgrade() -> None:
    """입찰공고에 상세 주소 칸 추가 되돌리기"""
    op.drop_column("bid_notices", "notice_url")
    return None
