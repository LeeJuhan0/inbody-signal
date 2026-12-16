import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """기관과 입찰공고 테이블 추가"""
    op.create_table("organizations",
    sa.Column("id", sa.Uuid(), nullable=False),
    sa.Column("name", sa.String(length=100), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint("id"),
    sa.UniqueConstraint("name")
    )
    op.create_table("bid_notices",
    sa.Column("bid_notice_no", sa.String(length=40), nullable=False),
    sa.Column("notice_date", sa.Date(), nullable=False),
    sa.Column("title", sa.String(length=300), nullable=False),
    sa.Column("notice_org", sa.String(length=100), nullable=True),
    sa.Column("demand_org", sa.String(length=100), nullable=True),
    sa.Column("demand_organization_id", sa.Uuid(), nullable=True),
    sa.Column("product_name", sa.String(length=100), nullable=True),
    sa.Column("budget_krw", sa.BigInteger(), nullable=True),
    sa.Column("kind", sa.String(length=30), nullable=True),
    sa.Column("official_name", sa.String(length=50), nullable=True),
    sa.Column("official_phone", sa.String(length=30), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["demand_organization_id"], ["organizations.id"], ),
    sa.PrimaryKeyConstraint("bid_notice_no")
    )
    op.create_index(op.f("ix_bid_notices_demand_organization_id"), "bid_notices", ["demand_organization_id"], unique=False)
    op.create_index(op.f("ix_bid_notices_notice_date"), "bid_notices", ["notice_date"], unique=False)
    op.create_table("organization_aliases",
    sa.Column("alias", sa.String(length=100), nullable=False),
    sa.Column("organization_id", sa.Uuid(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ),
    sa.PrimaryKeyConstraint("alias")
    )
    op.create_index(op.f("ix_organization_aliases_organization_id"), "organization_aliases", ["organization_id"], unique=False)
    op.create_table("organization_departments",
    sa.Column("id", sa.Uuid(), nullable=False),
    sa.Column("organization_id", sa.Uuid(), nullable=False),
    sa.Column("facility_type", sa.String(length=30), nullable=False),
    sa.Column("source", sa.Enum("past_notice", "user_input", name="department_source"), nullable=False),
    sa.Column("dept_name", sa.String(length=100), nullable=False),
    sa.Column("dept_phone", sa.String(length=30), nullable=True),
    sa.Column("source_bid_notice_no", sa.String(length=40), nullable=True),
    sa.Column("updated_by_id", sa.Uuid(), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ),
    sa.ForeignKeyConstraint(["source_bid_notice_no"], ["bid_notices.bid_notice_no"], ),
    sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ),
    sa.PrimaryKeyConstraint("id"),
    sa.UniqueConstraint("organization_id", "facility_type", "source")
    )
    return None


def downgrade() -> None:
    """기관과 입찰공고 테이블 추가 되돌리기"""
    op.drop_table("organization_departments")
    op.drop_index(op.f("ix_organization_aliases_organization_id"), table_name="organization_aliases")
    op.drop_table("organization_aliases")
    op.drop_index(op.f("ix_bid_notices_notice_date"), table_name="bid_notices")
    op.drop_index(op.f("ix_bid_notices_demand_organization_id"), table_name="bid_notices")
    op.drop_table("bid_notices")
    op.drop_table("organizations")
    sa.Enum(name="department_source").drop(op.get_bind())
    return None
