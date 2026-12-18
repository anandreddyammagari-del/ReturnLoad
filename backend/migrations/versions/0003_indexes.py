"""Add composite query indexes for bookings and shipments."""

from alembic import op

revision = "0003_indexes"
down_revision = "0002_operations"


def upgrade():
    op.create_index(
        "ix_booking_trip_status",
        "bookings",
        ["trip_id", "status"],
        if_not_exists=True,
    )
    op.create_index(
        "ix_shipment_status_city",
        "shipments",
        ["status", "pickup_city"],
        if_not_exists=True,
    )


def downgrade():
    op.drop_index("ix_shipment_status_city", table_name="shipments", if_exists=True)
    op.drop_index("ix_booking_trip_status", table_name="bookings", if_exists=True)
