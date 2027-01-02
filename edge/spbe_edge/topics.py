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
    rssi: float | None  # dBm; None: the reader sends none (electron_tcp)
    strength: int  # 0..100 (devices/base.py TagRead)


class LoopState(_Event):
    state: Literal["occupied", "clear"]


class AnprRead(_Event):
    plate: str
    conf: float
    raw_text: str
    frame_ref: str | None = None
    attempt_id: uuid.UUID | None = None  # the pass it was read for; None from an on-camera ANPR


class AnprPending(_Payload):
    """Claude is reading a pass's plate (vision/anpr/claude.py): the tablet says to wait."""

    attempt_id: uuid.UUID
    pending: bool


class AnprTry(_Event):
    """One picture a pass's plate read looked at, plate or not: the Developer's list only."""

    attempt_id: uuid.UUID
    n: int  # its photo's number (evidence.py try_path)
    by: Literal["local", "claude"]
    plate: str | None  # None: no plate in what it read
    text: str  # what the OCR or Claude read, as it came
    kept: bool  # a frame from before the tag


class FaceRequest(_Payload):
    visit_attempt_id: uuid.UUID
    candidates: list[uuid.UUID]  # crew ids: who may drive the truck
    timeout_s: float


class FaceResult(_Event):
    attempt_id: uuid.UUID  # the request's visit_attempt_id
    reason: str  # MATCH | NO_MATCH | NOT_LIVE | NO_FACE | TIMEOUT | NO_CANDIDATES
    crew_id: uuid.UUID | None
    score: float
    live_score: float
    hint: str | None = None  # why frames did not count: TOO_SMALL|YAW|DARK|BRIGHT|BLUR|NO_FACE
    outsider: bool = False  # crew_id is a registered crew that may not drive the truck


Barriers = Literal["both", "left", "right"]  # which of a lane's barriers; barrier_rules' values


class BarrierCmd(_Payload):
    event_id: uuid.UUID = Field(default_factory=uuid7)
    action: Literal["open", "close", "stop"]  # stop: the pass ended, give up a raise being retried
    reason: str
    which: Barriers = "both"  # open and close; a one-barrier lane moves its only one


def chosen_coils(coils: list[int], which: Barriers) -> list[int]:
    """The coils to pulse: a one-barrier lane always its only coil; else left, right or both."""
    if len(coils) == 1 or which == "both":
        return list(dict.fromkeys(coils))  # a shared lowering relay ([3, 3]) pulses once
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


class LaneTypedDocument(_Payload):
    """A typed SPA / LO number that failed the check (`code`: DOC_*); never the visit's document."""

    type: str
    number: str
    code: str


class LaneCrew(_Payload):
    code: str
    name: str


class LaneInside(_Payload):
    """Lane IN: a tag read of a vehicle whose visit is still open, so no pass starts."""

    visit_id: uuid.UUID
    plate: str
    gate_in_at: AwareDatetime


class LaneTagRest(_Payload):
    """Idle: a tag not taken because its truck passed this gate less than TAG_REST ago."""

    plate: str | None  # None: an unregistered tag
    left_s: int  # until it is taken again


class LaneTagChoice(_Payload):
    """HOLD TAG_CHOICE: a truck whose tag was read, for the gate keeper to pick."""

    vehicle_id: uuid.UUID
    plate: str
    type: str
    strength: int  # 0..100, its strongest read


class LaneFace(_Payload):
    reason: str
    score: float
    live: float
    hint: str | None = None  # FaceResult.hint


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
    """A lane as the tablet shows it (SPEC-EDGE §4.4); GET /api/v1/lanes/{lane} answers the same."""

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
    typed_document: LaneTypedDocument | None = None  # shown while `document` is empty
    crew: LaneCrew | None
    face: LaneFace | None
    hold: str | None
    can_allow: bool  # the HOLD can be allowed (not for an unknown vehicle)
    plate_reread: bool = False  # "Baca plat lagi": POST /lanes/{lane}/reread-plate is taken
    plate_reading: bool = False  # Claude reads this pass's plate; the name keeps it off the tablet
    # who read `plate`; RFID: the tag's vehicle, camera missed (plate_from_rfid); None: typed/none
    plate_source: Literal["local", "backup", "RFID"] | None = None  # backup: Claude, unnamed
    # lane IN, "Plat dari RFID": a registered tag gives the plate, so no word about the plate camera
    plate_by_tag: bool = False
    face_rescan: bool = False  # "Scan ulang Face ID": POST /lanes/{lane}/retry-face is taken
    flags: list[str]
    barrier: str  # open | closed | fault | unknown (not moved since the edge started)
    barrier_up: bool = False  # lowering relays, not known closed, and no pass has it raised
    visit_id: uuid.UUID | None  # lane OUT: the open visit found for the vehicle
    inside: LaneInside | None = None  # lane IN, idle: a tag of a vehicle still recorded inside
    # lane IN: its truck can move to lane OUT (POST to-exit); likely: OUT's antenna read it first
    to_exit: Literal["possible", "likely"] | None = None
    portal_busy: bool = False  # idle: a tag read while the portal's other lane has a truck
    unknown_tag: str | None = None  # idle: an unregistered tag's EPC, which starts nothing
    tag_rest: LaneTagRest | None = None
    tag_choices: list[LaneTagChoice] = []  # HOLD TAG_CHOICE: the trucks read, strongest first
    tailgate: str | None = None  # the plate of a truck that may have followed through (TAILGATE)
    # the optional checks this attempt runs (gate_settings): the tablet hides the steps left out
    doc_check: bool = True
    cargo_check: bool = True  # the checklist asks the seal / cylinders too (LO qty 0: no)
    exit_check: bool = True
    exit_plate_check: bool = True  # lane OUT reads the plate too; off: the tag alone (no plate row)
    kir_check: bool = True  # an expired KIR holds the vehicle
    voice: list[LaneVoice] = []  # the last VOICE_KEPT clips, oldest first
    voice_epoch: str  # uuid4 hex per edge process, all lanes; changed: the tablet resets its seq
    audio_output: AudioOutput = "tablet"  # where they play (Setelan Gate)
    voice_speed: int = 85  # the tablet's playback speed in percent (Setelan Gate, migration 0023)
    sop: bool = False  # an SOP-OPS-002 switch is on: the tablet shows the checklist
    manager_hold: bool = False  # not offered since migration 0022: the gate keeper answers a HOLD
    facility_ready: bool = True  # the Manager's facility switch
    checklist: list[LaneStep] = []  # the vehicle's steps, in process order; idle: none
    loop_sensor: bool = False  # an IO module's loop input ends a pass; none: the tablet does
    loop_lost: bool = False  # unreadable, or lost during this pass: the tablet ends it
    loop_short: bool = False  # PASSING: occupied too briefly for a truck: the tablet may end it
    # MANUAL (migration 0037): an idle lane takes a tag or the loop only in the "Mulai scan" window
    mode: Literal["AUTO", "MANUAL"] = "AUTO"
    scan_left_s: int | None = None  # the open "Mulai scan" window's seconds left; None: closed


RFID = Topic("rfid", RfidRead)
LOOP = Topic("loop", LoopState)
ANPR = Topic("anpr", AnprRead)
ANPR_PENDING = Topic("anpr/pending", AnprPending)
ANPR_TRY = Topic("anpr/try", AnprTry)
FACE = Topic("face", FaceResult)
FACE_REQUEST = Topic("face/request", FaceRequest)
BARRIER_CMD = Topic("barrier/cmd", BarrierCmd)
BARRIER_STATE = Topic("barrier/state", BarrierState)
STATE = Topic("state", LaneSnapshot, retained=True)
ALERT = Topic("alert", Alert)
