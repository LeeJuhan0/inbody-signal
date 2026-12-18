import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """영업 건 문의 통계 테이블 추가"""
    op.create_table("daily_signal_stats",
    sa.Column("stat_date", sa.Date(), nullable=False),
    sa.Column("collected_count", sa.Integer(), nullable=False),
    sa.Column("now_count", sa.Integer(), nullable=False),
    sa.Column("watch_count", sa.Integer(), nullable=False),
    sa.Column("lowered_irrelevant_count", sa.Integer(), nullable=False),
    sa.Column("lowered_ordered_count", sa.Integer(), nullable=False),
    sa.Column("lowered_post_count", sa.Integer(), nullable=False),
    sa.Column("restored_count", sa.Integer(), nullable=False),
    sa.Column("inquiry_count", sa.Integer(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint("stat_date")
    )
    op.create_table("daily_user_stats",
    sa.Column("stat_date", sa.Date(), nullable=False),
    sa.Column("user_id", sa.Uuid(), nullable=False),
    sa.Column("claimed_count", sa.Integer(), nullable=False),
    sa.Column("stage_change_count", sa.Integer(), nullable=False),
    sa.Column("closed_count", sa.Integer(), nullable=False),
    sa.Column("won_count", sa.Integer(), nullable=False),
    sa.Column("contract_amount_krw", sa.BigInteger(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["user_id"], ["users.id"], ),
    sa.PrimaryKeyConstraint("stat_date", "user_id")
    )
    op.create_index(op.f("ix_daily_user_stats_user_id"), "daily_user_stats", ["user_id"], unique=False)
    op.create_table("inquiries",
    sa.Column("id", sa.Uuid(), nullable=False),
    sa.Column("author_id", sa.Uuid(), nullable=False),
    sa.Column("type", sa.Enum("bug", "suggestion", "other", name="inquiry_type"), nullable=False),
    sa.Column("title", sa.String(length=100), nullable=False),
    sa.Column("content", sa.String(length=2000), nullable=False),
    sa.Column("status", sa.Enum("open", "answered", name="inquiry_status"), nullable=False),
    sa.Column("admin_note", sa.String(length=1000), nullable=True),
    sa.Column("answered_by_id", sa.Uuid(), nullable=True),
    sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["answered_by_id"], ["users.id"], ),
    sa.ForeignKeyConstraint(["author_id"], ["users.id"], ),
    sa.PrimaryKeyConstraint("id")
    )
    op.create_index("ix_inquiries_status_created_at", "inquiries", ["status", "created_at"], unique=False)
    op.create_table("deals",
    sa.Column("id", sa.Uuid(), nullable=False),
    sa.Column("signal_id", sa.Uuid(), nullable=False),
    sa.Column("owner_id", sa.Uuid(), nullable=False),
    sa.Column("stage", sa.Enum("assigned", "contacted", "meeting", "quoted", "awaiting_order", "closed", name="deal_stage"), nullable=False),
    sa.Column("stage_changed_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("target_product", sa.String(length=100), nullable=True),
    sa.Column("meeting_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("contact_name", sa.String(length=50), nullable=True),
    sa.Column("contact_email", sa.String(length=255), nullable=True),
    sa.Column("contact_phone", sa.String(length=30), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ),
    sa.ForeignKeyConstraint(["signal_id"], ["signals.id"], ),
    sa.PrimaryKeyConstraint("id"),
    sa.UniqueConstraint("signal_id")
    )
    op.create_index(op.f("ix_deals_owner_id"), "deals", ["owner_id"], unique=False)
    op.create_index(op.f("ix_deals_stage"), "deals", ["stage"], unique=False)
    op.create_table("deal_results",
    sa.Column("deal_id", sa.Uuid(), nullable=False),
    sa.Column("inbody_won", sa.Boolean(), nullable=False),
    sa.Column("org_purchased", sa.Enum("yes", "no", "unknown", name="org_purchased"), nullable=False),
    sa.Column("purchase_route", sa.Enum("bid", "private_contract", "mall", "none", "unknown", name="purchase_route"), nullable=False),
    sa.Column("bid_notice_no", sa.String(length=40), nullable=True),
    sa.Column("contract_amount_krw", sa.BigInteger(), nullable=True),
    sa.Column("note", sa.String(length=1000), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["deal_id"], ["deals.id"], ),
    sa.PrimaryKeyConstraint("deal_id")
    )
    op.create_table("deal_stage_histories",
    sa.Column("id", sa.Uuid(), nullable=False),
    sa.Column("deal_id", sa.Uuid(), nullable=False),
    sa.Column("stage", sa.Enum("assigned", "contacted", "meeting", "quoted", "awaiting_order", "closed", name="deal_stage"), nullable=False),
    sa.Column("entered_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("changed_by_id", sa.Uuid(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["changed_by_id"], ["users.id"], ),
    sa.ForeignKeyConstraint(["deal_id"], ["deals.id"], ),
    sa.PrimaryKeyConstraint("id")
    )
    op.create_index("ix_deal_stage_histories_deal_id_entered_at", "deal_stage_histories", ["deal_id", "entered_at"], unique=False)
    return None


def downgrade() -> None:
    """영업 건 문의 통계 테이블 추가 되돌리기"""
    op.drop_index("ix_deal_stage_histories_deal_id_entered_at", table_name="deal_stage_histories")
    op.drop_table("deal_stage_histories")
    op.drop_table("deal_results")
    op.drop_index(op.f("ix_deals_stage"), table_name="deals")
    op.drop_index(op.f("ix_deals_owner_id"), table_name="deals")
    op.drop_table("deals")
    op.drop_index("ix_inquiries_status_created_at", table_name="inquiries")
    op.drop_table("inquiries")
    op.drop_index(op.f("ix_daily_user_stats_user_id"), table_name="daily_user_stats")
    op.drop_table("daily_user_stats")
    op.drop_table("daily_signal_stats")
    sa.Enum(name="deal_stage").drop(op.get_bind())
    sa.Enum(name="inquiry_status").drop(op.get_bind())
    sa.Enum(name="inquiry_type").drop(op.get_bind())
    sa.Enum(name="org_purchased").drop(op.get_bind())
    sa.Enum(name="purchase_route").drop(op.get_bind())
    return None
