import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

_LABEL_SOURCE = postgresql.ENUM("g2b_verified", "deal_result", name="label_source")
_PURCHASE_ROUTE = postgresql.ENUM(name="purchase_route", create_type=False)


def upgrade() -> None:
    """평가 데이터에 구매 경로와 라벨 출처 칸 추가"""
    _LABEL_SOURCE.create(op.get_bind())
    op.add_column("signal_evals", sa.Column("purchase_route", _PURCHASE_ROUTE, server_default="bid", nullable=False))
    op.add_column(
        "signal_evals",
        sa.Column(
            "label_source",
            postgresql.ENUM(name="label_source", create_type=False),
            server_default="g2b_verified",
            nullable=False,
        ),
    )
    return None


def downgrade() -> None:
    """평가 데이터에 구매 경로와 라벨 출처 칸 추가 되돌리기"""
    op.drop_column("signal_evals", "label_source")
    op.drop_column("signal_evals", "purchase_route")
    _LABEL_SOURCE.drop(op.get_bind())
    return None
