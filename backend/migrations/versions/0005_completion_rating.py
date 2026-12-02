"""Store organizer ratings alongside completion rewards."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("application_events") as batch:
        batch.add_column(sa.Column("rating", sa.Integer(), nullable=True))
        batch.create_check_constraint(
            "ck_application_events_rating", "rating IS NULL OR rating BETWEEN 1 AND 10"
        )


def downgrade():
    with op.batch_alter_table("application_events") as batch:
        batch.drop_constraint("ck_application_events_rating", type_="check")
        batch.drop_column("rating")
