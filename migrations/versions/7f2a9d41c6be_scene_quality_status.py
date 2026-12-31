"""Record whether each scene met its quality bar."""

from alembic import op
import sqlalchemy as sa

revision = "7f2a9d41c6be"
down_revision = "c14ef981bd20"
branch_labels = None
depends_on = None


def upgrade():
    # Existing scenes keep an empty status because their original findings were not recorded.
    op.add_column("scenes", sa.Column("quality_status", sa.String(), nullable=False, server_default=""))


def downgrade():
    op.drop_column("scenes", "quality_status")
