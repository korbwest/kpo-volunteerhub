"""Keep organizer comments in application history."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "application_events", sa.Column("comment", sa.Text(), nullable=False, server_default="")
    )


def downgrade():
    op.drop_column("application_events", "comment")
