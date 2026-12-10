"""Persist canonical working memory and provider usage."""

from alembic import op
import sqlalchemy as sa

revision = "60fc228b6409"
down_revision = "10b3c567b421"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "story_bibles",
        sa.Column("novel_id", sa.String(), sa.ForeignKey("novels.id"), primary_key=True),
        sa.Column("data", sa.JSON(), nullable=False),
    )
    op.create_table(
        "model_requests",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("job_id", sa.String(), sa.ForeignKey("generation_jobs.id"), nullable=False),
        sa.Column("agent", sa.String(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("reserved_tokens", sa.Integer(), nullable=False),
        sa.Column("estimated_cost", sa.Float(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False),
    )
    op.create_index("ix_model_requests_job_id", "model_requests", ["job_id"])


def downgrade():
    op.drop_table("model_requests")
    op.drop_table("story_bibles")
