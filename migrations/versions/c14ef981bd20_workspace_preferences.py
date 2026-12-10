"""Persist owner-scoped workspace preferences."""

from alembic import op
import sqlalchemy as sa

revision = "c14ef981bd20"
down_revision = "60fc228b6409"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "workspace_preferences",
        sa.Column("owner", sa.String(), primary_key=True),
        sa.Column("values", sa.JSON(), nullable=False),
    )


def downgrade():
    op.drop_table("workspace_preferences")
