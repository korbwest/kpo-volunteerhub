"""Record application status changes and cancellation penalties."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    events = op.create_table(
        "application_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "application_id",
            sa.Integer(),
            sa.ForeignKey("applications.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("from_status", sa.String(16)),
        sa.Column("to_status", sa.String(16), nullable=False),
        sa.Column("points_delta", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "to_status IN ('PENDING', 'APPROVED', 'REJECTED', 'CANCELLED', 'COMPLETED')",
            name="ck_application_events_to_status",
        ),
        sa.CheckConstraint(
            "from_status IS NULL OR from_status IN "
            "('PENDING', 'APPROVED', 'REJECTED', 'CANCELLED', 'COMPLETED')",
            name="ck_application_events_from_status",
        ),
    )
    op.create_index(
        "ix_application_events_application_id", "application_events", ["application_id"]
    )
    applications = sa.table(
        "applications", sa.column("id"), sa.column("status"), sa.column("created_at")
    )
    op.execute(
        events.insert().from_select(
            ["application_id", "from_status", "to_status", "points_delta", "created_at"],
            sa.select(
                applications.c.id,
                sa.null(),
                applications.c.status,
                sa.literal(0),
                applications.c.created_at,
            ),
        )
    )


def downgrade():
    op.drop_table("application_events")
