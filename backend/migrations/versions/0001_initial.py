"""Initial ReturnLoad schema.

The guarded table creation makes this migration safe for development databases
that were created by the original ``create_all`` bootstrap.
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def _missing(name: str) -> bool:
    return name not in sa.inspect(op.get_bind()).get_table_names()


def upgrade():
    if _missing("users"):
        op.create_table("users", sa.Column("id", sa.String(36), primary_key=True), sa.Column("name", sa.String(120), nullable=False), sa.Column("email", sa.String(200), nullable=False), sa.Column("password", sa.String(255), nullable=False), sa.Column("role", sa.String(30), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False))
        op.create_index("ix_users_email", "users", ["email"], unique=True)
    if _missing("vehicles"):
        op.create_table("vehicles", sa.Column("id", sa.String(36), primary_key=True), sa.Column("owner_id", sa.String(36), nullable=False), sa.Column("name", sa.String(120), nullable=False), sa.Column("vehicle_type", sa.String(50), nullable=False), sa.Column("capacity_tonnes", sa.Float(), nullable=False), sa.Column("capacity_m3", sa.Float(), nullable=False), sa.Column("mileage_kmpl", sa.Float(), nullable=False), sa.Column("active", sa.Boolean(), nullable=False))
        op.create_index("ix_vehicles_owner_id", "vehicles", ["owner_id"])
    if _missing("trips"):
        op.create_table("trips", sa.Column("id", sa.String(36), primary_key=True), sa.Column("owner_id", sa.String(36), nullable=False), sa.Column("vehicle_id", sa.String(36), nullable=False), sa.Column("origin", sa.String(120), nullable=False), sa.Column("destination", sa.String(120), nullable=False), sa.Column("origin_lat", sa.Float(), nullable=False), sa.Column("origin_lon", sa.Float(), nullable=False), sa.Column("destination_lat", sa.Float(), nullable=False), sa.Column("destination_lon", sa.Float(), nullable=False), sa.Column("departure_at", sa.DateTime(), nullable=False), sa.Column("max_detour_km", sa.Float(), nullable=False))
        op.create_index("ix_trips_owner_id", "trips", ["owner_id"])
    if _missing("shipments"):
        op.create_table("shipments", sa.Column("id", sa.String(36), primary_key=True), sa.Column("shipper_id", sa.String(36), nullable=False), sa.Column("title", sa.String(160), nullable=False), sa.Column("cargo_type", sa.String(60), nullable=False), sa.Column("weight_tonnes", sa.Float(), nullable=False), sa.Column("volume_m3", sa.Float(), nullable=False), sa.Column("pickup_city", sa.String(120), nullable=False), sa.Column("delivery_city", sa.String(120), nullable=False), sa.Column("pickup_lat", sa.Float(), nullable=False), sa.Column("pickup_lon", sa.Float(), nullable=False), sa.Column("delivery_lat", sa.Float(), nullable=False), sa.Column("delivery_lon", sa.Float(), nullable=False), sa.Column("pickup_by", sa.DateTime(), nullable=False), sa.Column("deliver_by", sa.DateTime(), nullable=False), sa.Column("price_inr", sa.Float(), nullable=False), sa.Column("status", sa.String(30), nullable=False))
        op.create_index("ix_shipments_shipper_id", "shipments", ["shipper_id"])
        op.create_index("ix_shipments_status", "shipments", ["status"])
    if _missing("bookings"):
        op.create_table("bookings", sa.Column("id", sa.String(36), primary_key=True), sa.Column("trip_id", sa.String(36), nullable=False), sa.Column("shipment_id", sa.String(36), nullable=False), sa.Column("status", sa.String(30), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False), sa.UniqueConstraint("trip_id", "shipment_id", name="uq_booking_trip_shipment"))
        op.create_index("ix_bookings_trip_id", "bookings", ["trip_id"])
        op.create_index("ix_bookings_shipment_id", "bookings", ["shipment_id"])
    if _missing("notifications"):
        op.create_table("notifications", sa.Column("id", sa.String(36), primary_key=True), sa.Column("user_id", sa.String(36), nullable=False), sa.Column("title", sa.String(160), nullable=False), sa.Column("message", sa.Text(), nullable=False), sa.Column("read", sa.Boolean(), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False))
        op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    if _missing("tracking_events"):
        op.create_table("tracking_events", sa.Column("id", sa.String(36), primary_key=True), sa.Column("trip_id", sa.String(36), nullable=False), sa.Column("user_id", sa.String(36), nullable=False), sa.Column("latitude", sa.Float(), nullable=False), sa.Column("longitude", sa.Float(), nullable=False), sa.Column("simulated", sa.Boolean(), nullable=False), sa.Column("recorded_at", sa.DateTime(), nullable=False))
        op.create_index("ix_tracking_events_trip_id", "tracking_events", ["trip_id"])
    if _missing("documents"):
        op.create_table("documents", sa.Column("id", sa.String(36), primary_key=True), sa.Column("owner_id", sa.String(36), nullable=False), sa.Column("filename", sa.String(255), nullable=False), sa.Column("content_type", sa.String(100), nullable=False), sa.Column("size_bytes", sa.Integer(), nullable=False), sa.Column("verification_status", sa.String(30), nullable=False), sa.Column("stored_path", sa.String(500), nullable=False))
        op.create_index("ix_documents_owner_id", "documents", ["owner_id"])
    if _missing("audit_logs"):
        op.create_table("audit_logs", sa.Column("id", sa.String(36), primary_key=True), sa.Column("user_id", sa.String(36), nullable=True), sa.Column("action", sa.String(120), nullable=False), sa.Column("resource", sa.String(120), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False))
    if _missing("refresh_sessions"):
        op.create_table("refresh_sessions", sa.Column("id", sa.String(36), primary_key=True), sa.Column("user_id", sa.String(36), nullable=False), sa.Column("token_hash", sa.String(64), nullable=False), sa.Column("expires_at", sa.DateTime(), nullable=False), sa.Column("revoked", sa.Boolean(), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False))
        op.create_index("ix_refresh_sessions_user_id", "refresh_sessions", ["user_id"])
        op.create_index("ix_refresh_sessions_token_hash", "refresh_sessions", ["token_hash"], unique=True)
    if _missing("idempotency_records"):
        op.create_table("idempotency_records", sa.Column("id", sa.String(36), primary_key=True), sa.Column("user_id", sa.String(36), nullable=False), sa.Column("request_key", sa.String(200), nullable=False), sa.Column("booking_id", sa.String(36), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False), sa.UniqueConstraint("user_id", "request_key", name="uq_idempotency_user_key"))
        op.create_index("ix_idempotency_records_user_id", "idempotency_records", ["user_id"])


def downgrade():
    for table in ["idempotency_records", "refresh_sessions", "audit_logs", "documents", "tracking_events", "notifications", "bookings", "shipments", "trips", "vehicles", "users"]:
        if not _missing(table):
            op.drop_table(table)
