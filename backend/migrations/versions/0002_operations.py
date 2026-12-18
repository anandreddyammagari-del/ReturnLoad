"""Add scheduling, reservation and tracking data without resetting old demos."""

from alembic import op
import sqlalchemy as sa

revision = "0002_operations"
down_revision = "0001_initial"


def upgrade():
    conn = op.get_bind()
    fields = {
        "vehicles": [
            ("operating_cost_per_km", sa.Float, "2.2"),
            ("driver_available_until", sa.DateTime, None),
            ("length_m", sa.Float, None),
            ("width_m", sa.Float, None),
            ("height_m", sa.Float, None),
        ],
        "trips": [("max_route_hours", sa.Float, "24")],
        "shipments": [
            ("compatible_vehicle_types", sa.String(255), None),
            ("cargo_dimensions_json", sa.Text, None),
            ("pickup_from", sa.DateTime, None),
            ("delivery_from", sa.DateTime, None),
        ],
        "bookings": [("reservation_expires_at", sa.DateTime, None)],
    }
    for table, specs in fields.items():
        existing = {c["name"] for c in sa.inspect(conn).get_columns(table)}
        for name, kind, default in specs:
            if name not in existing:
                op.add_column(
                    table,
                    sa.Column(
                        name, kind, nullable=default is None, server_default=default
                    ),
                )
    if not sa.inspect(conn).has_table("tracking_consents"):
        op.create_table(
            "tracking_consents",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("trip_id", sa.String(36), unique=True, nullable=False),
            sa.Column("driver_id", sa.String(36), nullable=False, index=True),
            sa.Column("granted_by", sa.String(36), nullable=False),
            sa.Column("active", sa.Boolean, nullable=False),
            sa.Column("retention_days", sa.Integer, nullable=False),
            sa.Column("granted_at", sa.DateTime, nullable=False),
            sa.Column("revoked_at", sa.DateTime),
        )
    if any(
        c["name"] == "uq_booking_trip_shipment"
        for c in sa.inspect(conn).get_unique_constraints("bookings")
    ):
        with op.batch_alter_table("bookings") as batch:
            batch.drop_constraint("uq_booking_trip_shipment", type_="unique")
    active = sa.text("status NOT IN ('cancelled','expired')")
    op.create_index(
        "uq_active_load",
        "bookings",
        ["shipment_id"],
        unique=True,
        sqlite_where=active,
        postgresql_where=active,
        if_not_exists=True,
    )
    op.create_index(
        "ix_tracking_time",
        "tracking_events",
        ["trip_id", "recorded_at"],
        if_not_exists=True,
    )
    op.create_index(
        "ix_trip_vehicle", "trips", ["vehicle_id", "departure_at"], if_not_exists=True
    )
    op.execute(
        "UPDATE bookings SET reservation_expires_at=created_at WHERE status='requested' AND reservation_expires_at IS NULL"
    )


def downgrade():
    raise RuntimeError("Restore the pre-upgrade backup to preserve reservation history")
