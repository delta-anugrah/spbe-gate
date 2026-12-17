"""The bus topics (SPEC-EDGE §2) and their payloads, under lane/{lane}/."""

import uuid
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from spbe_edge.bus import Topic
from spbe_edge.ids import uuid7


class _Payload(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")  # every subscriber gets the same object


class _Event(_Payload):
    event_id: uuid.UUID = Field(default_factory=uuid7)  # idempotent at sync
    ts: AwareDatetime


class RfidRead(_Event):
    epc: str
    antenna: int
    rssi: float  # dBm


class LoopState(_Event):
    state: Literal["occupied", "clear"]
    unknown: bool = False  # occupied only because the IO module cannot be read: no vehicle seen


class AnprRead(_Event):
    plate: str
    conf: float
    raw_text: str
    frame_ref: str | None = None
    attempt_id: uuid.UUID | None = None  # the pass it was read for; None from an on-camera ANPR


class FaceRequest(_Payload):
    visit_attempt_id: uuid.UUID
    candidates: list[uuid.UUID]  # crew ids
    timeout_s: float


class FaceResult(_Event):
    attempt_id: uuid.UUID  # the request's visit_attempt_id
    reason: str  # MATCH | NO_MATCH | NOT_LIVE | NO_FACE | TIMEOUT | NO_CANDIDATES
    crew_id: uuid.UUID | None
    score: float
    live_score: float


Barriers = Literal["both", "left", "right"]  # which of a lane's barriers; barrier_rules' values


class BarrierCmd(_Payload):
    event_id: uuid.UUID = Field(default_factory=uuid7)
    action: Literal["open", "close"]
    reason: str
    which: Barriers = "both"  # open and close; a one-barrier lane moves its only one


def chosen_coils(coils: list[int], which: Barriers) -> list[int]:
    """The coils to pulse: a one-barrier lane always its only coil; else left, right or both."""
    if len(coils) == 1 or which == "both":
        return coils
    return [coils[0] if which == "left" else coils[1]]


class BarrierState(_Payload):
    ts: AwareDatetime
    state: Literal["open", "closed", "fault"]


class Alert(_Event):
    code: str  # BARRIER_CLOSE_BLOCKED, a HOLD code, ...; the tablet words it
    message: str
    severity: Literal["info", "warning", "critical"]


class LaneVehicle(_Payload):
    id: uuid.UUID
    plate: str
    type: str


class LaneDocument(_Payload):
    type: str
    number: str
    qty: float
    uom: str


class LaneCrew(_Payload):
    code: str
    name: str


class LaneInside(_Payload):
    """Lane IN: a tag read of a vehicle whose visit is still open, so no pass starts."""

    visit_id: uuid.UUID
    plate: str
    gate_in_at: AwareDatetime


class LaneWaiting(_Payload):
    """A vehicle read at this lane while the other lane of the same barriers has one going
    through: it waits, and its pass starts once the gate is free."""

    epc: str | None  # its tag; None: a truck photo the gate keeper took
    plate: str | None  # the known vehicle's plate, or the one photographed
    since: AwareDatetime


class LaneFace(_Payload):
    reason: str
    score: float
    live: float


class LaneVoice(_Payload):
    """A voice clip the lane emitted; the tablet plays each `attempt_id:seq` once."""

    seq: int  # increasing per lane, across edge restarts too (at least Unix ms), never reused
    clip: str  # rfid_valid, plat_tidak_terbaca, ... (spbe_edge/assets/suara/<clip>.wav)
    attempt_id: uuid.UUID | None  # the pass it is about


AudioOutput = Literal["tablet", "gate", "both"]


class LaneStep(_Payload):
    """A row of the visit checklist (orchestrator/checklist.py)."""

    key: str  # identity, document, face, checklist, facility, visit, bast, verify, count, gi, ...
    mark: Literal["ok", "manual", "wait", "fail", "override"]
    by: str | None = None  # "CODE Nama": who typed it, recorded it or allowed it


class LaneSnapshot(_Payload):
    """A lane as the tablet shows it (SPEC-EDGE §4.4); GET /api/lanes/{lane} answers the same."""

    lane: str
    direction: str  # IN | OUT
    state: str
    since: AwareDatetime | None
    attempt_id: uuid.UUID | None
    flow: str | None  # RECEIVING (skid tank) | DISPATCH (agent truck)
    vehicle: LaneVehicle | None
    rfid_epc: str | None
    plate: str | None  # read by the ANPR or typed
    document: LaneDocument | None
    crew: LaneCrew | None
    face: LaneFace | None
    hold: str | None
    can_allow: bool  # the HOLD can be allowed (not for an unknown vehicle)
    plate_reread: bool = False  # "Baca plat lagi": POST /lanes/{lane}/reread-plate is taken
    face_rescan: bool = False  # "Scan ulang Face ID": POST /lanes/{lane}/retry-face is taken
    flags: list[str]
    barrier: str  # open | closed | fault: as last commanded, or as the IO driver reports it
    visit_id: uuid.UUID | None  # lane OUT: the open visit found for the vehicle
    inside: LaneInside | None = None  # lane IN, idle: a tag of a vehicle still recorded inside
    # the optional checks this attempt runs (gate_settings): the tablet hides the steps left out
    doc_check: bool = True
    cargo_check: bool = True  # the checklist asks the seal / cylinders too (LO qty 0: no)
    exit_check: bool = True
    exit_plate_check: bool = True  # lane OUT reads the plate too; off: the tag alone (no plate row)
    kir_check: bool = True  # an expired KIR holds the vehicle
    voice: list[LaneVoice] = []  # the last VOICE_KEPT clips, oldest first
    voice_epoch: str  # uuid4 hex per edge process, all lanes; changed: the tablet resets its seq
    audio_output: AudioOutput = "tablet"  # where they play (Setelan Gate)
    sop: bool = False  # an SOP-OPS-002 switch is on: the tablet shows the checklist
    manager_hold: bool = False  # only the Manager SPBE answers a HOLD, with its PIN
    facility_ready: bool = True  # the Manager's facility switch
    checklist: list[LaneStep] = []  # the vehicle's steps, in process order; idle: none
    loop_sensor: bool = False  # an IO module's loop input ends a pass; none: the tablet does
    waiting: LaneWaiting | None = None  # idle: a vehicle here waits for the shared gate to free
    loop_missed: bool = False  # barrier open pass_wait_s, no vehicle reached the loop yet


RFID = Topic("rfid", RfidRead)
LOOP = Topic("loop", LoopState)
ANPR = Topic("anpr", AnprRead)
FACE = Topic("face", FaceResult)
FACE_REQUEST = Topic("face/request", FaceRequest)
BARRIER_CMD = Topic("barrier/cmd", BarrierCmd)
BARRIER_STATE = Topic("barrier/state", BarrierState)
STATE = Topic("state", LaneSnapshot, retained=True)
ALERT = Topic("alert", Alert)
