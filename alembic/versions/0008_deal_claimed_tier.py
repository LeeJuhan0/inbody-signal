import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """영업 건에 담당 지정 시점 판정 칸 추가"""
    op.add_column("deals", sa.Column("claimed_tier", postgresql.ENUM(name="tier", create_type=False), nullable=True))
    op.add_column(
        "deals",
        sa.Column("claimed_lowered_reason", postgresql.ENUM(name="lowered_reason", create_type=False), nullable=True),
    )
    return None


def downgrade() -> None:
    """영업 건에 담당 지정 시점 판정 칸 추가 되돌리기"""
    op.drop_column("deals", "claimed_lowered_reason")
    op.drop_column("deals", "claimed_tier")
    return None
