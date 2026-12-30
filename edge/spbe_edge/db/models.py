"""Edge schema (SPEC-DATA): UUIDv7 ids, timestamptz (UTC), soft delete by deleted_at, enums as
text + CHECK. Master data and documents come from central; attempts, visits, events, checklists
and transactions are born here and go up through the outbox."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    ARRAY,
    REAL,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    MetaData,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from spbe_edge.ids import uuid7
from spbe_edge.text import REASON_MIN


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {
        datetime: DateTime(timezone=True),
        Decimal: Numeric(14, 3),
        str: Text,
        bytes: LargeBinary,
        dict[str, Any]: JSONB,
        list[dict[str, Any]]: JSONB,
        list[str]: ARRAY(Text),
    }


def one_of(column: str, *values: str) -> CheckConstraint:
    return CheckConstraint(f"{column} IN ({', '.join(repr(v) for v in values)})", name=column)


def fk(target: str) -> Any:
    return mapped_column(ForeignKey(f"{target}.id"))


EMPTY = text("'{}'")


class Entity(Base):
    __abstract__ = True

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
    deleted_at: Mapped[datetime | None]


# --- master data (central -> edge) -----------------------------------------------------------


class Site(Entity):
    __tablename__ = "sites"

    code: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    region: Mapped[str | None]
    timezone: Mapped[str]


class Lane(Entity):
    __tablename__ = "lanes"
    __table_args__ = (
        UniqueConstraint("site_id", "code"),
        one_of("direction", "IN", "OUT"),
        one_of("purpose", "RECEIVING", "DISPATCH", "MIXED"),
    )

    site_id: Mapped[uuid.UUID] = fk("sites")
    code: Mapped[str]
    direction: Mapped[str]
    purpose: Mapped[str]


class Company(Entity):
    __tablename__ = "companies"
    __table_args__ = (one_of("kind", "TRANSPORTER", "AGENT"),)

    code: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    kind: Mapped[str]


class Vehicle(Entity):
    __tablename__ = "vehicles"
    __table_args__ = (
        one_of("type", "SKID_TANK", "AGENT_TRUCK", "OWNER"),  # OWNER: migration 0016
        one_of("status", "ACTIVE", "BLOCKED"),
    )

    plate_display: Mapped[str]
    plate_key: Mapped[str] = mapped_column(unique=True)  # no spaces: "B9123KXA"
    type: Mapped[str]
    company_id: Mapped[uuid.UUID] = fk("companies")
    capacity_kg: Mapped[Decimal | None]
    capacity_cylinders: Mapped[int | None]
    kir_valid_until: Mapped[date | None]
    status: Mapped[str] = mapped_column(server_default="ACTIVE")


class RfidTag(Entity):
    __tablename__ = "rfid_tags"
    __table_args__ = (
        one_of("status", "ACTIVE", "LOST", "REVOKED"),
        one_of("side", "SOPIR", "KENEK"),  # migration 0034
    )

    epc: Mapped[str] = mapped_column(unique=True)
    vehicle_id: Mapped[uuid.UUID] = fk("vehicles")
    status: Mapped[str] = mapped_column(server_default="ACTIVE")
    issued_at: Mapped[datetime | None]
    cloud_confirmed_at: Mapped[datetime | None]  # the cloud accepted it (daftar_tag or the pull)
    side: Mapped[str | None]  # SOPIR or KENEK, from the truck itself; NULL: not set yet


class Crew(Entity):
    __tablename__ = "crews"
    __table_args__ = (one_of("role", "AMT", "DRIVER"), one_of("status", "ACTIVE", "INACTIVE"))

    code: Mapped[str] = mapped_column(unique=True)  # e.g. AMT-001
    name: Mapped[str]
    role: Mapped[str]
    company_id: Mapped[uuid.UUID] = fk("companies")
    license_no: Mapped[str | None]
    license_valid_until: Mapped[date | None]
    status: Mapped[str] = mapped_column(server_default="ACTIVE")
    consent_at: Mapped[datetime | None]  # biometric consent (UU 27/2022 PDP)


class CrewVehicleLink(Entity):
    __tablename__ = "crew_vehicle_links"
    __table_args__ = (UniqueConstraint("crew_id", "vehicle_id"),)

    crew_id: Mapped[uuid.UUID] = fk("crews")
    vehicle_id: Mapped[uuid.UUID] = fk("vehicles")


class SiteCompanyLink(Entity):
    __tablename__ = "site_company_links"
    __table_args__ = (UniqueConstraint("site_id", "company_id"),)

    site_id: Mapped[uuid.UUID] = fk("sites")
    company_id: Mapped[uuid.UUID] = fk("companies")


class FaceTemplate(Entity):
    __tablename__ = "face_templates"

    crew_id: Mapped[uuid.UUID] = fk("crews")
    model_name: Mapped[str]  # e.g. sface-2021dec; templates of another embedder are ignored
    embedding_enc: Mapped[bytes]  # AES-256-GCM nonce || ciphertext || tag, crew id as AAD
    quality: Mapped[float | None]


class Role(Base):
    __tablename__ = "roles"

    code: Mapped[str] = mapped_column(primary_key=True)  # e.g. GATE_KEEPER
    name: Mapped[str]
    built_in: Mapped[bool]
    code_prefix: Mapped[str] = mapped_column(unique=True)  # staff code prefix, e.g. SPV
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RolePermission(Base):
    __tablename__ = "role_permissions"
    __table_args__ = (one_of("level", "VIEW", "EDIT"),)

    role: Mapped[str] = mapped_column(
        ForeignKey("roles.code", ondelete="CASCADE"), primary_key=True
    )
    feature: Mapped[str] = mapped_column(primary_key=True)
    level: Mapped[str]


class RoleAction(Base):
    """A write action of a feature a role may do (migration 0013); no row: only the level's rule."""

    __tablename__ = "role_actions"

    role: Mapped[str] = mapped_column(
        ForeignKey("roles.code", ondelete="CASCADE"), primary_key=True
    )
    feature: Mapped[str] = mapped_column(primary_key=True)
    action: Mapped[str] = mapped_column(primary_key=True)


class AuditAkses(Base):
    __tablename__ = "audit_akses"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    at: Mapped[datetime] = mapped_column(server_default=func.now())
    by: Mapped[uuid.UUID | None]
    action: Mapped[str]
    detail: Mapped[dict[str, Any]] = mapped_column(server_default=EMPTY)


VOICE_SWITCHES = (
    "voice_rfid",
    "voice_plate",
    "voice_doc",
    "voice_face",
    "voice_gate",
    "voice_apd",  # migration 0017
    "voice_facility",
    "voice_plate_spell",  # migration 0021, off by default
)
GATE_SWITCHES = (
    "doc_check",
    "cargo_check",
    "exit_check",
    "kir_check",
    "live_gate",
    "tag_check",
    "exit_plate_check",  # migration 0018
    *VOICE_SWITCHES,
)
# SOP-OPS-002 gate flow (migration 0016), all off until a Developer switches them on
SOP_SWITCHES = ("manager_hold", "facility_check", "crew_check", "sop_exit", "gi_cloud")
FACILITY_READY = "facility_ready"  # the Manager's facility switch: a gate_settings row, not a check
# lane IN goes by the tag, the camera ignored (migration 0028); on since 0036, not in full_flow
PLATE_FROM_RFID = "plate_from_rfid"
# the cloud's "Daftar dari tablet" for this SPBE, stored by the master inbox (0028): read-only here
TABLET_REGISTER = "tablet_register"
# record what the gate's sensors see (migration 0039): the recorder's, never the lanes'
EVENT_LOG = "event_log"
AUDIO_OUTPUTS = ("tablet", "gate", "both")
VOICE_SPEEDS = (75, 85, 100)  # percent, the tablet's clip playback speed (migration 0023)
VOICE_SPEED = 85


class GateSetting(Base):
    """A Developer's switch for an optional gate check; no row reads as off (migration 0006)."""

    __tablename__ = "gate_settings"
    __table_args__ = (
        one_of(
            "key",
            *GATE_SWITCHES,
            *SOP_SWITCHES,
            FACILITY_READY,
            PLATE_FROM_RFID,
            TABLET_REGISTER,
            EVENT_LOG,
        ),
    )

    key: Mapped[str] = mapped_column(primary_key=True)
    enabled: Mapped[bool]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_by: Mapped[uuid.UUID | None]


class BarrierRule(Base):
    """Which barriers of a two-barrier lane open for a vehicle type; no row reads as 'both'
    (migration 0014)."""

    __tablename__ = "barrier_rules"
    __table_args__ = (
        one_of("vehicle_type", "SKID_TANK", "AGENT_TRUCK"),
        one_of("barriers", "both", "left", "right"),
    )

    vehicle_type: Mapped[str] = mapped_column(primary_key=True)
    barriers: Mapped[str]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_by: Mapped[uuid.UUID | None]


class BarrierRelays(Base):
    """A lane's relay numbers as set on the Perangkat page, over config.yaml's (migration 0025)."""

    __tablename__ = "barrier_relays"

    lane_id: Mapped[str] = mapped_column(primary_key=True)
    barrier_coils: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger))
    close_coils: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_by: Mapped[uuid.UUID | None]


LANE_MODES = ("AUTO", "MANUAL")


class LaneMode(Base):
    """A lane's gate mode set on the Gate page (migration 0037); no row reads as AUTO. MANUAL: a
    tag or the loop starts a pass only in the window the gate keeper's "Mulai scan" opens."""

    __tablename__ = "lane_modes"
    __table_args__ = (one_of("mode", *LANE_MODES),)

    lane_id: Mapped[str] = mapped_column(primary_key=True)
    mode: Mapped[str]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_by: Mapped[uuid.UUID | None]


class AudioOutput(Base):
    """Where the gate's voice clips play, one row (id 1); no row reads as 'tablet'
    (migration 0015)."""

    __tablename__ = "audio_output"
    __table_args__ = (
        CheckConstraint("id = 1", name="one_row"),
        one_of("output", *AUDIO_OUTPUTS),
        CheckConstraint(f"speed IN ({', '.join(map(str, VOICE_SPEEDS))})", name="speed"),
    )

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, server_default=text("1"))
    output: Mapped[str] = mapped_column(server_default=text("'tablet'"))
    # the tablet's playback speed in percent (migration 0023); aplay plays at 100
    speed: Mapped[int] = mapped_column(SmallInteger, server_default=text(str(VOICE_SPEED)))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_by: Mapped[uuid.UUID | None]


class RfidReader(Entity):
    """A reader set on the Reader RFID page (migration 0010); the edge connects the enabled ones.
    power_dbm .. strength_window_s (migration 0035) are electron_tcp's settings."""

    __tablename__ = "rfid_readers"
    __table_args__ = (one_of("driver", "uhf_tcp", "electron_tcp", "sim"),)

    code: Mapped[str]
    name: Mapped[str]
    driver: Mapped[str]
    host: Mapped[str]
    port: Mapped[int]
    enabled: Mapped[bool] = mapped_column(server_default=text("true"))
    power_dbm: Mapped[int] = mapped_column(SmallInteger, server_default=text("30"))
    beep: Mapped[bool] = mapped_column(server_default=text("true"))
    freq_min_ch: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    freq_max_ch: Mapped[int] = mapped_column(SmallInteger, server_default=text("11"))
    scan_time: Mapped[int] = mapped_column(SmallInteger, server_default=text("3"))  # x100 ms
    strength_window_s: Mapped[float] = mapped_column(REAL, server_default=text("2.0"))
    updated_by: Mapped[uuid.UUID | None]


class RfidAntenna(Base):
    """An antenna of a reader and the lane it serves; no lane: a registration desk."""

    __tablename__ = "rfid_antennas"

    reader_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("rfid_readers.id", ondelete="CASCADE"), primary_key=True
    )
    antenna: Mapped[int] = mapped_column(primary_key=True)
    lane_id: Mapped[uuid.UUID | None] = fk("lanes")
    min_rssi: Mapped[float] = mapped_column(server_default=text("-65"))


class AnprCamera(Entity):
    """A lane's plate camera (CCTV, RTSP) set on the Kamera ANPR page (migration 0011)."""

    __tablename__ = "anpr_cameras"

    code: Mapped[str]
    name: Mapped[str]
    lane_id: Mapped[uuid.UUID] = fk("lanes")
    host: Mapped[str]
    port: Mapped[int] = mapped_column(server_default=text("554"))
    username: Mapped[str]
    password_enc: Mapped[bytes | None]  # devices/secrets.py, the row id as AAD
    channel: Mapped[int] = mapped_column(server_default=text("101"))
    enabled: Mapped[bool] = mapped_column(server_default=text("true"))
    recording: Mapped[bool] = mapped_column(server_default=text("true"))  # migration 0027
    read_area: Mapped[dict[str, Any] | None]  # migration 0029, vision/anpr/area.py
    brand: Mapped[str] = mapped_column(server_default=text("'hikvision'"))  # migration 0030
    updated_by: Mapped[uuid.UUID | None]


class User(Entity):
    __tablename__ = "users"

    code: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    role: Mapped[str] = mapped_column(ForeignKey("roles.code"))
    site_id: Mapped[uuid.UUID | None] = fk("sites")
    pin_hash: Mapped[str]  # argon2
    # unused since migration 0022 (two roles), kept empty; Alembic owns the column
    extra_roles: Mapped[list[str]] = mapped_column(server_default=EMPTY)

    @property
    def label(self) -> str:
        """Code and name, e.g. GK-001 Marco Abel: how a person is named wherever it is logged."""
        return f"{self.code} {self.name}"


# --- documents (ERP -> central -> edge) ------------------------------------------------------


class Document(Entity):
    __tablename__ = "documents"
    __table_args__ = (
        one_of("type", "SPA", "LO", "DO", "SPP", "BPPK"),
        one_of("source", "CLOUD", "GATE"),
        CheckConstraint(
            "source <> 'GATE' OR (reason IS NOT NULL AND "
            f"char_length(btrim(reason)) >= {REASON_MIN})",  # migration 0020
            name="gate_reason",
        ),
        # migration 0013: one live number per type + folded number, unless marked a conflict
        Index(
            "uq_documents_number_key",
            "number_key",
            unique=True,
            postgresql_where=text("NOT conflict AND deleted_at IS NULL AND status <> 'CANCELLED'"),
        ),
        one_of("uom", "KG", "CYL"),
        one_of("status", "OPEN", "IN_USE", "CONSUMED", "CANCELLED"),
        Index("ix_documents_lookup", "site_id", "type", "status", "valid_to"),
    )

    type: Mapped[str]
    number: Mapped[str]
    site_id: Mapped[uuid.UUID] = fk("sites")
    company_id: Mapped[uuid.UUID] = fk("companies")
    vehicle_id: Mapped[uuid.UUID | None] = fk("vehicles")
    qty: Mapped[Decimal]
    uom: Mapped[str]
    product: Mapped[str]  # e.g. LPG_3KG, LPG_BULK
    valid_from: Mapped[datetime]
    valid_to: Mapped[datetime]
    status: Mapped[str] = mapped_column(server_default="OPEN")
    erp_ref: Mapped[str | None]
    source: Mapped[str] = mapped_column(server_default="GATE")  # where the row was made
    created_by: Mapped[uuid.UUID | None]  # staff id
    created_by_name: Mapped[str | None]
    reason: Mapped[str | None]  # a GATE row needs one (why it was typed here)
    cloud_checked: Mapped[bool] = mapped_column(server_default=text("false"))
    conflict: Mapped[bool] = mapped_column(server_default=text("false"))
    # a BEFORE trigger sets it: type || ':' || the number upper-cased, trimmed, spaces folded
    number_key: Mapped[str]
    edited_by: Mapped[uuid.UUID | None]
    edited_by_name: Mapped[str | None]
    edit_reason: Mapped[str | None]
    edited_at: Mapped[datetime | None]
    # the outbox's edit_id; documents_key_trigger clears it on any update that does not set it
    edited_id: Mapped[uuid.UUID | None]


class DocumentEdit(Base):
    """The tablet history of a document edits (gate ones written here, cloud ones pulled)."""

    __tablename__ = "document_edits"
    __table_args__ = (
        one_of("origin", "CLOUD", "GATE"),
        Index("ix_document_edits_document_id", "document_id", "at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    document_id: Mapped[uuid.UUID] = fk("documents")
    at: Mapped[datetime] = mapped_column(server_default=func.now())
    by_staff: Mapped[uuid.UUID | None]
    by_name: Mapped[str]
    origin: Mapped[str]
    reason: Mapped[str]
    changes: Mapped[dict[str, Any]] = mapped_column(server_default=EMPTY)


# --- operations (edge -> central) ------------------------------------------------------------


class Attempt(Entity):
    __tablename__ = "attempts"
    __table_args__ = (one_of("outcome", "PASSED", "REJECTED", "ABANDONED"),)

    lane_id: Mapped[uuid.UUID] = fk("lanes")
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]
    outcome: Mapped[str | None]
    vehicle_id: Mapped[uuid.UUID | None] = fk("vehicles")
    flags: Mapped[list[str]] = mapped_column(server_default=EMPTY)


class Visit(Entity):
    __tablename__ = "visits"
    __table_args__ = (
        one_of("flow", "RECEIVING", "DISPATCH", "OWNER"),
        one_of("state", "IN_SITE", "COMPLETED", "CANCELLED"),
        CheckConstraint(
            "gi_state IS NULL OR gi_state IN ('PENDING', 'POSTED', 'QUEUED')", name="gi_state"
        ),
        Index("ix_visits_site_state", "site_id", "state"),
        Index("ix_visits_vehicle_state", "vehicle_id", "state"),
    )

    site_id: Mapped[uuid.UUID] = fk("sites")
    flow: Mapped[str]
    vehicle_id: Mapped[uuid.UUID] = fk("vehicles")
    crew_id: Mapped[uuid.UUID | None] = fk("crews")
    document_id: Mapped[uuid.UUID | None] = fk("documents")  # None only after an override
    in_attempt_id: Mapped[uuid.UUID] = fk("attempts")
    out_attempt_id: Mapped[uuid.UUID | None] = fk("attempts")
    gate_in_at: Mapped[datetime]
    gate_out_at: Mapped[datetime | None]
    state: Mapped[str]
    flags: Mapped[list[str]] = mapped_column(server_default=EMPTY)
    # SOP-OPS-002 gate out (migration 0016); *_by_name is "CODE Nama"
    bast_number: Mapped[str | None]
    bast_at: Mapped[datetime | None]  # unloading finished, as on the BAST
    bast_kg: Mapped[Decimal | None]
    bast_signers: Mapped[str | None]
    # paths under the web data dir (migration 0019); empty: the manual form or no BAST yet
    bast_photos: Mapped[list[str]] = mapped_column(server_default=EMPTY)
    bast_manual: Mapped[bool | None]
    bast_reason: Mapped[str | None]
    bast_by: Mapped[uuid.UUID | None]
    bast_by_name: Mapped[str | None]
    bast_recorded_at: Mapped[datetime | None]
    verified_by: Mapped[uuid.UUID | None]
    verified_by_name: Mapped[str | None]
    verified_at: Mapped[datetime | None]
    cylinders_out: Mapped[int | None]
    counted_by_name: Mapped[str | None]
    counted_at: Mapped[datetime | None]
    gi_number: Mapped[str | None]
    gi_state: Mapped[str | None]  # PENDING (cloud asked) | POSTED | QUEUED (manual)
    gi_by_name: Mapped[str | None]
    gi_at: Mapped[datetime | None]


class GateEvent(Entity):
    __tablename__ = "gate_events"
    __table_args__ = (
        one_of("type", "STATE_CHANGE", "RFID", "ANPR", "FACE", "BARRIER", "ALERT", "OVERRIDE"),
        Index("ix_gate_events_attempt_ts", "attempt_id", "ts"),
    )

    attempt_id: Mapped[uuid.UUID | None] = fk(
        "attempts"
    )  # None for device alerts outside an attempt
    visit_id: Mapped[uuid.UUID | None] = fk("visits")
    lane_id: Mapped[uuid.UUID] = fk("lanes")
    type: Mapped[str]
    payload: Mapped[dict[str, Any]]
    frame_ref: Mapped[str | None]
    ts: Mapped[datetime]


class Checklist(Entity):
    __tablename__ = "checklists"

    attempt_id: Mapped[uuid.UUID] = fk("attempts")
    user_id: Mapped[uuid.UUID | None] = fk("users")
    apd_ok: Mapped[bool]
    seal_ok: Mapped[bool | None]  # skid tank: the seals are intact
    qty_ok: Mapped[bool | None]  # agent truck: the cylinders brought match its LO
    notes: Mapped[str | None]
    photo_refs: Mapped[list[str]] = mapped_column(server_default=EMPTY)


class Override(Entity):
    __tablename__ = "overrides"
    __table_args__ = (one_of("action", "ALLOW", "REJECT"),)

    attempt_id: Mapped[uuid.UUID] = fk("attempts")
    user_id: Mapped[uuid.UUID | None] = fk("users")
    hold_code: Mapped[str]
    action: Mapped[str]
    reason: Mapped[str]
    photo_ref: Mapped[str | None]


class Nonconformity(Entity):
    """Ketidaksesuaian (migration 0016): one row per HOLD, the decision filled by its override."""

    __tablename__ = "nonconformities"
    __table_args__ = (
        one_of("gate", "IN", "OUT"),
        one_of("decision", "ALLOW", "REJECT"),
        Index("ix_nonconformities_attempt", "attempt_id", "created_at"),
    )

    attempt_id: Mapped[uuid.UUID] = fk("attempts")
    visit_id: Mapped[uuid.UUID | None] = fk("visits")
    lane_id: Mapped[uuid.UUID] = fk("lanes")
    gate: Mapped[str]
    vehicle_id: Mapped[uuid.UUID | None] = fk("vehicles")
    check_code: Mapped[str]
    reported_to: Mapped[str | None]
    decision: Mapped[str | None]
    decided_by: Mapped[uuid.UUID | None]
    decided_by_code: Mapped[str | None]
    decided_by_name: Mapped[str | None]
    decided_at: Mapped[datetime | None]
    reason: Mapped[str | None]


class UnloadingParam(Entity):
    __tablename__ = "unloading_params"
    __table_args__ = (one_of("phase", "START", "END"), one_of("source", "MANUAL", "ATG"))

    visit_id: Mapped[uuid.UUID] = fk("visits")
    phase: Mapped[str]
    level_pct: Mapped[float]
    pressure_kgcm2: Mapped[float]
    temp_c: Mapped[float]
    source: Mapped[str]
    user_id: Mapped[uuid.UUID | None] = fk("users")
    ts: Mapped[datetime]


class QcSampling(Entity):
    __tablename__ = "qc_samplings"

    visit_id: Mapped[uuid.UUID] = fk("visits")
    samples: Mapped[list[dict[str, Any]]]  # [{weight_kg, leak_ok}]
    agent_rep_name: Mapped[str]
    signature_ref: Mapped[str]
    user_id: Mapped[uuid.UUID | None] = fk("users")


class Transaction(Entity):
    __tablename__ = "transactions"
    __table_args__ = (one_of("kind", "GR", "GI"), one_of("uom", "KG", "CYL"))

    visit_id: Mapped[uuid.UUID] = fk("visits")
    kind: Mapped[str]
    document_id: Mapped[uuid.UUID | None] = fk("documents")
    qty: Mapped[Decimal]
    uom: Mapped[str]
    qty_document: Mapped[Decimal | None]
    variance: Mapped[Decimal | None]
    posted_to_erp_at: Mapped[datetime | None]
    erp_ref: Mapped[str | None]


class DeviceHeartbeat(Entity):
    __tablename__ = "device_heartbeats"

    lane_id: Mapped[uuid.UUID | None] = fk("lanes")
    device_id: Mapped[str]
    status: Mapped[str]
    ts: Mapped[datetime]


# --- edge only -------------------------------------------------------------------------------


class Outbox(Base):
    __tablename__ = "outbox"
    __table_args__ = (
        Index("ix_outbox_unsent", "seq", postgresql_where=text("sent_at IS NULL")),
        # migration 0008: only the five contract kinds may wait to be sent
        CheckConstraint(
            "sent_at IS NOT NULL OR kind IN "
            "('companies', 'vehicles', 'documents', 'visits', 'overrides')",
            name="unsent_kind",
        ),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    kind: Mapped[str]
    payload: Mapped[dict[str, Any]]
    # agen-lokasi takes unsent rows by seq (serah.py); DB triggers write them (migration 0003)
    seq: Mapped[int] = mapped_column(
        BigInteger, server_default=text("nextval('outbox_seq_seq'::regclass)"), unique=True
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    sent_at: Mapped[datetime | None]
    attempts: Mapped[int] = mapped_column(server_default="0")
    last_error: Mapped[str | None]


class GatePhoto(Base):
    """A gate CCTV photo of a pass until agen-lokasi hands it to the cloud (migration 0026)."""

    __tablename__ = "gate_photos"
    __table_args__ = (
        one_of("jenis", "masuk", "keluar"),
        Index("ix_gate_photos_unsent", "created_at", postgresql_where=text("sent_at IS NULL")),
    )

    photo_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    visit_id: Mapped[uuid.UUID]  # visits.id: the cloud's data.id of the visit
    jenis: Mapped[str]
    sha256: Mapped[str]
    path: Mapped[str]
    size: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    sent_at: Mapped[datetime | None]


class SiteEvent(Base):
    """Something the gate's sensors saw, beside the lanes, until the cloud has it (0039)."""

    __tablename__ = "site_events"
    __table_args__ = (
        Index("ix_site_events_unsent", "created_at", postgresql_where=text("sent_at IS NULL")),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    code: Mapped[str]
    at: Mapped[datetime]
    until: Mapped[datetime | None]
    lane: Mapped[str | None]
    attempt_id: Mapped[uuid.UUID | None]
    visit_id: Mapped[uuid.UUID | None]
    source_id: Mapped[str] = mapped_column(unique=True)  # what it was made from: once only
    data: Mapped[dict[str, Any]]
    revision: Mapped[int] = mapped_column(server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    sent_at: Mapped[datetime | None]
    result: Mapped[str | None]  # the cloud's answer


class EventPhoto(Base):
    """A photo of a gate event until agen-lokasi hands it to the cloud (migration 0039)."""

    __tablename__ = "event_photos"
    __table_args__ = (
        one_of("kind", "cctv", "plate"),
        Index("ix_event_photos_unsent", "created_at", postgresql_where=text("sent_at IS NULL")),
    )

    photo_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    event_id: Mapped[uuid.UUID]  # site_events.id
    kind: Mapped[str]
    sha256: Mapped[str]
    path: Mapped[str]
    size: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    sent_at: Mapped[datetime | None]


class SyncState(Base):
    __tablename__ = "sync_state"

    key: Mapped[str] = mapped_column(primary_key=True)  # docs_pulled_at; cursors: agen-lokasi
    value: Mapped[str]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
