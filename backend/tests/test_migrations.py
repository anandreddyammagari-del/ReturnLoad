"""Upgrade a disposable copy of the old schema with a retained booking."""

from pathlib import Path
import os
import sqlite3
import subprocess
import sys

import pytest


def test_migrate_existing_history(tmp_path):
    path = tmp_path / "old.db"
    env = {
        **os.environ,
        "DATABASE_URL": "sqlite:///" + str(path),
        "AUTO_CREATE_SCHEMA": "false",
    }

    def migrate(revision):
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", revision],
            check=True,
            env=env,
            cwd=Path(__file__).resolve().parents[1],
        )

    migrate("0001_initial")
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO bookings VALUES ('1','t','a','cancelled','2026-01-01')"
        )
    migrate("head")
    migrate("head")
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT count(*) FROM bookings").fetchone() == (1,)
        connection.execute(
            "INSERT INTO bookings (id,trip_id,shipment_id,status,created_at) VALUES ('2','t','a','requested','2026-01-02')"
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO bookings (id,trip_id,shipment_id,status,created_at) VALUES ('3','another','a','requested','2026-01-02')"
            )
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert "max_route_hours" in {
            r[1] for r in connection.execute("PRAGMA table_info(trips)")
        }
        booking_indexes = {
            r[1] for r in connection.execute("PRAGMA index_list(bookings)")
        }
        shipment_indexes = {
            r[1] for r in connection.execute("PRAGMA index_list(shipments)")
        }
        assert "ix_booking_trip_status" in booking_indexes
        assert "ix_shipment_status_city" in shipment_indexes
        tables = {
            r[0]
            for r in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert {"organizations", "drivers", "invoices"} <= tables
        assert "service_minutes" in {
            r[1] for r in connection.execute("PRAGMA table_info(shipments)")
        }
        assert "sha256" in {
            r[1] for r in connection.execute("PRAGMA table_info(documents)")
        }


@pytest.mark.parametrize(
    "demo,secret,expected",
    [
        ("false", "short", "private RETURNLOAD_SECRET"),
        ("true", "x" * 48, "Disable demo data"),
    ],
)
def test_production_refuses_unsafe_startup(tmp_path, demo, secret, expected):
    env = {
        **os.environ,
        "APP_ENV": "production",
        "DATABASE_URL": "sqlite:///" + str(tmp_path / "unused.db"),
        "RETURNLOAD_SECRET": secret,
        "ENABLE_DEMO_DATA": demo,
    }
    result = subprocess.run(
        [sys.executable, "-c", "import app.main"],
        env=env,
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
    )
    assert result.returncode and expected in result.stderr
