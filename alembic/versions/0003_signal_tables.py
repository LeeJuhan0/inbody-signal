import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """기사와 조달 대조 테이블 추가"""
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table("sim_evals",
    sa.Column("id", sa.Uuid(), nullable=False),
    sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("embedding_model", sa.String(length=100), nullable=False),
    sa.Column("n_train", sa.Integer(), nullable=False),
    sa.Column("n_test", sa.Integer(), nullable=False),
    sa.Column("accuracy", sa.Double(), nullable=True),
    sa.Column("positive_precision", sa.Double(), nullable=True),
    sa.Column("positive_recall", sa.Double(), nullable=True),
    sa.Column("irrelevant_recall", sa.Double(), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint("id")
    )
    op.create_table("signals",
    sa.Column("id", sa.Uuid(), nullable=False),
    sa.Column("article_url", sa.String(length=1000), nullable=False),
    sa.Column("title", sa.String(length=300), nullable=False),
    sa.Column("publisher", sa.String(length=100), nullable=True),
    sa.Column("published_at", sa.Date(), nullable=False),
    sa.Column("body", sa.Text(), nullable=True),
    sa.Column("submitted_by_id", sa.Uuid(), nullable=True),
    sa.Column("analysis_status", sa.Enum("analyzing", "done", "failed", name="analysis_status"), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["submitted_by_id"], ["users.id"], ),
    sa.PrimaryKeyConstraint("id"),
    sa.UniqueConstraint("article_url")
    )
    op.create_index(op.f("ix_signals_published_at"), "signals", ["published_at"], unique=False)
    op.create_table("bid_matches",
    sa.Column("signal_id", sa.Uuid(), nullable=False),
    sa.Column("bid_notice_no", sa.String(length=40), nullable=False),
    sa.Column("timing", sa.Enum("before_published", "after_published", name="bid_timing"), nullable=False),
    sa.Column("same_facility", sa.Boolean(), nullable=False),
    sa.Column("matched_on", sa.String(length=100), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["bid_notice_no"], ["bid_notices.bid_notice_no"], ),
    sa.ForeignKeyConstraint(["signal_id"], ["signals.id"], ),
    sa.PrimaryKeyConstraint("signal_id", "bid_notice_no")
    )
    op.create_table("comments",
    sa.Column("id", sa.Uuid(), nullable=False),
    sa.Column("signal_id", sa.Uuid(), nullable=False),
    sa.Column("author_id", sa.Uuid(), nullable=False),
    sa.Column("content", sa.String(length=1000), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["author_id"], ["users.id"], ),
    sa.ForeignKeyConstraint(["signal_id"], ["signals.id"], ),
    sa.PrimaryKeyConstraint("id")
    )
    op.create_index("ix_comments_signal_id_created_at", "comments", ["signal_id", "created_at"], unique=False)
    op.create_table("signal_analyses",
    sa.Column("signal_id", sa.Uuid(), nullable=False),
    sa.Column("org_name", sa.String(length=100), nullable=True),
    sa.Column("organization_id", sa.Uuid(), nullable=True),
    sa.Column("facility_type", sa.String(length=30), nullable=True),
    sa.Column("topic_type", sa.Enum("planning", "opening", "operating", "other", name="topic_type"), nullable=True),
    sa.Column("evidence_sentence", sa.Text(), nullable=True),
    sa.Column("keywords", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column("expected_open_text", sa.String(length=100), nullable=True),
    sa.Column("expected_open_date", sa.Date(), nullable=True),
    sa.Column("budget_stage", sa.Integer(), nullable=True),
    sa.Column("budget_amount_krw", sa.BigInteger(), nullable=True),
    sa.Column("dept_name", sa.String(length=100), nullable=True),
    sa.Column("dept_evidence", sa.Text(), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ),
    sa.ForeignKeyConstraint(["signal_id"], ["signals.id"], ),
    sa.PrimaryKeyConstraint("signal_id")
    )
    op.create_index(op.f("ix_signal_analyses_expected_open_date"), "signal_analyses", ["expected_open_date"], unique=False)
    op.create_index(op.f("ix_signal_analyses_organization_id"), "signal_analyses", ["organization_id"], unique=False)
    op.create_table("signal_evals",
    sa.Column("id", sa.Uuid(), nullable=False),
    sa.Column("signal_id", sa.Uuid(), nullable=True),
    sa.Column("article_url", sa.String(length=1000), nullable=False),
    sa.Column("article_title", sa.String(length=300), nullable=False),
    sa.Column("published_at", sa.Date(), nullable=False),
    sa.Column("org_name", sa.String(length=100), nullable=False),
    sa.Column("facility_type", sa.String(length=30), nullable=True),
    sa.Column("topic_type", sa.Enum("planning", "opening", "operating", "other", name="topic_type"), nullable=True),
    sa.Column("label", sa.Enum("positive", "negative", "irrelevant", name="eval_label"), nullable=False),
    sa.Column("neg_reason", sa.Enum("post_opening", "no_notice", "item_mismatch", name="neg_reason"), nullable=True),
    sa.Column("bid_notice_no", sa.String(length=40), nullable=True),
    sa.Column("notice_date", sa.Date(), nullable=True),
    sa.Column("win_result", sa.String(length=30), nullable=True),
    sa.Column("predicted_tier", sa.Enum("now", "watch", "lowered", name="tier"), nullable=True),
    sa.Column("predicted_lowered_reason", sa.Enum("irrelevant", "already_ordered", "post_opening", name="lowered_reason"), nullable=True),
    sa.Column("procurement_status", sa.Enum("already_ordered", "notice_posted", "other_notice_same_org", "not_found", name="procurement_status"), nullable=True),
    sa.Column("confirmed_at", sa.Date(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["signal_id"], ["signals.id"], ),
    sa.PrimaryKeyConstraint("id"),
    sa.UniqueConstraint("signal_id")
    )
    op.create_index(op.f("ix_signal_evals_confirmed_at"), "signal_evals", ["confirmed_at"], unique=False)
    op.create_index(op.f("ix_signal_evals_label"), "signal_evals", ["label"], unique=False)
    op.create_table("signal_marks",
    sa.Column("signal_id", sa.Uuid(), nullable=False),
    sa.Column("user_id", sa.Uuid(), nullable=False),
    sa.Column("liked", sa.Boolean(), nullable=False),
    sa.Column("saved", sa.Boolean(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["signal_id"], ["signals.id"], ),
    sa.ForeignKeyConstraint(["user_id"], ["users.id"], ),
    sa.PrimaryKeyConstraint("signal_id", "user_id")
    )
    op.create_table("signal_procurements",
    sa.Column("signal_id", sa.Uuid(), nullable=False),
    sa.Column("status", sa.Enum("already_ordered", "notice_posted", "other_notice_same_org", "not_found", name="procurement_status"), nullable=False),
    sa.Column("first_notice_date", sa.Date(), nullable=True),
    sa.Column("first_bid_notice_no", sa.String(length=40), nullable=True),
    sa.Column("org_notice_count", sa.Integer(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["first_bid_notice_no"], ["bid_notices.bid_notice_no"], ),
    sa.ForeignKeyConstraint(["signal_id"], ["signals.id"], ),
    sa.PrimaryKeyConstraint("signal_id")
    )
    op.create_table("signal_restores",
    sa.Column("signal_id", sa.Uuid(), nullable=False),
    sa.Column("restored_by_id", sa.Uuid(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["restored_by_id"], ["users.id"], ),
    sa.ForeignKeyConstraint(["signal_id"], ["signals.id"], ),
    sa.PrimaryKeyConstraint("signal_id")
    )
    op.create_table("signal_chunks",
    sa.Column("id", sa.Uuid(), nullable=False),
    sa.Column("signal_id", sa.Uuid(), nullable=True),
    sa.Column("signal_eval_id", sa.Uuid(), nullable=True),
    sa.Column("slot", sa.String(length=20), nullable=False),
    sa.Column("text", sa.Text(), nullable=False),
    sa.Column("embedding", Vector(1024), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["signal_eval_id"], ["signal_evals.id"], ),
    sa.ForeignKeyConstraint(["signal_id"], ["signals.id"], ),
    sa.PrimaryKeyConstraint("id")
    )
    op.create_index("ix_signal_chunks_signal_eval_id_slot", "signal_chunks", ["signal_eval_id", "slot"], unique=False)
    op.create_index("ix_signal_chunks_signal_id_slot", "signal_chunks", ["signal_id", "slot"], unique=False)
    op.create_table("signal_similar_cases",
    sa.Column("signal_id", sa.Uuid(), nullable=False),
    sa.Column("rank", sa.Integer(), nullable=False),
    sa.Column("signal_eval_id", sa.Uuid(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["signal_eval_id"], ["signal_evals.id"], ),
    sa.ForeignKeyConstraint(["signal_id"], ["signals.id"], ),
    sa.PrimaryKeyConstraint("signal_id", "rank")
    )
    return None


def downgrade() -> None:
    """기사와 조달 대조 테이블 추가 되돌리기"""
    op.drop_table("signal_similar_cases")
    op.drop_index("ix_signal_chunks_signal_id_slot", table_name="signal_chunks")
    op.drop_index("ix_signal_chunks_signal_eval_id_slot", table_name="signal_chunks")
    op.drop_table("signal_chunks")
    op.drop_table("signal_restores")
    op.drop_table("signal_procurements")
    op.drop_table("signal_marks")
    op.drop_index(op.f("ix_signal_evals_label"), table_name="signal_evals")
    op.drop_index(op.f("ix_signal_evals_confirmed_at"), table_name="signal_evals")
    op.drop_table("signal_evals")
    op.drop_index(op.f("ix_signal_analyses_organization_id"), table_name="signal_analyses")
    op.drop_index(op.f("ix_signal_analyses_expected_open_date"), table_name="signal_analyses")
    op.drop_table("signal_analyses")
    op.drop_index("ix_comments_signal_id_created_at", table_name="comments")
    op.drop_table("comments")
    op.drop_table("bid_matches")
    op.drop_index(op.f("ix_signals_published_at"), table_name="signals")
    op.drop_table("signals")
    op.drop_table("sim_evals")
    sa.Enum(name="procurement_status").drop(op.get_bind())
    sa.Enum(name="lowered_reason").drop(op.get_bind())
    sa.Enum(name="tier").drop(op.get_bind())
    sa.Enum(name="neg_reason").drop(op.get_bind())
    sa.Enum(name="eval_label").drop(op.get_bind())
    sa.Enum(name="topic_type").drop(op.get_bind())
    sa.Enum(name="bid_timing").drop(op.get_bind())
    sa.Enum(name="analysis_status").drop(op.get_bind())
    return None
