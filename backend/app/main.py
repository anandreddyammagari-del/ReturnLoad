from datetime import datetime, timedelta, timezone
import os
import time
import csv
import io
import json
import logging
import re
from enum import Enum
from pathlib import Path
from typing import Optional
from uuid import uuid4

from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Query,
    UploadFile,
    File,
    WebSocket,
    WebSocketDisconnect,
    Header,
    Request,
)
from fastapi.responses import FileResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, ConfigDict, field_validator
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    select,
    func,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from app.security import (
    decode_token,
    hash_password,
    issue_token,
    verify_password,
    hash_token,
)
from app.analytics import CostInputs, costs, emissions
from app.notification_mail import deliver
from app.fleet_optimization import plan, best, utc, diagnose_compatibility
from app.routing import (
    Network,
    geometry,
    haversine,
    health_check as routing_health_check,
    within_corridor,
    TRUCK_LIMITATIONS_NOTE,
)
from contextlib import asynccontextmanager
from sqlalchemy import Index, text, delete
from fastapi.concurrency import run_in_threadpool
import asyncio
from types import SimpleNamespace

try:
    import redis as redis_lib
except ImportError:
    redis_lib = None

ROOT = Path(os.getenv("RETURNLOAD_ROOT", str(Path(__file__).resolve().parents[2])))
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///" + str(ROOT / "returnload.db"))
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
    if DATABASE_URL.startswith("sqlite")
    else {},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
ENABLE_DEMO_DATA = (
    os.getenv(
        "ENABLE_DEMO_DATA", "true" if DATABASE_URL.startswith("sqlite") else "false"
    ).lower()
    == "true"
)
TRACKING_RETENTION_DAYS = max(1, int(os.getenv("TRACKING_RETENTION_DAYS", "30")))
logger = logging.getLogger("returnload.api")

if os.getenv("APP_ENV", "development").lower() != "development" and ENABLE_DEMO_DATA:
    raise RuntimeError("Disable demo data outside development")


class Base(DeclarativeBase):
    pass


class Role(str, Enum):
    truck_owner = "truck_owner"
    shipper = "shipper"
    fleet_manager = "fleet_manager"
    admin = "admin"


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    name: Mapped[str] = mapped_column(String(160))
    gstin: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    org_type: Mapped[str] = mapped_column(String(30), default="carrier")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    organization_id: Mapped[Optional[str]] = mapped_column(
        String(36), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    password: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(30), default=Role.truck_owner.value)
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )


class Driver(Base):
    __tablename__ = "drivers"
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    owner_id: Mapped[str] = mapped_column(String(36), index=True)
    organization_id: Mapped[Optional[str]] = mapped_column(
        String(36), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    license_number: Mapped[str] = mapped_column(String(60))
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    max_shift_hours: Mapped[float] = mapped_column(Float, default=11.0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )


class Vehicle(Base):
    __tablename__ = "vehicles"
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    owner_id: Mapped[str] = mapped_column(String(36), index=True)
    name: Mapped[str] = mapped_column(String(120))
    vehicle_type: Mapped[str] = mapped_column(String(50), default="container_truck")
    capacity_tonnes: Mapped[float] = mapped_column(Float)
    capacity_m3: Mapped[float] = mapped_column(Float)
    mileage_kmpl: Mapped[float] = mapped_column(Float, default=4.0)
    operating_cost_per_km: Mapped[float] = mapped_column(Float, default=2.2)
    driver_available_until: Mapped[Optional[datetime]] = mapped_column(
        DateTime, nullable=True
    )
    length_m: Mapped[Optional[float]] = mapped_column(Float)
    width_m: Mapped[Optional[float]] = mapped_column(Float)
    height_m: Mapped[Optional[float]] = mapped_column(Float)
    gross_weight_limit_tonnes: Mapped[Optional[float]] = mapped_column(
        Float, nullable=True
    )
    axle_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Trip(Base):
    __tablename__ = "trips"
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    owner_id: Mapped[str] = mapped_column(String(36), index=True)
    vehicle_id: Mapped[str] = mapped_column(String(36))
    driver_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    origin: Mapped[str] = mapped_column(String(120))
    destination: Mapped[str] = mapped_column(String(120))
    origin_lat: Mapped[float] = mapped_column(Float)
    origin_lon: Mapped[float] = mapped_column(Float)
    destination_lat: Mapped[float] = mapped_column(Float)
    destination_lon: Mapped[float] = mapped_column(Float)
    departure_at: Mapped[datetime] = mapped_column(DateTime)
    max_detour_km: Mapped[float] = mapped_column(Float, default=80)
    max_route_hours: Mapped[float] = mapped_column(Float, default=24.0)


class Shipment(Base):
    __tablename__ = "shipments"
    __table_args__ = (
        Index("ix_shipment_status_city", "status", "pickup_city"),
    )
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    shipper_id: Mapped[str] = mapped_column(String(36), index=True)
    title: Mapped[str] = mapped_column(String(160))
    cargo_type: Mapped[str] = mapped_column(String(60), default="general")
    weight_tonnes: Mapped[float] = mapped_column(Float)
    volume_m3: Mapped[float] = mapped_column(Float)
    pickup_city: Mapped[str] = mapped_column(String(120))
    delivery_city: Mapped[str] = mapped_column(String(120))
    pickup_lat: Mapped[float] = mapped_column(Float)
    pickup_lon: Mapped[float] = mapped_column(Float)
    delivery_lat: Mapped[float] = mapped_column(Float)
    delivery_lon: Mapped[float] = mapped_column(Float)
    pickup_from: Mapped[Optional[datetime]] = mapped_column(DateTime)
    delivery_from: Mapped[Optional[datetime]] = mapped_column(DateTime)
    pickup_by: Mapped[datetime] = mapped_column(DateTime)
    deliver_by: Mapped[datetime] = mapped_column(DateTime)
    price_inr: Mapped[float] = mapped_column(Float)
    service_minutes: Mapped[int] = mapped_column(Integer, default=30)
    compatible_vehicle_types: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True
    )
    cargo_dimensions_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="available", index=True)


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        Index(
            "uq_active_load",
            "shipment_id",
            unique=True,
            postgresql_where=text("status NOT IN ('cancelled','expired')"),
            sqlite_where=text("status NOT IN ('cancelled','expired')"),
        ),
        Index("ix_booking_trip_status", "trip_id", "status"),
    )
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    trip_id: Mapped[str] = mapped_column(String(36), index=True)
    shipment_id: Mapped[str] = mapped_column(String(36), index=True)
    status: Mapped[str] = mapped_column(String(30), default="requested")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    reservation_expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime, nullable=True
    )


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    title: Mapped[str] = mapped_column(String(160))
    message: Mapped[str] = mapped_column(Text)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )


class TrackingEvent(Base):
    __tablename__ = "tracking_events"
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    trip_id: Mapped[str] = mapped_column(String(36), index=True)
    user_id: Mapped[str] = mapped_column(String(36))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )


class TrackingConsent(Base):
    __tablename__ = "tracking_consents"
    __table_args__ = (UniqueConstraint("trip_id", name="uq_tracking_consent_trip"),)
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    trip_id: Mapped[str] = mapped_column(String(36), index=True)
    driver_id: Mapped[str] = mapped_column(String(36), index=True)
    granted_by: Mapped[str] = mapped_column(String(36))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    retention_days: Mapped[int] = mapped_column(
        Integer, default=TRACKING_RETENTION_DAYS
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    owner_id: Mapped[str] = mapped_column(String(36), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="pending")
    stored_path: Mapped[str] = mapped_column(String(500))


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (Index("ix_invoices_status", "status", "issued_at"),)
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    booking_id: Mapped[str] = mapped_column(String(36), unique=True)
    trip_id: Mapped[str] = mapped_column(String(36), index=True)
    shipper_id: Mapped[str] = mapped_column(String(36), index=True)
    carrier_id: Mapped[str] = mapped_column(String(36), index=True)
    organization_id: Mapped[Optional[str]] = mapped_column(
        String(36), nullable=True, index=True
    )
    invoice_number: Mapped[str] = mapped_column(String(40), unique=True)
    base_freight_inr: Mapped[float] = mapped_column(Float)
    tolls_inr: Mapped[float] = mapped_column(Float, default=0.0)
    detention_inr: Mapped[float] = mapped_column(Float, default=0.0)
    loading_inr: Mapped[float] = mapped_column(Float, default=0.0)
    gst_rate_pct: Mapped[float] = mapped_column(Float, default=5.0)
    gst_inr: Mapped[float] = mapped_column(Float)
    platform_fee_inr: Mapped[float] = mapped_column(Float, default=0.0)
    tds_inr: Mapped[float] = mapped_column(Float, default=0.0)
    total_payable_inr: Mapped[float] = mapped_column(Float)
    net_carrier_payout_inr: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(30), default="issued")
    issued_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    user_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    action: Mapped[str] = mapped_column(String(120))
    resource: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )


class RefreshSession(Base):
    __tablename__ = "refresh_sessions"
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"
    __table_args__ = (
        UniqueConstraint("user_id", "request_key", name="uq_idempotency_user_key"),
    )
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    request_key: Mapped[str] = mapped_column(String(200))
    booking_id: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )


if (
    os.getenv(
        "AUTO_CREATE_SCHEMA", "true" if DATABASE_URL.startswith("sqlite") else "false"
    ).lower()
    == "true"
):
    Base.metadata.create_all(engine)


def db():
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


class Input(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, str_max_length=500)

    @field_validator("*", mode="after", check_fields=False)
    @classmethod
    def normalize(cls, v):
        if isinstance(v, datetime):
            return utc(v).replace(tzinfo=None)
        if isinstance(v, float) and abs(v) > 1e9:
            raise ValueError("Value exceeds supported range")
        return v


class RegisterIn(Input):
    name: str = Field(min_length=2)
    email: str
    password: str = Field(min_length=6)
    role: Role = Role.truck_owner
    organization_name: Optional[str] = Field(None, min_length=2, max_length=160)
    gstin: Optional[str] = Field(None, max_length=30)
    phone: Optional[str] = Field(None, max_length=40)


class ChangePasswordIn(Input):
    current_password: str
    new_password: str = Field(min_length=8)


class OrgUserIn(Input):
    name: str = Field(min_length=2, max_length=120)
    email: str
    password: str = Field(min_length=8)
    role: Role = Role.truck_owner
    phone: Optional[str] = Field(None, max_length=40)


class OrgUserPatchIn(Input):
    active: bool


class DriverIn(Input):
    name: str = Field(min_length=2, max_length=120)
    license_number: str = Field(min_length=4, max_length=60)
    phone: Optional[str] = Field(None, max_length=40)
    max_shift_hours: float = Field(default=11.0, gt=0, le=24)


class InvoiceIn(Input):
    booking_id: str
    tolls_inr: float = Field(default=0.0, ge=0)
    detention_inr: float = Field(default=0.0, ge=0)
    loading_inr: float = Field(default=0.0, ge=0)
    gst_rate_pct: float = Field(default=5.0, ge=0, le=28)
    platform_fee_inr: float = Field(default=0.0, ge=0)
    tds_rate_pct: float = Field(default=1.0, ge=0, le=10)


class InvoiceStatusIn(Input):
    status: str


class LoginIn(Input):
    email: str
    password: str


class RefreshIn(Input):
    refresh_token: str


class VehicleIn(Input):
    length_m: Optional[float] = Field(None, gt=0)
    width_m: Optional[float] = Field(None, gt=0)
    height_m: Optional[float] = Field(None, gt=0)
    gross_weight_limit_tonnes: Optional[float] = Field(None, gt=0)
    axle_count: Optional[int] = Field(None, ge=2, le=12)
    name: str = Field(min_length=2, max_length=120)
    vehicle_type: str = Field(default="container_truck", min_length=2, max_length=50)
    capacity_tonnes: float = Field(gt=0)
    capacity_m3: float = Field(gt=0)
    mileage_kmpl: float = Field(gt=0)
    operating_cost_per_km: float = Field(default=2.2, ge=0)
    driver_available_until: Optional[datetime] = None


class TripIn(Input):
    vehicle_id: str
    driver_id: Optional[str] = None
    origin: str = Field(min_length=1, max_length=120)
    destination: str = Field(min_length=1, max_length=120)
    origin_lat: float = Field(ge=-90, le=90)
    origin_lon: float = Field(ge=-180, le=180)
    destination_lat: float = Field(ge=-90, le=90)
    destination_lon: float = Field(ge=-180, le=180)
    departure_at: datetime
    max_detour_km: float = Field(default=80, gt=0)
    max_route_hours: float = Field(default=24, gt=0, le=168)


class ShipmentIn(Input):
    pickup_from: Optional[datetime] = None
    delivery_from: Optional[datetime] = None
    title: str = Field(min_length=2, max_length=160)
    cargo_type: str = Field(default="general", min_length=2, max_length=60)
    weight_tonnes: float = Field(gt=0)
    volume_m3: float = Field(gt=0)
    pickup_city: str = Field(min_length=1, max_length=120)
    delivery_city: str = Field(min_length=1, max_length=120)
    pickup_lat: float = Field(ge=-90, le=90)
    pickup_lon: float = Field(ge=-180, le=180)
    delivery_lat: float = Field(ge=-90, le=90)
    delivery_lon: float = Field(ge=-180, le=180)
    pickup_by: datetime
    deliver_by: datetime
    price_inr: float = Field(gt=0)
    service_minutes: int = Field(default=30, ge=0, le=480)
    compatible_vehicle_types: list[str] = Field(default_factory=list, max_length=10)
    cargo_dimensions: Optional[dict[str, float]] = None


class BookingIn(Input):
    trip_id: str
    shipment_id: str


class StatusIn(Input):
    status: str


class LocationIn(Input):
    trip_id: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    simulated: bool = True


class TrackingConsentIn(Input):
    active: bool = True
    retention_days: int = Field(default=TRACKING_RETENTION_DAYS, ge=1, le=365)


class WhatIfIn(Input):
    trip_ids: list[str] = Field(default_factory=list, max_length=30)
    fuel_price_inr: float = Field(default=95, gt=0)
    available_vehicle_ids: Optional[list[str]] = Field(None, max_length=30)
    demand_multiplier: float = Field(default=1, gt=0, le=5)
    max_detour_km: Optional[float] = Field(default=None, gt=0)
    capacity_multiplier: float = Field(default=1, gt=0, le=2)
    deadline_hours: Optional[float] = Field(default=None, gt=0, le=720)
    operating_multiplier: float = Field(1, gt=0, le=10)
    cancelled_shipment_ids: list[str] = Field(default_factory=list, max_length=200)
    delay_hours: float = Field(0, ge=0, le=168)
    seconds: float = Field(2, ge=0, le=10)


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class VehicleOut(ORM):
    id: str
    name: str
    vehicle_type: str
    capacity_tonnes: float
    capacity_m3: float
    mileage_kmpl: float
    operating_cost_per_km: float
    gross_weight_limit_tonnes: Optional[float] = None
    axle_count: Optional[int] = None
    active: bool


class ShipmentOut(ORM):
    id: str
    title: str
    cargo_type: str
    weight_tonnes: float
    volume_m3: float
    pickup_city: str
    delivery_city: str
    price_inr: float
    service_minutes: int = 30
    compatible_vehicle_types: list[str] = Field(default_factory=list)
    status: str

    @field_validator("compatible_vehicle_types", mode="before")
    @classmethod
    def split_vehicle_types(cls, value):
        if isinstance(value, str):
            return [x for x in value.split(",") if x]
        return value or []


CITY = {
    "Hyderabad": (17.385, 78.4867),
    "Vijayawada": (16.5062, 80.648),
    "Suryapet": (17.1405, 79.6236),
    "Nandigama": (16.7715, 80.285),
    "Chennai": (13.0827, 80.2707),
    "Warangal": (17.9689, 79.5941),
    "Bengaluru": (12.9716, 77.5946),
    "Visakhapatnam": (17.6868, 83.2185),
}


def same_org_owner_ids(s: Session, user: User) -> Optional[list[str]]:
    """Return user IDs in the caller's organization for fleet managers, or None for global staff."""
    if user.role == "admin" or (user.role == "fleet_manager" and not user.organization_id):
        return None
    if user.role == "fleet_manager" and user.organization_id:
        return list(
            s.scalars(select(User.id).where(User.organization_id == user.organization_id))
        )
    return [user.id]


def trip_accessible(trip: Trip, user: User, s: Optional[Session] = None) -> bool:
    if user.role == "admin" or trip.owner_id == user.id:
        return True
    if user.role == "fleet_manager":
        if not user.organization_id:
            return True
        if s is not None:
            owner = s.get(User, trip.owner_id)
            return bool(owner and owner.organization_id == user.organization_id)
    return False


def active_tracking_consent(s: Session, trip_id: str) -> TrackingConsent | None:
    return s.scalar(
        select(TrackingConsent).where(
            TrackingConsent.trip_id == trip_id, TrackingConsent.active.is_(True)
        )
    )


def tracking_authorized(s: Session, trip: Trip, user: User) -> bool:
    if not trip or not active_tracking_consent(s, trip.id):
        return False
    if user.role == "admin" or trip.owner_id == user.id:
        return True
    booking_exists = s.scalar(
        select(Booking.id)
        .join(Shipment, Shipment.id == Booking.shipment_id)
        .where(
            Booking.trip_id == trip.id,
            Shipment.shipper_id == user.id,
            Booking.status.in_(
                ("confirmed", "pickup_pending", "cargo_picked_up", "in_transit")
            ),
        )
    )
    return bool(booking_exists)


def purge_tracking_events(s: Session, trip_id: str) -> int:
    consent = s.scalar(
        select(TrackingConsent).where(TrackingConsent.trip_id == trip_id)
    )
    retention_days = consent.retention_days if consent else TRACKING_RETENTION_DAYS
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    return (
        s.query(TrackingEvent)
        .filter(
            TrackingEvent.trip_id == trip_id,
            TrackingEvent.recorded_at < cutoff.replace(tzinfo=None),
        )
        .delete(synchronize_session=False)
    )


def run_maintenance_cycle():
    with SessionLocal() as s:
        expire(s)
        purged = 0
        for key in s.scalars(select(TrackingEvent.trip_id).distinct()).all():
            purged += purge_tracking_events(s, key)
        if purged:
            s.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    seed()
    interval = max(0, int(os.getenv("MAINTENANCE_INTERVAL_SECONDS", "60")))
    stop = asyncio.Event()

    async def worker():
        while not stop.is_set():
            try:
                await asyncio.wait_for(stop.wait(), timeout=interval)
                break
            except asyncio.TimeoutError:
                try:
                    await run_in_threadpool(run_maintenance_cycle)
                except Exception:
                    logger.exception("maintenance_cycle_failed")

    task = asyncio.create_task(worker()) if interval > 0 else None
    try:
        yield
    finally:
        stop.set()
        if task:
            await task


app = FastAPI(
    title="ReturnLoad API",
    version="0.1.0",
    description="AI-assisted return-load optimization demo",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv(
        "WEB_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(","),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)
bearer = HTTPBearer(auto_error=False)


@app.middleware("http")
async def security_and_request_context(request: Request, call_next):
    request_id = str(uuid4())
    if (
        request.url.path.startswith(
            (
                "/api/v1/optimization",
                "/api/v1/forecast/predict",
                "/api/v1/auth/register",
            )
        )
        and request.method == "POST"
    ):
        try:
            enforce_login_rate_limit(
                "expensive:"
                + str(request.client.host if request.client else "local")
                + request.url.path
            )
        except HTTPException:
            return Response("Rate limit exceeded", status_code=429)
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "request_failed request_id=%s method=%s path=%s",
            request_id,
            request.method,
            request.url.path,
        )
        raise
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = (
        "no-store"
        if request.url.path.startswith("/api/")
        else response.headers.get("Cache-Control", "")
    )
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    logging.getLogger("uvicorn.error").info(
        json.dumps(
            dict(
                request_id=request_id,
                method=request.method,
                path=request.url.path,
                status=response.status_code,
                duration_ms=elapsed_ms,
            )
        )
    )
    return response


redis_client = None
if redis_lib and os.getenv("REDIS_URL"):
    try:
        redis_client = redis_lib.Redis.from_url(
            os.getenv("REDIS_URL"),
            decode_responses=True,
            socket_timeout=1,
            socket_connect_timeout=1,
        )
    except Exception:
        redis_client = None

_login_attempts: dict[str, list[float]] = {}
LOGIN_WINDOW_SECONDS = 60
LOGIN_MAX_ATTEMPTS = 10


def enforce_login_rate_limit(key: str):
    now = time.time()
    if redis_client:
        redis_key = "returnload:login-rate:" + re.sub(r"[^a-zA-Z0-9_.:@-]", "_", key)
        try:
            count = int(redis_client.incr(redis_key))
            if count == 1:
                redis_client.expire(redis_key, LOGIN_WINDOW_SECONDS)
            if count > LOGIN_MAX_ATTEMPTS:
                raise HTTPException(
                    429, "Too many login attempts; retry after one minute"
                )
            return
        except HTTPException:
            raise
        except Exception:
            # Redis is an optimization for distributed throttling, not an
            # authorization dependency. The local limiter remains active.
            pass
    attempts = [
        stamp
        for stamp in _login_attempts.get(key, [])
        if now - stamp < LOGIN_WINDOW_SECONDS
    ]
    if len(attempts) >= LOGIN_MAX_ATTEMPTS:
        raise HTTPException(429, "Too many login attempts; retry after one minute")
    attempts.append(now)
    _login_attempts[key] = attempts


def issue_session_tokens(user: User, s: Session):
    access = issue_token(user.id, user.role, ttl_seconds=3600, token_type="access")
    refresh = issue_token(
        user.id, user.role, ttl_seconds=7 * 24 * 3600, token_type="refresh"
    )
    s.add(
        RefreshSession(
            user_id=user.id,
            token_hash=hash_token(refresh),
            expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        )
    )
    s.commit()
    return access, refresh


def current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    s: Session = Depends(db),
):
    if not credentials:
        raise HTTPException(401, "Authentication required")
    try:
        payload = decode_token(credentials.credentials)
    except Exception:
        raise HTTPException(401, "Invalid or expired token")
    if payload.get("typ", "access") != "access":
        raise HTTPException(401, "Access token required")
    user = s.get(User, payload.get("sub"))
    if (
        not user
        or not user.active
        or (not ENABLE_DEMO_DATA and user.email.lower().endswith("@returnload.local"))
    ):
        raise HTTPException(401, "User not found or inactive")
    return user


def require_roles(*roles):
    def dependency(user=Depends(current_user)):
        if user.role not in roles:
            raise HTTPException(403, "Insufficient role permissions")
        return user

    return dependency


@app.get("/health")
def health():
    return {
        "status": "ok",
        "database": "postgresql"
        if DATABASE_URL.startswith("postgres")
        else "sqlite-development",
        "time": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/ready")
def ready(s: Session = Depends(db)):
    checks = {"database": "ok", "redis": "not_configured"}
    try:
        s.execute(select(1))
    except Exception:
        checks["database"] = "error"
    if redis_client:
        try:
            redis_client.ping()
            checks["redis"] = "ok"
        except Exception:
            checks["redis"] = "error"
    if "error" in checks.values():
        raise HTTPException(503, checks)
    return {"ready": True, **checks}


@app.post("/api/v1/auth/register")
def register(x: RegisterIn, s: Session = Depends(db)):
    if x.role not in (Role.shipper, Role.truck_owner):
        raise HTTPException(403, "Privileged roles require provisioning")
    if (
        not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", x.email)
        or len(x.email) > 200
        or len(x.name) > 120
        or x.email.lower().endswith("@returnload.local")
    ):
        raise HTTPException(422, "Invalid or reserved email or name")
    if s.scalar(select(User).where(func.lower(User.email) == x.email.lower())):
        raise HTTPException(409, "Email already registered")
    org_id = None
    if x.organization_name:
        org = Organization(
            name=x.organization_name.strip(),
            gstin=x.gstin.strip() if x.gstin else None,
            org_type="shipper" if x.role == Role.shipper else "carrier",
        )
        s.add(org)
        s.flush()
        org_id = org.id
    u = User(
        name=x.name,
        email=x.email.lower(),
        password=hash_password(x.password),
        role=x.role.value,
        organization_id=org_id,
        phone=x.phone,
        active=True,
    )
    s.add(u)
    try:
        s.commit()
    except IntegrityError:
        s.rollback()
        raise HTTPException(409, "Email already registered")
    s.refresh(u)
    access, refresh_token = issue_session_tokens(u, s)
    return {
        "id": u.id,
        "name": u.name,
        "email": u.email,
        "role": u.role,
        "organization_id": u.organization_id,
        "token": access,
        "access_token": access,
        "refresh_token": refresh_token,
        "expires_in": 3600,
    }


@app.post("/api/v1/auth/login")
def login(x: LoginIn, request: Request, s: Session = Depends(db)):
    client_key = (
        f"{request.client.host if request.client else 'unknown'}:{x.email.lower()}"
    )
    enforce_login_rate_limit(client_key)
    u = s.scalar(select(User).where(User.email == x.email))
    if not u:
        u = s.scalar(select(User).where(User.email == x.email.lower()))
    if not ENABLE_DEMO_DATA and x.email.lower().endswith("@returnload.local"):
        raise HTTPException(403, "Demo disabled")
    if not u or not u.active or not verify_password(x.password, u.password):
        raise HTTPException(401, "Invalid email or password")
    access, refresh_token = issue_session_tokens(u, s)
    return {
        "id": u.id,
        "name": u.name,
        "email": u.email,
        "role": u.role,
        "organization_id": u.organization_id,
        "token": access,
        "access_token": access,
        "refresh_token": refresh_token,
        "expires_in": 3600,
    }


@app.post("/api/v1/auth/change-password")
def change_password(
    x: ChangePasswordIn, s: Session = Depends(db), user: User = Depends(current_user)
):
    if not verify_password(x.current_password, user.password):
        raise HTTPException(401, "Current password is incorrect")
    user.password = hash_password(x.new_password)
    s.query(RefreshSession).filter(RefreshSession.user_id == user.id).update(
        {"revoked": True}
    )
    s.add(AuditLog(user_id=user.id, action="password_changed", resource=user.id))
    s.commit()
    return {"updated": True}


@app.get("/api/v1/org/me")
def org_me(s: Session = Depends(db), user: User = Depends(current_user)):
    org = s.get(Organization, user.organization_id) if user.organization_id else None
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "phone": user.phone,
        "active": user.active,
        "organization": (
            {"id": org.id, "name": org.name, "gstin": org.gstin, "org_type": org.org_type}
            if org
            else None
        ),
    }


@app.get("/api/v1/org/users")
def list_org_users(
    s: Session = Depends(db),
    user: User = Depends(require_roles("fleet_manager", "admin")),
):
    query = select(User)
    if user.role == "fleet_manager":
        if not user.organization_id:
            return []
        query = query.where(User.organization_id == user.organization_id)
    return [
        {
            "id": u.id,
            "name": u.name,
            "email": u.email,
            "role": u.role,
            "phone": u.phone,
            "organization_id": u.organization_id,
            "active": u.active,
        }
        for u in s.scalars(query.order_by(User.created_at.desc()))
    ]


@app.post("/api/v1/org/users", status_code=201)
def create_org_user(
    x: OrgUserIn,
    s: Session = Depends(db),
    user: User = Depends(require_roles("fleet_manager", "admin")),
):
    if user.role != "admin" and x.role == Role.admin:
        raise HTTPException(403, "Only global administrators can provision admin accounts")
    if (
        not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", x.email)
        or x.email.lower().endswith("@returnload.local")
    ):
        raise HTTPException(422, "Invalid or reserved email")
    if s.scalar(select(User).where(func.lower(User.email) == x.email.lower())):
        raise HTTPException(409, "Email already registered")
    created = User(
        name=x.name,
        email=x.email.lower(),
        password=hash_password(x.password),
        role=x.role.value,
        organization_id=user.organization_id,
        phone=x.phone,
        active=True,
    )
    s.add(created)
    s.flush()
    s.add(AuditLog(user_id=user.id, action="org_user_created", resource=created.id))
    s.commit()
    return {
        "id": created.id,
        "name": created.name,
        "email": created.email,
        "role": created.role,
        "organization_id": created.organization_id,
        "active": created.active,
    }


@app.patch("/api/v1/org/users/{target_id}")
def update_org_user(
    target_id: str,
    x: OrgUserPatchIn,
    s: Session = Depends(db),
    user: User = Depends(require_roles("fleet_manager", "admin")),
):
    if target_id == user.id:
        raise HTTPException(409, "Cannot change your own active status")
    target = s.get(User, target_id)
    if not target or (
        user.role == "fleet_manager"
        and (not user.organization_id or target.organization_id != user.organization_id)
    ):
        raise HTTPException(404, "User not found")
    target.active = x.active
    s.add(AuditLog(user_id=user.id, action="org_user_updated", resource=target.id))
    s.commit()
    return {"id": target.id, "active": target.active}


@app.post("/api/v1/auth/refresh")
def refresh(x: RefreshIn, s: Session = Depends(db)):
    try:
        payload = decode_token(x.refresh_token)
    except Exception:
        raise HTTPException(401, "Invalid or expired refresh token")
    if payload.get("typ") != "refresh":
        raise HTTPException(401, "Refresh token required")
    session = s.scalar(
        select(RefreshSession)
        .where(RefreshSession.token_hash == hash_token(x.refresh_token))
        .with_for_update()
    )
    if (
        not session
        or session.revoked
        or session.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc)
    ):
        raise HTTPException(401, "Refresh token has been revoked or expired")
    user = s.get(User, payload.get("sub"))
    if not user or (
        not ENABLE_DEMO_DATA and user.email.lower().endswith("@returnload.local")
    ):
        raise HTTPException(401, "User not found")
    session.revoked = True
    access, refresh_token = issue_session_tokens(user, s)
    return {
        "token": access,
        "access_token": access,
        "refresh_token": refresh_token,
        "expires_in": 3600,
    }


@app.post("/api/v1/auth/logout")
def logout(x: RefreshIn, s: Session = Depends(db), user=Depends(current_user)):
    session = s.scalar(
        select(RefreshSession).where(
            RefreshSession.token_hash == hash_token(x.refresh_token),
            RefreshSession.user_id == user.id,
        )
    )
    if session:
        session.revoked = True
        s.commit()
    return {"logged_out": True}


@app.post("/api/v1/drivers", status_code=201)
def create_driver(
    x: DriverIn,
    s: Session = Depends(db),
    user=Depends(require_roles("truck_owner", "fleet_manager", "admin")),
):
    d = Driver(owner_id=user.id, organization_id=user.organization_id, **x.model_dump())
    s.add(d)
    s.flush()
    s.add(AuditLog(user_id=user.id, action="driver_created", resource=d.id))
    s.commit()
    s.refresh(d)
    return {
        "id": d.id,
        "name": d.name,
        "license_number": d.license_number,
        "phone": d.phone,
        "max_shift_hours": d.max_shift_hours,
        "active": d.active,
    }


@app.get("/api/v1/drivers")
def list_drivers(s: Session = Depends(db), user=Depends(current_user)):
    owners = same_org_owner_ids(s, user)
    query = select(Driver) if owners is None else select(Driver).where(Driver.owner_id.in_(owners))
    return [
        {
            "id": d.id,
            "name": d.name,
            "license_number": d.license_number,
            "phone": d.phone,
            "max_shift_hours": d.max_shift_hours,
            "active": d.active,
        }
        for d in s.scalars(query.order_by(Driver.created_at.desc()))
    ]


@app.post("/api/v1/vehicles", response_model=VehicleOut)
def vehicle(
    x: VehicleIn,
    s: Session = Depends(db),
    user=Depends(require_roles("truck_owner", "fleet_manager", "admin")),
):
    v = Vehicle(owner_id=user.id, **x.model_dump())
    s.add(v)
    s.commit()
    s.refresh(v)
    return v


@app.get("/api/v1/vehicles", response_model=list[VehicleOut])
def vehicles(
    user_id: Optional[str] = None, s: Session = Depends(db), user=Depends(current_user)
):
    owners = same_org_owner_ids(s, user)
    if user_id:
        if owners is not None and user_id not in owners:
            raise HTTPException(403, "Vehicle access denied")
        return list(s.scalars(select(Vehicle).where(Vehicle.owner_id == user_id)))
    query = select(Vehicle) if owners is None else select(Vehicle).where(Vehicle.owner_id.in_(owners))
    return list(s.scalars(query))


@app.post("/api/v1/trips")
def trip(
    x: TripIn,
    s: Session = Depends(db),
    user=Depends(require_roles("truck_owner", "fleet_manager", "admin")),
):
    vehicle = s.get(Vehicle, x.vehicle_id)
    owners = same_org_owner_ids(s, user)
    if not vehicle or (owners is not None and vehicle.owner_id not in owners):
        raise HTTPException(403, "Vehicle access denied")
    route_hours = x.max_route_hours
    if x.driver_id:
        driver = s.get(Driver, x.driver_id)
        if not driver or not driver.active or (owners is not None and driver.owner_id not in owners):
            raise HTTPException(403, "Driver unavailable or access denied")
        route_hours = min(route_hours, driver.max_shift_hours)
    if utc(x.departure_at) < datetime.now(timezone.utc):
        raise HTTPException(422, "Trip departure must be in the future")
    payload = x.model_dump()
    payload["max_route_hours"] = route_hours
    t = Trip(owner_id=user.id, **payload)
    s.add(t)
    s.commit()
    s.refresh(t)
    return t


@app.get("/api/v1/trips")
def trips(s: Session = Depends(db), user=Depends(current_user)):
    owners = same_org_owner_ids(s, user)
    query = select(Trip) if owners is None else select(Trip).where(Trip.owner_id.in_(owners))
    return list(
        s.scalars(
            query.order_by(
                (Trip.departure_at < datetime.now(timezone.utc).replace(tzinfo=None)),
                Trip.departure_at,
            )
        )
    )


@app.post("/api/v1/shipments", response_model=ShipmentOut)
def shipment(
    x: ShipmentIn,
    s: Session = Depends(db),
    user=Depends(require_roles("shipper", "admin")),
):
    x.cargo_type = x.cargo_type.strip()
    if len(x.cargo_type) < 2 or not x.title.strip():
        raise HTTPException(422, "Provide a cargo type and title")
    if x.cargo_type.lower() in {"hazardous", "dangerous_goods", "class_1"}:
        raise HTTPException(
            422, "Hazardous cargo is not supported in the initial safety profile"
        )
    if utc(x.pickup_by) < datetime.now(timezone.utc):
        raise HTTPException(422, "Pickup deadline passed")
    if utc(x.deliver_by) <= utc(x.pickup_by):
        raise HTTPException(422, "Delivery deadline must be after pickup deadline")
    dimensions = x.cargo_dimensions or {}
    if (x.pickup_from and x.pickup_from > x.pickup_by) or (
        x.delivery_from and x.delivery_from > x.deliver_by
    ):
        raise HTTPException(422, "Invalid window")
    if len(",".join(x.compatible_vehicle_types)) > 255 or any(
        not a or "," in a for a in x.compatible_vehicle_types
    ):
        raise HTTPException(422, "Invalid vehicle types")
    if set(dimensions) - {"length_m", "width_m", "height_m"} or any(
        value <= 0 for value in dimensions.values()
    ):
        raise HTTPException(422, "Cargo dimensions cannot be negative")
    values = x.model_dump(exclude={"compatible_vehicle_types", "cargo_dimensions"})
    sh = Shipment(
        shipper_id=user.id,
        compatible_vehicle_types=",".join(x.compatible_vehicle_types) or None,
        cargo_dimensions_json=json.dumps(dimensions) if dimensions else None,
        **values,
    )
    s.add(sh)
    s.commit()
    s.refresh(sh)
    return {
        **ShipmentOut.model_validate(sh).model_dump(),
        "compatible_vehicle_types": x.compatible_vehicle_types,
    }


@app.get("/api/v1/shipments", response_model=list[ShipmentOut])
def shipments(
    s: Session = Depends(db),
    status_filter: str = "available",
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user=Depends(current_user),
):
    expire(s)
    query = select(Shipment).where(Shipment.status == status_filter)
    if status_filter != "available" and user.role not in ("admin", "fleet_manager"):
        query = query.where(Shipment.shipper_id == user.id)
    return list(s.scalars(query.offset(offset).limit(limit)))


def expire(s):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    rows = list(
        s.scalars(
            select(Booking)
            .where(Booking.status == "requested", Booking.reservation_expires_at <= now)
            .order_by(Booking.id)
            .with_for_update()
        )
    )
    for b in rows:
        b.status = "expired"
        s.get(Shipment, b.shipment_id).status = "available"
    if rows:
        s.commit()


def resources(s, key, user, lock=False):
    q = select(Trip).where(Trip.id == key)
    t = s.scalar(q.with_for_update() if lock else q)
    if not t:
        raise HTTPException(404, "Trip not found")
    if not trip_accessible(t, user, s):
        raise HTTPException(403, "Trip access denied")
    v = s.get(Vehicle, t.vehicle_id, with_for_update=lock)
    if not v:
        raise HTTPException(409, "Missing vehicle")
    fixed = list(
        s.scalars(
            select(Shipment)
            .join(Booking, Booking.shipment_id == Shipment.id)
            .where(
                Booking.trip_id == key,
                Booking.status.not_in(
                    ("cancelled", "expired", "completed", "delivered")
                ),
            )
        )
    )
    return t, v, fixed


@app.get("/api/v1/trips/{trip_id}/recommendations")
def recommendations(
    trip_id: str,
    s: Session = Depends(db),
    user=Depends(current_user),
    route_weight: float = Query(0.4, ge=0, le=1),
    profit_weight: float = Query(0.4, ge=0, le=1),
):
    expire(s)
    t, v, fixed = resources(s, trip_id, user)
    if route_weight + profit_weight > 1:
        raise HTTPException(422, "Weights exceed one")
    utilization_weight = round(1.0 - route_weight - profit_weight, 4)
    available = list(s.scalars(select(Shipment).where(Shipment.status == "available")))
    corridor_loads = [sh for sh in available if within_corridor(t, sh)]
    net = Network([t], fixed + corridor_loads)
    try:
        base = best(t, v, fixed, net)
    except ValueError as exc:
        raise HTTPException(409, "Existing trip is infeasible: " + str(exc))
    out = []
    departure_passed = utc(t.departure_at) < datetime.now(timezone.utc)
    for sh in available:
        static_checks = diagnose_compatibility(v, sh)
        constraint_checks = {key: passed for key, passed, _ in static_checks}
        corridor_ok = within_corridor(t, sh)
        constraint_checks.update(
            {
                "corridor": corridor_ok,
                "driver_hours": not departure_passed,
                "windows": not departure_passed,
                "detour": corridor_ok,
            }
        )
        static_failures = [msg for _, passed, msg in static_checks if not passed]
        if not corridor_ok:
            static_failures.append("Outside trip detour corridor")
        if departure_passed:
            static_failures.append("Departure has passed")
        row = dict(
            shipment=ShipmentOut.model_validate(sh).model_dump(),
            feasible=False,
            score=0.0,
            route_compatibility=0.0,
            detour_km=None,
            estimated_revenue_inr=round(sh.price_inr, 2),
            estimated_expense_inr=None,
            expected_contribution_inr=None,
            arrival=None,
            remaining_tonnes=None,
            remaining_m3=None,
            provider=net.provider,
            attribution=net.attribution,
            warning=net.warning,
            constraints=list(constraint_checks.keys()),
            constraint_checks=constraint_checks,
            weights_used={
                "route_weight": route_weight,
                "profit_weight": profit_weight,
                "utilization_weight": utilization_weight,
            },
            reasons=static_failures or ["Evaluated against route constraints"],
        )
        if static_failures:
            out.append(row)
            continue
        try:
            r = best(t, v, fixed + [sh], net)
            extra = r["distance_km"] - base["distance_km"]
            profit = r["benefit"] - base["benefit"]
            route = max(0.0, 100.0 * (1.0 - r["detour_km"] / t.max_detour_km))
            score = (
                route_weight * route
                + profit_weight * min(100.0, max(0.0, profit / 150.0))
                + utilization_weight * 100.0 * sh.weight_tonnes / v.capacity_tonnes
            )
            remaining_t = round(
                v.capacity_tonnes - max(a["occupancy_tonnes"] for a in r["stops"]), 3
            )
            remaining_m = round(
                v.capacity_m3 - max(a["occupancy_m3"] for a in r["stops"]), 3
            )
            constraint_checks.update({"driver_hours": True, "windows": True, "detour": True})
            row.update(
                feasible=True,
                score=round(score, 1),
                route_compatibility=round(route, 1),
                detour_km=round(extra, 2),
                estimated_revenue_inr=round(sh.price_inr, 2),
                estimated_expense_inr=round(sh.price_inr - profit, 2),
                expected_contribution_inr=round(profit, 2),
                arrival=next(
                    a["arrival"]
                    for a in r["stops"]
                    if a["shipment_id"] == sh.id and a["kind"] == "delivery"
                ),
                remaining_tonnes=remaining_t,
                remaining_m3=remaining_m,
                constraint_checks=constraint_checks,
                reasons=[
                    f"Fits existing commitments · estimated incremental ₹{profit:.0f} ({extra:.1f} km detour)",
                    f"Route compatibility {route:.0f}% · leaves {remaining_t:.1f} t / {remaining_m:.1f} m³ free",
                ],
            )
        except ValueError as exc:
            msg = str(exc)
            if "deadline" in msg.lower():
                constraint_checks["windows"] = False
            elif "driver" in msg.lower():
                constraint_checks["driver_hours"] = False
            elif "detour" in msg.lower():
                constraint_checks["detour"] = False
            elif "capacity" in msg.lower():
                constraint_checks["weight"] = False
                constraint_checks["volume"] = False
            row["constraint_checks"] = constraint_checks
            row["reasons"] = [msg]
        out.append(row)
    return sorted(out, key=lambda x: (x["feasible"], x["score"]), reverse=True)


@app.post("/api/v1/bookings")
def booking(
    x: BookingIn,
    s: Session = Depends(db),
    user=Depends(require_roles("truck_owner", "fleet_manager", "admin")),
    idempotency_key: Optional[str] = Header(None, max_length=200, min_length=1),
):
    expire(s)
    try:
        t, v, fixed = resources(s, x.trip_id, user, True)
        if idempotency_key:
            prior = s.scalar(
                select(IdempotencyRecord).where(
                    IdempotencyRecord.user_id == user.id,
                    IdempotencyRecord.request_key == idempotency_key,
                )
            )
            if prior:
                existing = s.get(Booking, prior.booking_id)
                if (
                    existing
                    and existing.shipment_id == x.shipment_id
                    and existing.trip_id == t.id
                ):
                    return existing
                raise HTTPException(409, "Key already used for another request")
        sh = s.scalar(
            select(Shipment).where(Shipment.id == x.shipment_id).with_for_update()
        )
        if not sh or sh.status != "available":
            raise HTTPException(409, "Shipment unavailable")
        if utc(t.departure_at) < datetime.now(timezone.utc):
            raise HTTPException(409, "Departure has passed")
        others = s.scalars(
            select(Trip)
            .join(Booking, Booking.trip_id == Trip.id)
            .where(
                Trip.vehicle_id == v.id,
                Trip.id != t.id,
                Booking.status.not_in(
                    ("cancelled", "expired", "completed", "delivered")
                ),
            )
        )
        if any(
            o.departure_at < t.departure_at + timedelta(hours=t.max_route_hours)
            and t.departure_at < o.departure_at + timedelta(hours=o.max_route_hours)
            for o in others
        ):
            raise HTTPException(409, "Vehicle already reserved for overlapping trip")
        best(t, v, fixed + [sh], Network([t], fixed + [sh]))
        b = Booking(
            **x.model_dump(),
            reservation_expires_at=min(
                utc(t.departure_at), datetime.now(timezone.utc) + timedelta(minutes=30)
            ),
        )
        sh.status = "reserved"
        s.add(b)
        s.flush()
        if idempotency_key:
            s.add(
                IdempotencyRecord(
                    user_id=user.id, request_key=idempotency_key, booking_id=b.id
                )
            )
        s.add(
            Notification(
                user_id=sh.shipper_id,
                title="Booking requested",
                message=f"A carrier requested {sh.title}",
            )
        )
        s.add(AuditLog(user_id=user.id, action="booking_created", resource=sh.id))
        s.commit()
        s.refresh(b)
        return b
    except IntegrityError:
        s.rollback()
        raise HTTPException(409, "Booking conflict")
    except ValueError as exc:
        s.rollback()
        raise HTTPException(409, str(exc))


def _query_bookings(s: Session, user: User, limit: int = 200, offset: int = 0):
    expire(s)
    query = (
        select(Booking, Shipment, Trip)
        .join(Shipment, Shipment.id == Booking.shipment_id)
        .join(Trip, Trip.id == Booking.trip_id)
    )
    if user.role == "shipper":
        query = query.where(Shipment.shipper_id == user.id)
    else:
        owners = same_org_owner_ids(s, user)
        if owners is not None:
            query = query.where(Trip.owner_id.in_(owners))
    rows = []
    for b, sh, t in s.execute(
        query.order_by(Booking.created_at.desc()).offset(offset).limit(limit)
    ).all():
        rows.append(
            {
                "id": b.id,
                "status": b.status,
                "reservation_expires_at": utc(b.reservation_expires_at)
                if b.status == "requested" and b.reservation_expires_at
                else None,
                "created_at": b.created_at,
                "trip_id": t.id,
                "origin": t.origin,
                "destination": t.destination,
                "shipment_id": sh.id,
                "shipment_title": sh.title,
                "price_inr": sh.price_inr,
            }
        )
    return rows


@app.get("/api/v1/bookings")
def bookings(
    s: Session = Depends(db),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user=Depends(current_user),
):
    return _query_bookings(s, user, limit, offset)


@app.patch("/api/v1/bookings/{booking_id}/status")
def booking_status(
    booking_id: str, x: StatusIn, s: Session = Depends(db), user=Depends(current_user)
):
    allowed = {
        "requested": {"accepted", "cancelled"},
        "accepted": {"confirmed", "cancelled"},
        "confirmed": {"pickup_pending", "cancelled"},
        "pickup_pending": {"cargo_picked_up", "cancelled"},
        "cargo_picked_up": {"in_transit", "disputed"},
        "in_transit": {"delivered", "disputed"},
        "delivered": {"completed", "disputed"},
        "disputed": {"completed"},
        "completed": set(),
        "cancelled": set(),
    }
    expire(s)
    b = s.get(Booking, booking_id, with_for_update=True)
    if not b:
        raise HTTPException(404, "Booking not found")
    trip = s.get(Trip, b.trip_id)
    shipment = s.get(Shipment, b.shipment_id)
    if not trip or not shipment:
        raise HTTPException(404, "Booking resources not found")
    if not trip_accessible(trip, user, s) and user.id != shipment.shipper_id:
        raise HTTPException(403, "Booking access denied")
    if x.status not in allowed.get(b.status, set()):
        raise HTTPException(409, "Invalid booking transition")
    if user.role not in ("admin", "fleet_manager"):
        if x.status in ("accepted", "completed") and user.id != shipment.shipper_id:
            raise HTTPException(403, "Shipper confirmation required")
        if (
            x.status
            in (
                "confirmed",
                "pickup_pending",
                "cargo_picked_up",
                "in_transit",
                "delivered",
            )
            and user.id != trip.owner_id
        ):
            raise HTTPException(403, "Carrier action required")

    if b.status == "requested" and utc(
        b.reservation_expires_at or b.created_at
    ) <= datetime.now(timezone.utc):
        raise HTTPException(409, "Expired")
    if x.status == "completed":
        shipment.status = "completed"
    b.status = x.status
    if x.status == "cancelled" and shipment.status == "reserved":
        shipment.status = "available"
    s.add(
        Notification(
            user_id=trip.owner_id
            if user.id == shipment.shipper_id
            else shipment.shipper_id,
            title="Booking status updated",
            message=f"Booking for {shipment.title} is now {x.status}",
        )
    )
    s.add(
        AuditLog(user_id=user.id, action="booking_status_changed", resource=booking_id)
    )
    s.commit()
    s.refresh(b)
    return b


@app.get("/api/v1/analytics/summary")
def summary(s: Session = Depends(db), user=Depends(current_user)):
    report = earnings(s, user)
    return dict(
        available=s.scalar(
            select(func.count())
            .select_from(Shipment)
            .where(Shipment.status == "available")
        ),
        bookings=len(report["records"]),
        gross_revenue_inr=report["gross_revenue_inr"],
        completed=sum(r["status"] == "completed" for r in report["records"]),
    )


@app.get("/api/v1/analytics/earnings")
def earnings(s: Session = Depends(db), user=Depends(current_user)):
    rows = _query_bookings(s, user, limit=1000, offset=0)
    # Compute one denominator per trip, even for shipper-scoped reports.
    visible = {b["trip_id"] for b in rows}
    completed = dict(
        s.execute(
            select(Booking.trip_id, func.count())
            .where(Booking.status == "completed", Booking.trip_id.in_(visible))
            .group_by(Booking.trip_id)
        ).all()
    )
    resources_by_trip = {
        t.id: (t, v)
        for t, v in s.execute(
            select(Trip, Vehicle)
            .join(Vehicle, Vehicle.id == Trip.vehicle_id)
            .where(Trip.id.in_(visible))
        )
    }
    records = []
    for b in rows:
        t, v = resources_by_trip[b["trip_id"]]
        km = (
            haversine(t.origin_lat, t.origin_lon, t.destination_lat, t.destination_lon)
            * 1.18
        )
        share = (
            km
            * (95 / v.mileage_kmpl + v.operating_cost_per_km)
            / max(1, completed.get(t.id, 0))
        )
        revenue = b["price_inr"] if b["status"] == "completed" else 0
        expense = share if revenue else 0
        records.append(
            dict(
                booking_id=b["id"],
                trip_id=t.id,
                status=b["status"],
                revenue_inr=revenue,
                distance_km=round(km, 1),
                variable_expenses_inr=round(expense, 2),
                contribution_inr=round(revenue - expense, 2),
            )
        )
    return dict(
        records=records,
        gross_revenue_inr=sum(r["revenue_inr"] for r in records),
        contribution_inr=round(sum(r["contribution_inr"] for r in records), 2),
        data_type="application_records",
        method="Completed only. Simulated direct cost shared across all completed loads per trip.",
    )


@app.get("/api/v1/dashboard")
def dashboard(s: Session = Depends(db), user=Depends(current_user)):
    if user.role == "shipper":
        return {
            "role": user.role,
            "my_shipments": len(
                list(s.scalars(select(Shipment).where(Shipment.shipper_id == user.id)))
            ),
            "active_bookings": sum(
                row["status"] not in {"expired", "completed", "cancelled"}
                for row in _query_bookings(s, user, limit=1000, offset=0)
            ),
        }
    if user.role == "admin":
        return {
            "role": user.role,
            "users": len(list(s.scalars(select(User)))),
            "shipments": len(list(s.scalars(select(Shipment)))),
            "bookings": len(_query_bookings(s, user, limit=1000, offset=0)),
        }
    return {
        "role": user.role,
        "vehicles": len(
            list(s.scalars(select(Vehicle).where(Vehicle.owner_id == user.id)))
        ),
        "trips": len(list(s.scalars(select(Trip).where(Trip.owner_id == user.id)))),
        "bookings": len(_query_bookings(s, user, limit=1000, offset=0)),
    }


class SolveIn(Input):
    trip_id: str


class FleetSolveIn(Input):
    trip_ids: list[str] = Field(default_factory=list, max_length=30)


carrier = require_roles("truck_owner", "fleet_manager", "admin")


def planning_inputs(x, s, user):
    """Snapshot one planning problem. Scenario changes only affect detached copies."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    expired = set(
        s.scalars(
            select(Booking.shipment_id).where(
                Booking.status == "requested", Booking.reservation_expires_at <= now
            )
        )
    )
    removed = set(x.cancelled_shipment_ids)
    displaced = []
    excluded = []
    ids = x.trip_ids or [
        t.id for t in trips(s, user) if utc(t.departure_at) > datetime.now(timezone.utc)
    ]
    if len(ids) > 30:
        raise HTTPException(422, "Select at most 30 trips")
    fleet = []

    def clone(obj):
        return SimpleNamespace(
            **{c.name: getattr(obj, c.name) for c in obj.__table__.columns}
        )

    for key in ids:
        trip, vehicle, fixed = resources(s, key, user)
        t, v = clone(trip), clone(vehicle)
        if utc(t.departure_at) < datetime.now(timezone.utc):
            raise HTTPException(409, "Select an upcoming trip")
        fixed = [
            clone(item)
            for item in fixed
            if item.id not in removed and item.id not in expired
        ]
        if not v.active or (
            x.available_vehicle_ids is not None and v.id not in x.available_vehicle_ids
        ):
            displaced.extend(fixed)
            excluded.append(t.id)
            continue
        t.max_detour_km = x.max_detour_km or t.max_detour_km
        t.departure_at += timedelta(hours=x.delay_hours)
        v.capacity_tonnes *= x.capacity_multiplier
        v.capacity_m3 *= x.capacity_multiplier
        v.operating_cost_per_km *= x.operating_multiplier
        fleet.append((t, v, fixed))
    loads = [
        clone(a)
        for a in s.scalars(
            select(Shipment)
            .where((Shipment.status == "available") | Shipment.id.in_(expired))
            .order_by(Shipment.id)
            .limit(201)
        )
        if a.id not in x.cancelled_shipment_ids
    ]
    if len(loads) > 200 or len(loads) * x.demand_multiplier > 200:
        raise HTTPException(422, "Planning pool exceeds 200 loads")
    count = round(len(loads) * x.demand_multiplier)
    for i in range(len(loads), count):
        a = SimpleNamespace(**vars(loads[i % len(loads)]))
        a.id = f"scenario-{i}"
        loads.append(a)
    loads = loads[:count]
    if x.deadline_hours is not None and fleet:
        for a in loads:
            a.deliver_by = min(t.departure_at for t, _, _ in fleet) + timedelta(
                hours=x.deadline_hours
            )
    loads.extend(displaced)
    return fleet, loads, excluded, [a.id for a in displaced]


def solve_inputs(x, inputs, strategy):
    fleet, loads, excluded, displaced = inputs
    try:
        result = plan(fleet, loads, strategy, x.fuel_price_inr, x.seconds)
    except ValueError as exc:
        raise HTTPException(409, str(exc))
    titles = {a.id: a.title for a in loads}
    for t, v, fixed in fleet:
        titles.update({a.id: a.title for a in fixed})
    result.update(
        trip_count=len(fleet),
        shipment_count=len(titles),
        excluded_trip_ids=excluded,
        requires_reassignment=displaced,
        shipment_titles=titles,
        preview_only=True,
    )
    return result


def scenario(x, s, user):
    return solve_inputs(x, planning_inputs(x, s, user), "optimized")


@app.post("/api/v1/optimization/solve")
def solve(x: SolveIn, s: Session = Depends(db), user=Depends(carrier)):
    return scenario(WhatIfIn(trip_ids=[x.trip_id]), s, user)


@app.post("/api/v1/optimization/fleet")
def solve_fleet(x: FleetSolveIn, s: Session = Depends(db), user=Depends(carrier)):
    return scenario(WhatIfIn(trip_ids=x.trip_ids), s, user)


@app.post("/api/v1/optimization/what-if")
@app.post("/api/v1/optimization/reoptimize")
def compare(x: WhatIfIn, s: Session = Depends(db), user=Depends(carrier)):
    inputs = planning_inputs(x, s, user)
    plans = {
        k: solve_inputs(x, inputs, k) for k in ("empty", "first", "greedy", "optimized")
    }
    winner = plans["optimized"]
    for key in ("empty", "first", "greedy"):
        reference = plans[key]
        revenue = winner["revenue"] - reference["revenue"]
        expense = winner["expenses"] - reference["expenses"]
        reference["difference_to_optimized"] = {
            "added": sorted(
                set(winner["shipment_ids"]) - set(reference["shipment_ids"])
            ),
            "removed": sorted(
                set(reference["shipment_ids"]) - set(winner["shipment_ids"])
            ),
            "revenue_inr": round(revenue, 2),
            "expense_inr": round(expense, 2),
            "benefit_inr": round(winner["contribution"] - reference["contribution"], 2),
            "km": round(winner["distance_km"] - reference["distance_km"], 2),
            "co2_kg": round((winner["litres"] - reference["litres"]) * 2.68, 2),
            "utilization_points": round(
                (winner["utilization"] - reference["utilization"]) * 100, 2
            ),
        }
    return plans


class RouteIn(Input):
    trip_id: str
    shipment_ids: list[str] = Field(default_factory=list, max_length=8)


@app.post("/api/v1/routing/plan")
def route_plan(x: RouteIn, s: Session = Depends(db), user=Depends(carrier)):
    expire(s)
    t, v, loads = resources(s, x.trip_id, user)
    if utc(t.departure_at) < datetime.now(timezone.utc):
        raise HTTPException(409, "Select an upcoming trip")
    for key in x.shipment_ids:
        item = s.get(Shipment, key)
        if not item or item.status != "available" or item in loads:
            raise HTTPException(409, "Invalid shipment selection")
        loads.append(item)
    net = Network([t], loads)
    try:
        r = best(t, v, loads, net)
        r.update(status="feasible")
    except ValueError as exc:
        r = dict(
            status="no_feasible_route_found",
            stops=[],
            reason=str(exc),
            distance_km=None,
        )
    if net.provider == "osrm" and r["distance_km"] is not None:
        r["geometry"] = geometry(
            [(t.origin_lat, t.origin_lon)]
            + [(a["latitude"], a["longitude"]) for a in r["stops"]]
            + [(t.destination_lat, t.destination_lon)]
        )
    if net.provider == "osrm" and not r.get("geometry"):
        net.warning += " Geometry unavailable. Straight lines link stops."
    r.update(
        provider=net.provider,
        attribution=net.attribution,
        limitations=TRUCK_LIMITATIONS_NOTE,
        warning=net.warning,
        truck_restrictions_verified=False,
        shipment_titles={load.id: load.title for load in loads},
        origin_lat=t.origin_lat,
        origin_lon=t.origin_lon,
        destination_lat=t.destination_lat,
        destination_lon=t.destination_lon,
        origin=t.origin,
        destination=t.destination,
        trip_id=t.id,
    )
    return r


class CostIn(Input):
    distance_km: float = Field(gt=0)
    empty_distance_km: float = Field(gt=0)
    revenue: float = 0
    mileage_empty: float = Field(default=4.5, gt=0)
    mileage_loaded: float = Field(default=4, gt=0)
    diesel_price: float = Field(default=95, gt=0)
    tolls: float = 0
    loading: float = 0
    unloading: float = 0
    waiting_hours: float = Field(default=0, ge=0)
    waiting_rate: float = 250
    driver_allowance: float = 0
    maintenance_per_km: float = 2.2
    platform_fee: float = 0


@app.post("/api/v1/analytics/costs")
def cost_estimate(x: CostIn):
    values = x.model_dump()
    if min(values.values()) < 0:
        raise HTTPException(422, "Negative cost or revenue")
    revenue = values.pop("revenue")
    return costs(CostInputs(**values), revenue)


class EmissionIn(Input):
    distance_km: float = Field(gt=0)
    mileage_kmpl: float = Field(gt=0)
    factor_kg_per_litre: float = Field(default=2.68, gt=0)


@app.post("/api/v1/analytics/emissions")
def emission_estimate(x: EmissionIn):
    return {
        "estimated_co2_kg": emissions(
            x.distance_km, x.mileage_kmpl, x.factor_kg_per_litre
        ),
        "is_estimate": True,
    }


class PriceIn(Input):
    distance_km: float = Field(gt=0)
    weight_tonnes: float = Field(gt=0)
    volume_m3: float = Field(gt=0)
    vehicle_type: str = "container_truck"
    diesel_price: float = Field(default=95, gt=0)
    demand_index: float = Field(default=1, ge=0.5, le=2)
    urgency: float = Field(default=1, ge=0.8, le=1.5)


@app.post("/api/v1/pricing/estimate")
def pricing(x: PriceIn):
    fuel = (x.distance_km / 4) * x.diesel_price
    handling = 700 + x.weight_tonnes * 180
    base = fuel + handling + x.distance_km * 2.2
    reasonable = max(
        round(base * 1.05), round(base * 1.22 * x.demand_index * x.urgency)
    )
    return {
        "minimum_inr": round(base * 1.05),
        "reasonable_inr": reasonable,
        "range_inr": {"low": round(base * 1.05), "high": round(reasonable * 1.25)},
        "estimated_transporter_contribution_inr": round(reasonable - base),
        "method": "transparent_cost_baseline",
        "market_verified": False,
    }


@app.get("/api/v1/forecast/demand")
def demand_forecast(city: Optional[str] = None, s: Session = Depends(db)):
    rows = list(s.scalars(select(Shipment)))
    filtered = [x for x in rows if not city or x.pickup_city.lower() == city.lower()]
    by_city = {}
    for x in rows:
        by_city[x.pickup_city] = by_city.get(x.pickup_city, 0) + 1
    history = len(filtered)
    return {
        "city": city or "all",
        "predicted_next_period": round(
            history / max(1, len({r.pickup_by.date() for r in filtered})), 2
        ),
        "historical_count": history,
        "historical_by_city": by_city,
        "model": "mean_per_active_pickup_day",
        "data_type": "application_records",
        "uncertainty": "High. Counts cover active pickup dates only.",
        "metrics": None,
    }


class ForecastIn(Input):
    city: str
    model: str = "historical_average"
    days_ahead: int = Field(default=1, ge=1, le=30)


@app.post("/api/v1/forecast/predict")
def forecast_predict(x: ForecastIn, s: Session = Depends(db)):
    rows = list(s.scalars(select(Shipment)))
    city_rows = [r for r in rows if r.pickup_city.lower() == x.city.lower()]
    if x.model == "historical_average":
        return {
            "city": x.city,
            "model": x.model,
            "prediction": round(
                len(city_rows) / max(1, len({r.pickup_by.date() for r in city_rows})), 2
            ),
            "data_type": "application_records",
            "uncertainty": "High: average per active pickup day",
        }
    if x.model not in ("random_forest", "xgboost"):
        raise HTTPException(422, "Unknown forecast model")
    path = ROOT / "artifacts" / f"demand_{x.model}.joblib"
    if not path.exists():
        return {
            "available": False,
            "model": x.model,
            "reason": "Model artifact is unavailable; train it first",
        }
    try:
        import joblib, numpy as np

        bundle = joblib.load(path)
        if x.city not in bundle["cities"]:
            raise HTTPException(422, "Unknown model city")
        day = datetime.fromisoformat(bundle["end"]) + timedelta(days=x.days_ahead)
        index = (day - datetime.fromisoformat(bundle["start"])).days
        prediction = float(
            bundle["model"].predict(
                np.array([[bundle["cities"][x.city], index, day.month, day.weekday()]])
            )[0]
        )
        return dict(
            available=True,
            model=x.model,
            city=x.city,
            version=bundle["version"],
            target_date=day.date(),
            prediction=round(max(0, prediction), 3),
            data_type="synthetic_demo"
            if bundle["synthetic"]
            else "imported_unverified",
        )
    except HTTPException:
        raise
    except Exception:
        return dict(available=False, reason="Model incompatible or unavailable")


@app.post("/api/v1/admin/history")
async def history(
    file: UploadFile = File(...),
    confirm_sha256: Optional[str] = None,
    user=Depends(require_roles("admin")),
):
    import hashlib

    raw = await file.read(2000001)
    if len(raw) > 2000000:
        raise HTTPException(413, "Maximum 2 MB")
    digest = hashlib.sha256(raw).hexdigest()
    errors = []
    seen = set()
    try:
        rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
        if (
            rows.fieldnames
            != "id,pickup_city,delivery_city,weight_tonnes,volume_m3,price_inr,created_at,cargo_type".split(
                ","
            )
        ):
            raise HTTPException(422, "Use the synthetic shipments header")
        for i, row in enumerate(rows, 2):
            try:
                if None in row or any(
                    not a
                    or len(a) > 120
                    or not a.isprintable()
                    or a.lstrip().startswith(("=", "+", "-", "@"))
                    for a in row.values()
                ):
                    raise ValueError()
                if row["id"] in seen:
                    raise ValueError()
                datetime.strptime(row["created_at"], "%Y-%m-%d")
                if any(
                    not 0 < float(row[k]) < 1e9
                    for k in ("weight_tonnes", "volume_m3", "price_inr")
                ):
                    raise ValueError()
                seen.add(row["id"])
            except ValueError:
                errors.append(i)
    except (UnicodeError, csv.Error):
        raise HTTPException(422, "Malformed UTF-8 CSV")
    report = dict(
        sha256=digest,
        valid_rows=len(seen),
        invalid_lines=errors[:50],
        error_count=len(errors),
        accepted=False,
    )
    if confirm_sha256:
        if digest != confirm_sha256 or errors or not seen:
            raise HTTPException(422, report)
        folder = ROOT / "storage" / "history"
        folder.mkdir(exist_ok=True, parents=True)
        (folder / (digest + ".csv")).write_bytes(raw)
        report["accepted"] = True
    return report


@app.get("/api/v1/forecast/model-metadata")
def forecast_metadata():
    path = ROOT / "artifacts" / "metadata.json"
    if not path.exists():
        return {"available": False, "reason": "Train the model artifact first"}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not data["metrics"] or not all(
            isinstance(row[k], (float, int))
            for row in data["metrics"].values()
            for k in ("mae", "rmse")
        ):
            raise ValueError()
        return {"available": True, **data}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {"available": False, "reason": "Model metadata is invalid"}


@app.get("/api/v1/admin/fraud-alerts")
def fraud_alerts(
    s: Session = Depends(db), user=Depends(require_roles("admin", "fleet_manager"))
):
    alerts = []
    for sh in s.scalars(select(Shipment)):
        if sh.price_inr > 100000 or sh.price_inr < 500:
            alerts.append(
                {
                    "id": sh.id,
                    "type": "price_outlier",
                    "risk_score": 78,
                    "explanation": "Freight price is outside the configured demonstration range",
                    "status": "needs_review",
                }
            )
        if sh.weight_tonnes > 50:
            alerts.append(
                {
                    "id": sh.id,
                    "type": "cargo_outlier",
                    "risk_score": 70,
                    "explanation": "Unusually high shipment weight",
                    "status": "needs_review",
                }
            )
    reviewed = set(
        s.scalars(
            select(AuditLog.resource).where(
                AuditLog.action.in_(("fraud_alert_dismissed", "fraud_alert_resolved"))
            )
        )
    )
    return {
        "alerts": [a for a in alerts if a["id"] not in reviewed],
        "automated_decision": False,
        "note": "Flags require human review; they are not fraud findings.",
    }


@app.get("/api/v1/admin/system-health")
def system_health(s: Session = Depends(db), user=Depends(require_roles("admin"))):
    db_status = "ok"
    redis_status = "not_configured"
    try:
        s.execute(select(1))
    except Exception:
        db_status = "error"
    if redis_client:
        try:
            redis_client.ping()
            redis_status = "ok"
        except Exception:
            redis_status = "error"
    routing_status = routing_health_check()
    return {
        "database": db_status,
        "redis": redis_status,
        "routing_provider": routing_status["attribution"],
        "routing_health": routing_status,
        "ml_artifacts": (ROOT / "artifacts" / "metadata.json").exists(),
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/v1/benchmark/strategies")
def benchmark(s: Session = Depends(db)):
    path = ROOT / "artifacts" / "benchmark.json"
    return json.loads(path.read_text()) if path.exists() else {"results": []}


@app.get("/api/v1/benchmark/strategies.csv")
def benchmark_csv(s: Session = Depends(db)):
    payload = benchmark(s)
    rows = payload["results"]
    output = io.StringIO()
    fields = sorted({key for row in rows for key in row})
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return Response(
        output.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=returnload-benchmark.csv"
        },
    )


@app.get("/api/v1/notifications")
def notifications(s: Session = Depends(db), user=Depends(current_user)):
    return list(
        s.scalars(
            select(Notification)
            .where(Notification.user_id == user.id)
            .order_by(Notification.created_at.desc())
        )
    )


@app.post("/api/v1/notifications/{notification_id}/email")
def notification_email(
    notification_id: str,
    send: bool = False,
    s: Session = Depends(db),
    user=Depends(current_user),
):
    notice = s.get(Notification, notification_id)
    if not notice or user.id != notice.user_id:
        raise HTTPException(404, "Notification not found")
    if send:
        enforce_login_rate_limit("mail:" + user.id)
    try:
        result = deliver(user.email, notice.title, notice.message, send)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except OSError:
        raise HTTPException(503, "Email service unavailable")
    if result["sent"]:
        s.add(
            AuditLog(user_id=user.id, action="notification_emailed", resource=notice.id)
        )
        s.commit()
    return result


@app.patch("/api/v1/notifications/{notification_id}/read")
def notification_read(
    notification_id: str, s: Session = Depends(db), user=Depends(current_user)
):
    n = s.get(Notification, notification_id)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Notification not found")
    n.read = True
    s.commit()
    s.refresh(n)
    return n


@app.post("/api/v1/tracking/{trip_id}/consent")
def consent(
    trip_id: str,
    x: TrackingConsentIn,
    s: Session = Depends(db),
    user=Depends(current_user),
):
    t = s.get(Trip, trip_id, with_for_update=True)
    if not t or user.id != t.owner_id:
        raise HTTPException(403, "Driver access required")
    c = s.scalar(select(TrackingConsent).where(TrackingConsent.trip_id == trip_id))
    if not c:
        c = TrackingConsent(trip_id=trip_id, driver_id=user.id, granted_by=user.id)
        s.add(c)
    c.active = x.active
    c.retention_days = min(x.retention_days, TRACKING_RETENTION_DAYS)
    if x.active:
        c.granted_at = datetime.now(timezone.utc)
        c.revoked_at = None
    else:
        c.revoked_at = datetime.now(timezone.utc)
        s.execute(delete(TrackingEvent).where(TrackingEvent.trip_id == trip_id))
    s.add(
        AuditLog(
            user_id=user.id,
            action="tracking_enabled" if x.active else "tracking_revoked",
            resource=trip_id,
        )
    )
    s.flush()
    purge_tracking_events(s, trip_id)
    s.commit()
    return {"active": x.active}


@app.post("/api/v1/tracking/location")
def tracking(x: LocationIn, s: Session = Depends(db), user=Depends(current_user)):
    t = s.get(Trip, x.trip_id, with_for_update=True)
    if not t or t.owner_id != user.id or not active_tracking_consent(s, t.id):
        raise HTTPException(403, "Driver consent required")
    purge_tracking_events(s, t.id)
    event = TrackingEvent(user_id=user.id, **x.model_dump())
    s.add(event)
    s.commit()
    s.refresh(event)
    return event


@app.get("/api/v1/tracking/{trip_id}")
def tracking_history(
    trip_id: str, s: Session = Depends(db), user=Depends(current_user)
):
    if not tracking_authorized(s, s.get(Trip, trip_id), user):
        raise HTTPException(403, "Consent or access missing")
    purged = purge_tracking_events(s, trip_id)
    events = list(
        s.scalars(
            select(TrackingEvent)
            .where(TrackingEvent.trip_id == trip_id)
            .order_by(TrackingEvent.recorded_at.desc())
            .limit(100)
        )
    )
    for event in events:
        s.expunge(event)
    if purged:
        s.commit()
    return events


def snapshot(token, trip_id):
    with SessionLocal() as s:
        user = current_user(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), s
        )
        events = tracking_history(trip_id, s, user)
        now = datetime.now(timezone.utc)
        return [
            {
                "latitude": e.latitude,
                "longitude": e.longitude,
                "recorded_at": utc(e.recorded_at).isoformat(),
                "simulated": e.simulated,
                "stale": (now - utc(e.recorded_at)).total_seconds() > 300,
                "age_seconds": max(0, int((now - utc(e.recorded_at)).total_seconds())),
            }
            for e in events
        ]


@app.websocket("/ws/tracking/{trip_id}")
async def tracking_socket(websocket: WebSocket, trip_id: str):
    await websocket.accept()
    try:
        token = await asyncio.wait_for(websocket.receive_text(), 5)
        while True:
            events = await run_in_threadpool(snapshot, token, trip_id)
            await websocket.send_json(
                {"events": events, "latest": events[0] if events else None}
            )
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), 3)
                if msg.strip().lower() == "ping":
                    await websocket.send_json({"type": "pong"})
                elif msg.strip().lower() == "refresh":
                    continue
                else:
                    await websocket.close(code=1008)
                    return
            except asyncio.TimeoutError:
                pass
    except WebSocketDisconnect:
        return
    except (HTTPException, asyncio.TimeoutError):
        await websocket.close(code=1008)


@app.post("/api/v1/documents", status_code=201)
async def upload_document(
    file: UploadFile = File(...), s: Session = Depends(db), user=Depends(current_user)
):
    allowed = {"application/pdf", "image/png", "image/jpeg"}
    max_size = 5 * 1024 * 1024
    if file.content_type not in allowed:
        raise HTTPException(415, "Only PDF, PNG and JPEG documents are allowed")
    data = await file.read(max_size + 1)
    if len(data) > max_size:
        raise HTTPException(413, "File exceeds 5 MB limit")
    if not data.startswith(
        {
            "application/pdf": b"%PDF-",
            "image/png": bytes.fromhex("89504e470d0a1a0a"),
            "image/jpeg": bytes.fromhex("ffd8ff"),
        }[file.content_type]
    ):
        raise HTTPException(415, "File signature mismatch")
    folder = ROOT / "storage" / "documents"
    folder.mkdir(parents=True, exist_ok=True)
    safe = str(uuid4())
    target = folder / safe
    target.write_bytes(data)
    import hashlib

    digest = hashlib.sha256(data).hexdigest()
    d = Document(
        owner_id=user.id,
        filename=re.sub(r"[^a-zA-Z0-9._-]", "_", file.filename or safe)[:200],
        content_type=file.content_type,
        size_bytes=len(data),
        sha256=digest,
        stored_path=str(target),
    )
    s.add(d)
    s.flush()
    s.add(AuditLog(user_id=user.id, action="document_uploaded", resource=d.id))
    s.commit()
    s.refresh(d)
    return {
        "id": d.id,
        "filename": d.filename,
        "size_bytes": d.size_bytes,
        "sha256": d.sha256,
        "verification_status": d.verification_status,
    }


@app.post("/api/v1/invoices", status_code=201)
def create_invoice(
    x: InvoiceIn,
    s: Session = Depends(db),
    user=Depends(require_roles("truck_owner", "fleet_manager", "admin")),
):
    b = s.get(Booking, x.booking_id)
    if not b:
        raise HTTPException(404, "Booking not found")
    trip_obj = s.get(Trip, b.trip_id)
    sh = s.get(Shipment, b.shipment_id)
    if not trip_obj or not sh or not trip_accessible(trip_obj, user, s):
        raise HTTPException(403, "Booking access denied")
    if b.status not in ("delivered", "completed"):
        raise HTTPException(409, "Invoice requires delivered or completed booking")
    if s.scalar(select(Invoice).where(Invoice.booking_id == b.id)):
        raise HTTPException(409, "Invoice already issued for this booking")
    base = float(sh.price_inr)
    taxable = base + x.tolls_inr + x.detention_inr + x.loading_inr
    gst_inr = round(taxable * (x.gst_rate_pct / 100.0), 2)
    tds_inr = round(base * (x.tds_rate_pct / 100.0), 2)
    total_payable = round(taxable + gst_inr, 2)
    net_payout = round(taxable - x.platform_fee_inr - tds_inr, 2)
    owner = s.get(User, trip_obj.owner_id)
    inv_no = (
        f"INV-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{str(uuid4())[:6].upper()}"
    )
    inv = Invoice(
        booking_id=b.id,
        trip_id=trip_obj.id,
        shipper_id=sh.shipper_id,
        carrier_id=trip_obj.owner_id,
        organization_id=owner.organization_id if owner else None,
        invoice_number=inv_no,
        base_freight_inr=round(base, 2),
        tolls_inr=round(x.tolls_inr, 2),
        detention_inr=round(x.detention_inr, 2),
        loading_inr=round(x.loading_inr, 2),
        gst_rate_pct=x.gst_rate_pct,
        gst_inr=gst_inr,
        platform_fee_inr=round(x.platform_fee_inr, 2),
        tds_inr=tds_inr,
        total_payable_inr=total_payable,
        net_carrier_payout_inr=net_payout,
        status="issued",
    )
    s.add(inv)
    s.flush()
    s.add(AuditLog(user_id=user.id, action="invoice_issued", resource=inv.id))
    s.add(
        Notification(
            user_id=sh.shipper_id,
            title="Freight invoice issued",
            message=f"Invoice {inv_no} issued for {sh.title} (₹{total_payable:,.2f})",
        )
    )
    s.commit()
    s.refresh(inv)
    return inv


@app.get("/api/v1/invoices")
def list_invoices(s: Session = Depends(db), user: User = Depends(current_user)):
    query = select(Invoice)
    if user.role == "shipper":
        query = query.where(Invoice.shipper_id == user.id)
    elif user.role != "admin":
        owners = same_org_owner_ids(s, user)
        if owners is not None:
            query = query.where(Invoice.carrier_id.in_(owners))
    return list(s.scalars(query.order_by(Invoice.issued_at.desc())))


@app.patch("/api/v1/invoices/{invoice_id}/status")
def update_invoice_status(
    invoice_id: str,
    x: InvoiceStatusIn,
    s: Session = Depends(db),
    user: User = Depends(current_user),
):
    inv = s.get(Invoice, invoice_id, with_for_update=True)
    if not inv:
        raise HTTPException(404, "Invoice not found")
    if user.role != "admin" and user.id not in (inv.shipper_id, inv.carrier_id):
        raise HTTPException(403, "Invoice access denied")
    if x.status not in ("paid", "disputed"):
        raise HTTPException(422, "Unsupported invoice transition")
    if inv.status != "issued":
        raise HTTPException(409, "Only issued invoices can transition")
    if x.status == "paid" and user.role != "admin" and user.id != inv.shipper_id:
        raise HTTPException(403, "Shipper or administrator confirmation required to mark paid")
    inv.status = x.status
    if x.status == "paid":
        inv.paid_at = datetime.now(timezone.utc).replace(tzinfo=None)
    s.add(AuditLog(user_id=user.id, action=f"invoice_{x.status}", resource=inv.id))
    s.commit()
    s.refresh(inv)
    return inv


@app.get("/api/v1/documents")
def documents(s: Session = Depends(db), user=Depends(current_user)):
    query = (
        select(Document)
        if user.role == "admin"
        else select(Document).where(Document.owner_id == user.id)
    )
    return [
        {
            "id": d.id,
            "filename": d.filename,
            "content_type": d.content_type,
            "size_bytes": d.size_bytes,
            "verification_status": d.verification_status,
        }
        for d in s.scalars(query)
    ]


@app.get("/api/v1/documents/{document_id}")
def download_document(
    document_id: str, s: Session = Depends(db), user=Depends(current_user)
):
    d = s.get(Document, document_id)
    if not d or user.role != "admin" and d.owner_id != user.id:
        raise HTTPException(404, "Document not found")
    target = Path(d.stored_path).resolve()
    storage = (ROOT / "storage" / "documents").resolve()
    if storage not in target.parents or not target.exists():
        raise HTTPException(404, "Document file is unavailable")
    return FileResponse(target, media_type=d.content_type, filename=d.filename)


class VerificationIn(Input):
    verification_status: str


@app.patch("/api/v1/documents/{document_id}/verification")
def verify_document(
    document_id: str,
    x: VerificationIn,
    s: Session = Depends(db),
    user=Depends(require_roles("admin")),
):
    if x.verification_status not in ("pending", "verified", "rejected"):
        raise HTTPException(422, "Unsupported verification status")
    d = s.get(Document, document_id)
    if not d:
        raise HTTPException(404, "Document not found")
    d.verification_status = x.verification_status
    s.add(
        AuditLog(user_id=user.id, action="document_verification_changed", resource=d.id)
    )
    s.commit()
    return {"id": d.id, "verification_status": d.verification_status}


@app.get("/api/v1/admin/audit-logs")
def audit_logs(s: Session = Depends(db), user=Depends(require_roles("admin"))):
    return list(
        s.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(200))
    )


class FraudDecisionIn(Input):
    decision: str = Field(min_length=2, max_length=40)
    notes: str = Field(default="", max_length=500)


@app.post("/api/v1/admin/fraud-alerts/{resource_id}/review")
def review_fraud(
    resource_id: str,
    x: FraudDecisionIn,
    s: Session = Depends(db),
    user=Depends(require_roles("admin")),
):
    shipment = s.get(Shipment, resource_id)
    if not shipment or (
        500 <= shipment.price_inr <= 100000 and shipment.weight_tonnes <= 50
    ):
        raise HTTPException(404, "Flag not found")
    if x.decision not in ("dismissed", "escalated", "resolved"):
        raise HTTPException(422, "Unsupported review decision")
    s.add(
        AuditLog(
            user_id=user.id, action=f"fraud_alert_{x.decision}", resource=resource_id
        )
    )
    s.commit()
    return {
        "resource_id": resource_id,
        "decision": x.decision,
        "notes": x.notes,
        "automated_decision": False,
    }


@app.get("/api/v1/locales")
def locales():
    return {
        "supported": ["en", "te", "hi"],
        "active": "en",
        "voice_supported": "browser-dependent",
        "confirmation_required": True,
    }


def seed():
    with SessionLocal() as maintenance:
        for key in maintenance.scalars(select(TrackingEvent.trip_id).distinct()).all():
            purge_tracking_events(maintenance, key)
        maintenance.commit()
    if not ENABLE_DEMO_DATA:
        return
    with SessionLocal() as s:
        if engine.dialect.name == "postgresql":
            s.execute(text("SELECT pg_advisory_xact_lock(495121)"))
        if s.scalar(select(User)):
            # Only adopt accounts from the original local demo bootstrap.
            legacy = list(
                s.scalars(
                    select(User).where(
                        User.email.in_(
                            ("owner@returnload.local", "shipper@returnload.local")
                        ),
                        User.password == "demo123",
                    )
                )
            )
            for account in legacy:
                account.password = hash_password("demo123")
            if len(legacy) == 2 and not s.scalar(
                select(User.id).where(User.email == "admin@returnload.local")
            ):
                s.add(
                    User(
                        name="Demo Administrator",
                        email="admin@returnload.local",
                        password=hash_password("demo123"),
                        role="admin",
                    )
                )
            s.flush()
            corridor_demo(s)
            s.commit()
            return
        owner = User(
            name="Demo Transport",
            email="owner@returnload.local",
            password=hash_password("demo123"),
            role="truck_owner",
        )
        shipper = User(
            name="Demo Shipper",
            email="shipper@returnload.local",
            password=hash_password("demo123"),
            role="shipper",
        )
        admin = User(
            name="Demo Administrator",
            email="admin@returnload.local",
            password=hash_password("demo123"),
            role="admin",
        )
        s.add_all([owner, shipper, admin])
        s.flush()
        v = Vehicle(
            owner_id=owner.id,
            name="RL-AP-01",
            vehicle_type="container_truck",
            capacity_tonnes=10,
            capacity_m3=35,
            mileage_kmpl=4,
        )
        s.add(v)
        s.flush()
        t = Trip(
            owner_id=owner.id,
            vehicle_id=v.id,
            origin="Vijayawada",
            destination="Hyderabad",
            origin_lat=16.5062,
            origin_lon=80.648,
            destination_lat=17.385,
            destination_lon=78.4867,
            departure_at=datetime.now(timezone.utc) + timedelta(days=1),
            max_detour_km=120,
        )
        s.add(t)
        for title, w, vol, pick, dl, price in [
            ("Industrial parts", 4, 12, "Vijayawada", "Hyderabad", 7500),
            ("Packaged foods", 3, 10, "Suryapet", "Hyderabad", 5000),
            ("Textile cartons", 2, 8, "Nandigama", "Hyderabad", 3500),
            ("Oversized machinery", 5, 20, "Vijayawada", "Chennai", 11000),
        ]:
            a = CITY[pick]
            b = CITY[dl]
            s.add(
                Shipment(
                    shipper_id=shipper.id,
                    title=title,
                    cargo_type="general",
                    weight_tonnes=w,
                    volume_m3=vol,
                    pickup_city=pick,
                    delivery_city=dl,
                    pickup_lat=a[0],
                    pickup_lon=a[1],
                    delivery_lat=b[0],
                    delivery_lon=b[1],
                    pickup_by=datetime.now(timezone.utc) + timedelta(hours=32),
                    deliver_by=datetime.now(timezone.utc) + timedelta(days=3),
                    price_inr=price,
                )
            )
        s.commit()
        corridor_demo(s)


def corridor_demo(s):
    owner = s.scalar(select(User).where(User.email == "owner@returnload.local"))
    if not owner or s.scalar(
        select(User).where(
            User.email.in_(("corridor@returnload.local", "foods@returnload.local"))
        )
    ):
        return
    second = User(
        name="Synthetic Deccan Freight",
        email="corridor@returnload.local",
        role="truck_owner",
        password=hash_password("demo123"),
    )
    business = User(
        name="Synthetic Cold Foods",
        email="foods@returnload.local",
        role="shipper",
        password=hash_password("demo123"),
    )
    s.add_all([second, business])
    s.flush()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for i, person in enumerate([owner, second]):
        v = Vehicle(
            owner_id=person.id,
            name=f"Demo Cold {i + 1}",
            vehicle_type="refrigerated",
            capacity_tonnes=8,
            capacity_m3=26,
            mileage_kmpl=3.8,
        )
        s.add(v)
        s.flush()
        t = Trip(
            owner_id=person.id,
            vehicle_id=v.id,
            origin="Vijayawada",
            destination="Hyderabad",
            origin_lat=16.5062,
            origin_lon=80.648,
            destination_lat=17.385,
            destination_lon=78.4867,
            departure_at=now + timedelta(hours=26 + i),
            max_detour_km=85,
        )
        s.add(t)
        s.flush()
    for i, (name, state) in enumerate(
        [
            ("Chilled produce", "available"),
            ("Missed pickup", "available"),
            ("Dairy crates", "reserved"),
            ("Withdrawn order", "cancelled"),
            ("Bakery supplies", "available"),
        ]
    ):
        sh = Shipment(
            shipper_id=business.id,
            title=name,
            cargo_type="cold_chain" if i < 4 else "general",
            weight_tonnes=2,
            volume_m3=6,
            pickup_city="Vijayawada",
            delivery_city="Hyderabad",
            pickup_lat=16.5062,
            pickup_lon=80.648,
            delivery_lat=17.385,
            delivery_lon=78.4867,
            pickup_by=now + timedelta(hours=1 if i == 1 else 36 + i),
            deliver_by=now + timedelta(hours=48 + i),
            price_inr=4500 + i * 500,
            status=state,
        )
        s.add(sh)
        s.flush()
        if i == 2:
            s.add(Booking(trip_id=t.id, shipment_id=sh.id, status="confirmed"))
            s.add(
                TrackingConsent(trip_id=t.id, driver_id=second.id, granted_by=second.id)
            )
            s.add(
                TrackingEvent(
                    trip_id=t.id,
                    user_id=second.id,
                    latitude=16.5062,
                    longitude=80.648,
                    simulated=True,
                )
            )
    s.commit()
