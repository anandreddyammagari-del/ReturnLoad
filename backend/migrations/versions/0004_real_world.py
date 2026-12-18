"""Add organizations, drivers, settlement invoices, stop service times, and document hashes."""

from alembic import op
import sqlalchemy as sa

revision = "0004_real_world"
down_revision = "0003_indexes"


def upgrade():
    conn = op.get_bind()
    insp = sa.inspect(conn)

    if not insp.has_table("organizations"):
        op.create_table(
            "organizations",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("name", sa.String(160), nullable=False),
            sa.Column("gstin", sa.String(30), nullable=True),
            sa.Column("org_type", sa.String(30), nullable=False, server_default="carrier"),
            sa.Column("created_at", sa.DateTime, nullable=False),
        )

    if not insp.has_table("drivers"):
        op.create_table(
            "drivers",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("owner_id", sa.String(36), nullable=False, index=True),
            sa.Column("organization_id", sa.String(36), nullable=True, index=True),
            sa.Column("name", sa.String(120), nullable=False),
            sa.Column("license_number", sa.String(60), nullable=False),
            sa.Column("phone", sa.String(40), nullable=True),
            sa.Column("max_shift_hours", sa.Float, nullable=False, server_default="11"),
            sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime, nullable=False),
        )

    if not insp.has_table("invoices"):
        op.create_table(
            "invoices",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("booking_id", sa.String(36), unique=True, nullable=False),
            sa.Column("trip_id", sa.String(36), nullable=False, index=True),
            sa.Column("shipper_id", sa.String(36), nullable=False, index=True),
            sa.Column("carrier_id", sa.String(36), nullable=False, index=True),
            sa.Column("organization_id", sa.String(36), nullable=True, index=True),
            sa.Column("invoice_number", sa.String(40), unique=True, nullable=False),
            sa.Column("base_freight_inr", sa.Float, nullable=False),
            sa.Column("tolls_inr", sa.Float, nullable=False, server_default="0"),
            sa.Column("detention_inr", sa.Float, nullable=False, server_default="0"),
            sa.Column("loading_inr", sa.Float, nullable=False, server_default="0"),
            sa.Column("gst_rate_pct", sa.Float, nullable=False, server_default="5"),
            sa.Column("gst_inr", sa.Float, nullable=False),
            sa.Column("platform_fee_inr", sa.Float, nullable=False, server_default="0"),
            sa.Column("tds_inr", sa.Float, nullable=False, server_default="0"),
            sa.Column("total_payable_inr", sa.Float, nullable=False),
            sa.Column("net_carrier_payout_inr", sa.Float, nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="issued"),
            sa.Column("issued_at", sa.DateTime, nullable=False),
            sa.Column("paid_at", sa.DateTime, nullable=True),
        )

    fields = {
        "users": [
            ("organization_id", sa.String(36), None),
            ("active", sa.Boolean, sa.true()),
            ("phone", sa.String(40), None),
        ],
        "vehicles": [
            ("gross_weight_limit_tonnes", sa.Float, None),
            ("axle_count", sa.Integer, None),
        ],
        "trips": [
            ("driver_id", sa.String(36), None),
        ],
        "shipments": [
            ("service_minutes", sa.Integer, "30"),
        ],
        "documents": [
            ("sha256", sa.String(64), None),
        ],
    }
    for table, specs in fields.items():
        existing = {c["name"] for c in insp.get_columns(table)}
        for name, kind, default in specs:
            if name not in existing:
                op.add_column(
                    table,
                    sa.Column(
                        name,
                        kind,
                        nullable=default is None,
                        server_default=default,
                    ),
                )

    op.create_index("ix_users_org", "users", ["organization_id"], if_not_exists=True)
    op.create_index("ix_invoices_status", "invoices", ["status", "issued_at"], if_not_exists=True)


def downgrade():
    raise RuntimeError("Downgrade unsupported to preserve real-world ledger and org history")
