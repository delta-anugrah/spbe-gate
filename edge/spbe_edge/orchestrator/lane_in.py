"""Lane IN (SPEC-EDGE §4.1): the gate's decision as a state machine with no I/O. The service feeds
it what the devices, the DB and the tablet report, and carries out the effects it returns: load
the documents, check the face, open the gate, close the attempt. Every change of state comes back
as a Transition, for gate_events (the logbook)."""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import ClassVar


class State(StrEnum):
    IDLE = "IDLE"
    IDENTIFYING = "IDENTIFYING"  # collecting the tag and the plate
    DOC_CHECK = "DOC_CHECK"  # waiting for the service's documents
    FACE_CHECK = "FACE_CHECK"  # waiting for the face check
    CHECKLIST = "CHECKLIST"  # waiting for the gate keeper (APD, seal / cylinders)
    OPENING = "OPENING"  # waiting for the service to record the visit and open the gate
    PASSING = "PASSING"  # gate open, until the vehicle has passed
    HOLD = "HOLD"  # a problem: the gate keeper allows or rejects
    REJECTED = "REJECTED"  # gate stays shut until the vehicle leaves
    VISIT_CHECK = "VISIT_CHECK"  # lane OUT: waiting for the service's open visit
    EXIT_CHECK = "EXIT_CHECK"  # lane OUT: waiting for the amount (kg received / cylinders)


# what `enforcement: warn` turns into a flag instead of a HOLD; the others stop the lane anyway
SOFT = {
    "RFID_MISSING",
    "PLATE_RFID_MISMATCH",
    "FACE_MISMATCH",
    "FACE_TIMEOUT",
    "LIVENESS_FAIL",
    "NO_ENROLLED_CREW",
}
INFO_FLAGS = {"OVERRIDE"}  # note something, no check failed (web: failedChecks)
TAG_CHOICE = "TAG_CHOICE"  # tags of several trucks, no plate of theirs: the gate keeper picks
# a new read decides
IDENTITY_HOLDS = {"VEHICLE_UNKNOWN", "RFID_MISSING", "PLATE_RFID_MISMATCH", TAG_CHOICE}
FACE_HOLDS = {"FACE_MISMATCH", "FACE_TIMEOUT", "LIVENESS_FAIL", "NO_ENROLLED_CREW"}
FACILITY_WAIT = "FACILITY_WAIT"  # a skid tank waits for the facility (a wait, not a failure)
CREW_SUBSTITUTE = "CREW_SUBSTITUTE"  # the face matched a crew of another PT than the truck's
NO_DOCUMENT = "NO_DOCUMENT"  # the step's reason: the gate keeper went on without a document
RESCAN_FACE = FACE_HOLDS | {CREW_SUBSTITUTE}  # what "Scan ulang Face ID" may clear
FACE_CODES = {  # verify() reasons, plus the service's own when no crew can be checked
    "NO_MATCH": "FACE_MISMATCH",
    "NOT_LIVE": "LIVENESS_FAIL",
    "TIMEOUT": "FACE_TIMEOUT",
    "NO_FACE": "FACE_TIMEOUT",
    "NO_CANDIDATES": "NO_ENROLLED_CREW",
}
FACE_GRACE_S = 2.0  # the service's face_s deadline starts later; a non-match answers only at it


@dataclass(frozen=True)
class VehicleRef:
    id: uuid.UUID
    plate: str
    type: str  # SKID_TANK | AGENT_TRUCK | OWNER (Truk BPT: no document)
    blocked: bool = False  # status BLOCKED in the register: never let in
    kir_expired: bool = False  # roadworthiness (KIR) past its date
    company_id: uuid.UUID | None = None  # its transporter (skid tank) or agent (agent truck)
    company_inactive: bool = False  # Pertamina set that company to Nonaktif: held at gate IN


@dataclass(frozen=True)
class SeenTag:
    """A registered truck whose tag was read while the lane identifies."""

    vehicle: VehicleRef
    epc: str
    strength: int  # its strongest read, 0..100
    here: bool  # its data says this lane's direction (lane IN: no open visit; lane OUT: one)


@dataclass(frozen=True)
class DocRef:
    id: uuid.UUID
    type: str
    number: str
    qty: float
    uom: str
    # what the typed-number check judges; a None bound or id is not checked
    status: str = "OPEN"
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    vehicle_id: uuid.UUID | None = None  # SPA: the skid tank it is for
    company_id: uuid.UUID | None = None  # LO: the agent it is for
    conflict: bool = False  # the cloud and this gate each made one with this number


@dataclass(frozen=True)
class TypedDoc:
    """A number the gate keeper typed that failed the check: shown on the lane, never bound."""

    type: str
    number: str
    code: str  # the DOC_* problem


def _said_identity(
    tag_ok: bool, plate_ok: bool | None, unregistered: bool = False
) -> list["Effect"]:
    """The tag's and the plate's clips; plate_ok None: the plate was not looked at (lane OUT with
    the exit plate check off), so nothing is said about it. `unregistered`: a plate was read but
    names no vehicle, "plat tidak terdaftar" (never "tidak terbaca" after it was spelled aloud)."""
    tag: list[Effect] = [Say("rfid_valid" if tag_ok else "rfid_tidak_valid")]
    if plate_ok is None:
        return tag
    bad = "plat_tidak_terdaftar" if unregistered else "plat_tidak_terbaca"
    return [*tag, Say("plat_valid" if plate_ok else bad)]


SPELL = "eja"  # the plate-spelling clips' first word: eja_a..eja_z, eja_0..eja_9, eja_jeda
SPELLABLE = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")


def _spelled(display: str) -> list["Effect"]:
    """The plate read aloud one character at a time ('B 9123 KXA': B, 9, 1, 2, 3, K, X, A), a
    short pause between its groups; anything outside A-Z and 0-9 is skipped."""
    clips: list[str] = []
    for group in display.upper().split():
        chars = [f"{SPELL}_{c.lower()}" for c in group if c in SPELLABLE]
        if chars and clips:
            clips.append(f"{SPELL}_jeda")
        clips += chars
    return [Say(c) for c in clips]


def doc_amount(d: DocRef | None) -> float | None:
    """The document's quantity; None without a document or with qty 0, "tanpa jumlah"."""
    return d.qty if d is not None and d.qty > 0 else None


def _doc_problem(d: DocRef | None, v: VehicleRef, now: datetime) -> str | None:
    """Why this document does not let the vehicle in, in the order the gate keeper is told."""
    if d is None:
        return "DOC_NOT_FOUND"
    if d.conflict:
        return "DOC_CONFLICT"  # two live rows with this number: the gate keeper decides
    if d.status == "CANCELLED":
        return "DOC_CANCELLED"
    if d.status != "OPEN":
        return "DOC_USED"  # IN_USE or CONSUMED: 1 LO = 1 truck = 1 trip
    if d.valid_from is not None and now < d.valid_from:
        return "DOC_NOT_YET"
    if d.valid_to is not None and now > d.valid_to:
        return "DOC_EXPIRED"
    if d.type not in (("SPA", "LO") if v.type == "SKID_TANK" else ("LO",)):
        return "DOC_WRONG_TYPE"
    # a skid tank's document names it: its SPA, or an LO of its own (Abel 2026-12-25)
    if v.type == "SKID_TANK":
        if d.uom != "KG":
            return "DOC_WRONG_TYPE"  # an LO for cylinders: its count would be booked as kg received
        return "DOC_WRONG_VEHICLE" if d.vehicle_id != v.id else None
    return "DOC_WRONG_COMPANY" if d.company_id != v.company_id else None


@dataclass(frozen=True)
class CrewRef:
    id: uuid.UUID
    code: str
    name: str
    license_expired: bool = False  # driving licence (SIM) past its date


@dataclass(frozen=True)
class Transition:
    before: State
    after: State
    reason: str | None


@dataclass(frozen=True)
class LoadDocuments:
    vehicle: VehicleRef


@dataclass(frozen=True)
class CheckFace:
    vehicle: VehicleRef


@dataclass(frozen=True)
class OpenGate:
    flow: str
    vehicle: VehicleRef
    document: DocRef | None
    crew: CrewRef | None
    flags: tuple[str, ...]


@dataclass(frozen=True)
class EndAttempt:
    outcome: str  # PASSED | REJECTED | ABANDONED
    flags: tuple[str, ...]
    # the plate of the truck its tag named, to judge the camera by; None: no tag, or no plate asked
    tag_plate: str | None = field(default=None, compare=False)


@dataclass(frozen=True)
class VisitRef:
    """A vehicle's open visit, as lane OUT needs it."""

    id: uuid.UUID
    flow: str  # RECEIVING | DISPATCH
    document: DocRef | None
    unloading_done: bool  # START and END readings recorded (RECEIVING)
    qc_done: bool  # QC sampling recorded (DISPATCH)
    sop: "VisitSop | None" = None  # what SOP-OPS-002's gate out needs (migration 0016)


@dataclass(frozen=True)
class VisitSop:
    """A visit's SOP gate-out records; a *_by is "CODE Nama"."""

    bast_by: str | None = None  # the BAST recorded (photo or manual form)
    bast_manual: bool = False
    verified_by: str | None = None  # the Kepala Regu verified the loading
    gi_number: str | None = None  # from the cloud
    gi_queued_by: str | None = None  # manual mode: the GI waits to be sent


@dataclass(frozen=True)
class LoadVisit:
    vehicle: VehicleRef


@dataclass(frozen=True)
class CloseVisit:
    visit: VisitRef | None  # None: let out without one, after an override
    qty: float | None  # kg received (GR) or cylinders filled (GI)
    flags: tuple[str, ...]


@dataclass(frozen=True)
class Say:
    """A voice clip for what the lane just decided (spec 2026-12-16-suara-gate-design.md)."""

    clip: str  # a file name in spbe_edge/assets/suara/, without .wav


Effect = (
    Transition | LoadDocuments | CheckFace | OpenGate | EndAttempt | LoadVisit | CloseVisit | Say
)


@dataclass(frozen=True)
class Rules:
    enforcement: str  # warn | block
    face_required: bool
    identify_s: float
    checklist_s: float
    face_s: float  # no answer from the face service by then (+ FACE_GRACE_S): FACE_TIMEOUT
    # the optional checks (gate_settings); the controller sets them from the DB per attempt
    doc_check: bool = True  # an OPEN SPA / LO is needed to come in
    cargo_check: bool = True  # the checklist's seal (skid tank) or cylinder count (agent truck)
    exit_check: bool = True  # lane OUT: unloading / QC recorded and the amount entered
    kir_check: bool = True  # a vehicle whose KIR is past its date is held (allowed with a reason)
    tag_check: bool = False  # a tag of another vehicle holds it even in warn mode (a swapped tag)
    # lane OUT: the plate is read too, and must agree with the tag; off: the tag alone (0018)
    exit_plate_check: bool = True
    # identified by the tag alone: the tag's plate is shown and nothing is said of the camera (0028)
    plate_from_rfid: bool = False
    tag_settle_s: float = 0.0  # a tag that decides alone waits this long for another truck's
    # SOP-OPS-002 (migration 0016), off by default
    manager_hold: bool = False  # not offered since migration 0022 (the controller checks who)
    facility_check: bool = False  # a skid tank waits until the Manager says the facility is ready
    crew_check: bool = False  # a crew of another PT than the truck's is held (2026-12-17)
    sop_exit: bool = False  # lane OUT: BAST (skid tank); Kepala Regu, count, GI (agent truck)


FLOWS = {"SKID_TANK": "RECEIVING", "AGENT_TRUCK": "DISPATCH", "OWNER": "OWNER"}


@dataclass(frozen=True)
class FaceResult:
    reason: str
    score: float
    live: float
    hint: str | None = None  # why frames did not count (verifier.VerifyResult.hint)


@dataclass
class LaneIn:
    rules: Rules
    state: State = State.IDLE
    since: datetime | None = None
    rfid_epc: str | None = None
    rfid_vehicle: VehicleRef | None = None  # the leading tag's (_lead)
    tags: dict[uuid.UUID, SeenTag] = field(default_factory=dict)  # per vehicle, this pass
    tagged_at: datetime | None = None  # the first registered tag of the pass
    plate_text: str | None = None
    plate_vehicle: VehicleRef | None = None
    plate_typed: bool = False  # by the gate keeper, who is believed; the camera only next to a tag
    vehicle: VehicleRef | None = None
    document: DocRef | None = None
    typed_document: TypedDoc | None = None  # the last typed number that failed, while unbound
    crew: CrewRef | None = None
    face_result: FaceResult | None = None
    hold: str | None = None
    resume: State | None = None  # where an allowed HOLD goes on; None: cannot be allowed
    flags: list[str] = field(default_factory=list)
    outcome: str | None = None  # how the attempt ends once the vehicle has left
    facility_ready: bool = True  # the Manager's switch, as the controller last read it
    typed_by: str | None = None  # who typed the plate (a manual identity), "GK-001 Nama"
    no_doc_by: str | None = None  # who went on without a document (`no_document`), likewise
    approvers: dict[str, str] = field(default_factory=dict)  # hold code -> who allowed it
    plate_spelled: bool = False  # this attempt's plate read was spelled aloud (voice_plate_spell)
    plate_by_tag: bool = False  # the camera missed, the tag's plate stands in (plate_from_tag)
    spells_plate: ClassVar[bool] = True  # lane OUT never spells a plate

    @property
    def flow(self) -> str | None:
        if self.vehicle is None:
            return None
        return FLOWS.get(self.vehicle.type, "DISPATCH")

    # --- events -------------------------------------------------------------------------------

    def arrive(self, now: datetime) -> list[Effect]:
        """Loop occupied (or a tag read on an idle lane)."""
        if self.state is not State.IDLE:
            return []
        self._reset()
        return self._go(now, State.IDENTIFYING)

    def rfid(
        self,
        now: datetime,
        epc: str,
        vehicle: VehicleRef | None,
        strength: int = 100,
        here: bool = True,
    ) -> list[Effect]:
        """A tag read. One that names no vehicle (another company's sticker) starts nothing and
        replaces no registered tag; it only shows on a pass that has none (Abel 2026-12-23)."""
        if vehicle is None:
            if self._identifying() and not self.tags:
                self.rfid_epc = epc
            return []
        out = self.arrive(now)
        if not self._identifying():
            return out  # the pass is locked on its vehicle
        seen, held = self.tags.get(vehicle.id), self.state is State.HOLD
        if seen is None or strength > seen.strength:
            self.tags[vehicle.id] = SeenTag(vehicle, epc, strength, here)
        self.tagged_at = self.tagged_at or now
        self._lead()
        if held and seen is not None:
            return []  # nothing new: the same hold is not raised again on every read
        return out + self._identify(now, final=held)

    def candidates(self) -> list[SeenTag]:
        """The trucks whose tags were read, strongest first. One whose data says the other
        direction is left out only while a truck of this one reads stronger: its visit may be
        stale, and then it is the truck in front."""
        seen = sorted(self.tags.values(), key=lambda t: -t.strength)  # a tie: first read first
        best = max((t.strength for t in seen if t.here), default=0)
        return [t for t in seen if t.here or t.strength >= best]

    def pick(self, now: datetime, vehicle_id: uuid.UUID, by: str | None = None) -> list[Effect]:
        """The gate keeper `by` says which of the trucks read stands at the gate."""
        tag = next((t for t in self.candidates() if t.vehicle.id == vehicle_id), None)
        if self.state is not State.HOLD or self.hold != TAG_CHOICE or tag is None:
            return []
        self.typed_by, self.plate_by_tag = by, True
        self.rfid_epc, self.rfid_vehicle = tag.epc, tag.vehicle
        plate_ok = True if self._reads_plate() else None
        return self._identified(now, tag.vehicle, said=(True, plate_ok))

    def plate(
        self, now: datetime, text: str, vehicle: VehicleRef | None, read: bool = True
    ) -> list[Effect]:
        """A plate the ANPR read (`read`: also a truck photo), or one the gate keeper typed. Lane IN
        spells the attempt's first read aloud, before the tag's and the plate's clips; a later,
        better read is not spelled again."""
        if not self._identifying():
            return []  # a read after the tag decided is ignored
        if read and self.plate_typed and self.state is State.IDENTIFYING:
            return []  # the camera, answering late, never replaces what the gate keeper typed
        self.plate_text, self.plate_vehicle, self.plate_typed = text, vehicle, not read
        self._lead()
        spell: list[Effect] = []
        # "Plat dari RFID" never spells: the tag names the plate (Abel 2026-12-22)
        if read and self.spells_plate and not self.plate_spelled and not self.rules.plate_from_rfid:
            self.plate_spelled = True
            spell = _spelled(text)
        return [*spell, *self._identify(now, final=self.state is State.HOLD)]

    def rereads_plate(self) -> bool:
        """ "Baca plat lagi": held on the identity. While IDENTIFYING the ANPR reads by itself."""
        return self.state is State.HOLD and self.hold in IDENTITY_HOLDS

    def shown_plate(self) -> str | None:
        """The plate the tablet shows. Never the camera's while the tag still decides ("Plat dari
        RFID") or the gate keeper picks: a misread is not theirs to see (Abel 2026-12-24)."""
        if self.plate_from_tag() and self.vehicle is not None:
            return self.vehicle.plate
        deciding = self.state is State.IDENTIFYING and self.rules.plate_from_rfid
        picking = self.vehicle is None and self._several()  # also once the pick was rejected
        if not self.plate_typed and (deciding or picking):
            return None
        return self.plate_text

    def plate_from_tag(self) -> bool:
        """Identified by the tag while "Plat dari RFID" is on, or by the tag alone once the camera
        read nothing it knows: the screen shows the tag's plate as read (Abel 2026-12-22/23)."""
        tag = self.rfid_vehicle
        on = self.rules.plate_from_rfid or self.plate_by_tag
        return on and tag is not None and self.vehicle == tag

    def documents(self, now: datetime) -> list[Effect]:
        """Entering DOC_CHECK: the KIR first; then, with no document needed, on at once, else
        wait for the number the gate keeper types (`number`)."""
        if self.state is not State.DOC_CHECK:
            return []
        v = self.vehicle
        held = v is not None and v.kir_expired and self.rules.kir_check
        if held and "KIR_EXPIRED" not in self.flags:
            return self._stop(now, "KIR_EXPIRED", State.DOC_CHECK)  # allowed: flagged, look again
        return [] if self.needs_document() else self._go(now, self._after_doc())

    def number(
        self, now: datetime, doc: DocRef | None, typed: tuple[str, str] | None = None
    ) -> list[Effect]:
        """The document the typed number names (None: no live one); `typed`: the (type, number)
        as typed. The first check that fails holds the lane (the gate keeper may allow it, with a
        reason) and is kept in `typed_document`; a good one is bound."""
        v = self.vehicle
        if not self.awaiting_number() or v is None:
            return []
        # a retype from a DOC_* hold resumes where that hold stopped, not from the passed checks
        target = self.resume if self.state is State.HOLD and self.resume else self._after_doc()
        self.hold = self.resume = None
        if (code := _doc_problem(doc, v, now)) is not None:
            shown = typed or ((doc.type, doc.number) if doc else None)
            self.typed_document = TypedDoc(*shown, code) if shown else None
            return [Say("dokumen_tidak_valid"), *self._stop(now, code, target)]
        self.document, self.typed_document = doc, None
        return [Say("dokumen_valid"), *self._go(now, target)]

    def no_document(self, now: datetime, by: str | None = None) -> list[Effect]:
        """ "Lanjut tanpa dokumen", the number left blank by `by` (Abel 2026-12-22: the document
        is optional): on as with the check off, nothing said, no flag; from a DOC_* hold too (its
        failed number dropped), as a blank first answer would have gone on anyway."""
        if not self.awaiting_number() or self.vehicle is None:
            return []
        target = self.resume if self.state is State.HOLD and self.resume else self._after_doc()
        self.hold = self.resume = None
        self.document = self.typed_document = None
        self.no_doc_by = by
        return self._go(now, target, NO_DOCUMENT)

    def needs_document(self) -> bool:
        """The document check is on and this is no Truk BPT, which has none (Abel 2026-12-26)."""
        return self.rules.doc_check and self.flow != "OWNER"

    def awaiting_number(self) -> bool:
        """DOC_CHECK, or held on a DOC_* code: a number may be typed (again)."""
        if not self.needs_document():
            return False
        held = self.state is State.HOLD and (self.hold or "").startswith("DOC_")
        return self.state is State.DOC_CHECK or held

    def recheck_document(self, now: datetime, fresh: DocRef | None) -> list[Effect]:
        """The bound document as the service read it (locked) when the gate was to open. Taken by
        another lane, cancelled by the cloud or run out meanwhile: unbind it and hold on what is
        wrong with it; allowing opens without a document. Nothing wrong: no effects."""
        v = self.vehicle
        if self.state is not State.OPENING or self.document is None or v is None:
            return []
        if (code := _doc_problem(fresh, v, now)) is None:
            return []
        self.typed_document = TypedDoc(self.document.type, self.document.number, code)
        self.document = None
        return [Say("dokumen_tidak_valid"), *self._stop(now, code, State.OPENING)]

    def _after_doc(self) -> State:
        return State.FACE_CHECK if self.rules.face_required else State.CHECKLIST

    def face(
        self,
        now: datetime,
        reason: str,
        crew: CrewRef | None,
        score: float = 0.0,
        live: float = 0.0,
        substitute: bool = False,  # the crew belongs to another PT than the truck
        hint: str | None = None,
    ) -> list[Effect]:
        if self.state is not State.FACE_CHECK:
            return []
        if reason == "MATCH" and substitute and not self.rules.crew_check:
            # not named: as a face nobody knows
            reason, crew = "NO_MATCH", None
        self.face_result = FaceResult(reason, score, live, hint)
        if reason == "MATCH":
            self.crew = crew
            clip = "wajah_tidak_cocok" if substitute else "wajah_valid"
            said = [Say(clip)] if crew is not None else []  # no crew row: nobody to name
            if substitute:  # before the licence, whose hold would hide it
                return [*said, *self._stop(now, CREW_SUBSTITUTE, State.CHECKLIST)]
            if crew is not None and crew.license_expired:
                return [*said, *self._stop(now, "LICENSE_EXPIRED", State.CHECKLIST)]
            return [*said, *self._go(now, State.CHECKLIST)]
        code = FACE_CODES.get(reason, "FACE_MISMATCH")
        return [Say("wajah_tidak_terdaftar"), *self._stop(now, code, State.CHECKLIST)]

    def can_rescan_face(self) -> bool:
        """A failed face check the gate keeper may run again: held on it, or let on to the
        checklist with it flagged (warn mode, or allowed) before the barrier (Abel 2026-12-17)."""
        if self.state is State.HOLD:
            return self.hold in RESCAN_FACE
        return self.state is State.CHECKLIST and any(f in RESCAN_FACE for f in self.flags)

    def retry_face(self, now: datetime) -> list[Effect]:
        """ "Scan ulang Face ID": back to the face step, its failure forgotten."""
        if not self.can_rescan_face():
            return []
        self.hold = self.resume = None
        self.crew = self.face_result = None
        self.flags = [f for f in self.flags if f not in RESCAN_FACE]
        return self._go(now, State.FACE_CHECK, "RETRY")

    def checklist(
        self, now: datetime, *, apd_ok: bool, seal_ok: bool | None, qty_ok: bool | None
    ) -> list[Effect]:
        """APD always; with cargo_check also the seal for a skid tank, the cylinder count of the
        LO for an agent truck."""
        if self.state is not State.CHECKLIST:
            return []
        apd = [Say("apd_lengkap")] if apd_ok else []  # the APD's own result, whatever else failed
        if not self.checklist_opens(apd_ok=apd_ok, seal_ok=seal_ok, qty_ok=qty_ok):
            self.outcome = "REJECTED"
            return [*apd, *self._go(now, State.REJECTED, "CHECKLIST_FAIL")]
        if self.waits_for_facility():
            return [*apd, *self._stop(now, FACILITY_WAIT, State.OPENING)]
        ready = self.flow == "RECEIVING" and self.rules.facility_check  # known ready: say so
        facility = [Say("fasilitas_bongkar_siap")] if ready else []
        return [*apd, *facility, *self._go(now, State.OPENING)]

    def apd(self, now: datetime) -> list[Effect]:
        """The gate keeper ticked the APD box (not saved yet): heard at once, at the checklist
        only (Abel 2026-12-17). The save says it again only if this never came (an old tablet)."""
        return [Say("apd_lengkap")] if self.state is State.CHECKLIST else []

    def waits_for_facility(self) -> bool:
        """A skid tank, with the facility check on, while the facility is not ready (6.1.5)."""
        return self.flow == "RECEIVING" and self.rules.facility_check and not self.facility_ready

    def facility_pending(self) -> bool:
        """A skid tank, with the facility check on, not yet past the facility step."""
        before = self.state not in (State.IDLE, State.OPENING, State.PASSING, State.REJECTED)
        return self.flow == "RECEIVING" and self.rules.facility_check and before

    def facility(self, now: datetime, ready: bool) -> list[Effect]:
        """The Manager's switch as read now: a skid tank waiting for it goes on once ready; one
        not there yet hears it the moment the Manager marks it ready (Abel 2026-12-17)."""
        pressed = ready and not self.facility_ready and self.facility_pending()
        self.facility_ready = ready
        if ready and self.state is State.HOLD and self.hold == FACILITY_WAIT:
            self.hold = self.resume = None
            return [Say("fasilitas_bongkar_siap"), *self._go(now, State.OPENING, "FACILITY_READY")]
        return [Say("fasilitas_bongkar_siap")] if pressed else []

    def checklist_opens(self, *, apd_ok: bool, seal_ok: bool | None, qty_ok: bool | None) -> bool:
        """Whether this checklist lets the vehicle through rather than rejecting it."""
        cargo = seal_ok if self.flow == "RECEIVING" else qty_ok
        return apd_ok and bool(cargo if self.cargo_asked() else True)

    def cargo_asked(self) -> bool:
        """Whether the checklist asks the seal (skid tank) or the LO's cylinder count (agent
        truck): an LO without a quantity (qty 0) has nothing to count against."""
        if not self.rules.cargo_check or self.flow == "OWNER":
            return False  # a Truk BPT has no document, so nothing to count against
        return self.flow == "RECEIVING" or self.document is None or self.document.qty > 0

    def failed_checks(self) -> list[str]:
        """The checks this pass failed and was let through anyway (warn mode or an allow)."""
        return [f for f in self.flags if f not in INFO_FLAGS]

    def opened(self, now: datetime, visit_id: uuid.UUID | None) -> list[Effect]:
        """The service recorded (lane OUT: closed) the visit and opened the gate."""
        if self.state is not State.OPENING:
            return []
        self.outcome = "PASSED"
        return [*self._go(now, State.PASSING), Say("gerbang_terbuka")]

    def override(self, now: datetime, action: str, reason: str) -> list[Effect]:
        """The gate keeper's answer to a HOLD: allow (go on, flagged) or reject."""
        if self.state is not State.HOLD or self.hold is None:
            raise ValueError("NOT_IN_HOLD")
        code = self.hold
        if action == "allow":
            if self.resume is None:
                raise ValueError("NOTHING_TO_ALLOW")  # an unknown vehicle cannot get a visit
            resume, self.hold, self.resume = self.resume, None, None
            self._flag(code)
            self._flag("OVERRIDE")
            return self._go(now, resume, "OVERRIDE")
        self._flag(code)
        self.hold = self.resume = None
        self.outcome = "REJECTED"
        return self._go(now, State.REJECTED, "OVERRIDE_REJECT")

    def leave(self, now: datetime, reason: str = "LOOP_CLEAR") -> list[Effect]:
        """Loop clear: the vehicle passed, or backed out; RESET: the gate keeper ended the pass."""
        if self.state is State.IDLE:
            return []
        v = self.vehicle
        tagged = v is not None and v.id in self.tags and self._reads_plate()
        tag_plate = v.plate if v is not None and tagged else None
        end = EndAttempt(self.outcome or "ABANDONED", tuple(self.flags), tag_plate)
        closed = [Say("gerbang_tertutup")] if self.state is State.PASSING else []
        out = [*self._go(now, State.IDLE, reason), *closed, end]
        self._reset()
        return out

    def tick(self, now: datetime) -> list[Effect]:
        if self.since is None:
            return []
        waited = now - self.since
        if self.state is State.IDENTIFYING and waited >= timedelta(seconds=self.rules.identify_s):
            return self._identify(now, final=True)
        if self.state is State.IDENTIFYING and self.tags:  # the tag may have settled
            return self._identify(now, final=False)
        face_wait = timedelta(seconds=self.rules.face_s + FACE_GRACE_S)
        if self.state is State.FACE_CHECK and waited >= face_wait:
            return self.face(now, "TIMEOUT", None)
        if self.state is State.CHECKLIST and waited >= timedelta(seconds=self.rules.checklist_s):
            return self._stop(now, "CHECKLIST_TIMEOUT", State.CHECKLIST)
        return []

    # --- inside -------------------------------------------------------------------------------

    def _identifying(self) -> bool:
        return self.state is State.IDENTIFYING or (
            self.state is State.HOLD and self.hold in IDENTITY_HOLDS
        )

    def _lead(self) -> None:
        """The tag the lane goes by: the plate's vehicle's if it was read, else the strongest."""
        seen = self.candidates()
        if not seen:
            return
        plate = self.plate_vehicle
        own = self.tags.get(plate.id) if plate is not None else None
        if own not in seen and self.rules.plate_from_rfid and not self.plate_typed:
            own = None  # a truck of the other direction: the camera alone does not bring it back
        lead = own or seen[0]
        self.rfid_epc, self.rfid_vehicle = lead.epc, lead.vehicle

    def _several(self) -> bool:
        """Tags of more than one truck: the tag alone does not say which one is in front."""
        return len(self.candidates()) > 1

    def _settled(self, now: datetime) -> bool:
        """The first tag has waited long enough for another truck's to show up."""
        wait = timedelta(seconds=self.rules.tag_settle_s)
        return self.tagged_at is not None and now - self.tagged_at >= wait

    def _reads_plate(self) -> bool:
        return True

    def _which_truck(self, now: datetime) -> list[Effect]:
        """Several trucks' tags and no plate among them: the gate keeper picks, also when the
        camera read yet another truck's plate, which may be a misread (Abel 2026-12-24). Only a
        plate the gate keeper typed names a truck none of the tags belongs to: a mismatch, held
        as strictly as with one tag."""
        if (plate := self.plate_vehicle) and self.plate_typed:
            code = "PLATE_RFID_MISMATCH" if self.rules.tag_check else "RFID_MISSING"
            if self.hold == code and self.vehicle == plate:
                return []
            plate_ok = True if self._reads_plate() else None
            return self._identified(now, plate, code, said=(False, plate_ok))
        if self.hold == TAG_CHOICE:
            return []
        return self._stop(now, TAG_CHOICE, None)

    def _identify(self, now: datetime, final: bool) -> list[Effect]:
        """Tag and plate agreeing decide at once; a tag alone, where that is enough, once settled;
        otherwise wait for identify_s (or, in a HOLD, decide on the new read). Several trucks and
        no plate: the gate keeper picks (TAG_CHOICE)."""
        tag, plate = self.rfid_vehicle, self.plate_vehicle
        if tag and self.rules.plate_from_rfid and not self._several():
            # the camera is ignored, the tag's plate counts as read, unspelled (Abel 2026-12-22)
            if not final and not self._settled(now):
                return []
            return self._identified(now, tag, said=(True, True))
        if tag and plate and tag.id == plate.id:
            return self._identified(now, tag, said=(True, True))
        if not final:
            return []
        if self._several():
            return self._which_truck(now)
        if tag and plate:  # the tag wins
            return self._identified(now, tag, "PLATE_RFID_MISMATCH", said=(False, False))
        # the camera missed: the tag's plate, as if read (Abel 2026-12-23); never out of a HOLD
        if tag and self.state is not State.HOLD:
            self.plate_by_tag = True
            return self._identified(now, tag, said=(True, True))
        if plate:
            return self._identified(now, plate, "RFID_MISSING", said=(False, True))
        if self.state is State.HOLD:
            return []  # still nobody known: stay in the same HOLD
        voice = _said_identity(False, False, self._plate_unregistered())
        return [*voice, *self._stop(now, "VEHICLE_UNKNOWN", None)]

    def _plate_unregistered(self) -> bool:
        """A plate was read (or typed) but names no vehicle in the register."""
        return self.plate_text is not None and self.plate_vehicle is None

    def _identified(
        self,
        now: datetime,
        vehicle: VehicleRef,
        doubt: str | None = None,
        *,
        said: tuple[bool, bool | None],  # the tag's and the plate's result, for the voice clips
    ) -> list[Effect]:
        prior, self.vehicle = self.vehicle, vehicle
        # a late-plate hold resumes at its step, same vehicle only
        same = prior is not None and prior.id == vehicle.id
        held = self.resume if self.state is State.HOLD and same else None
        self.hold = self.resume = None
        if (refused := self._refused(vehicle)) is not None:
            return self._stop(now, refused, None)  # no "valid" clip for a vehicle never let in
        after = held or self._after_identity()
        voice = _said_identity(*said, self._plate_unregistered())
        if doubt is not None:
            return [*voice, *self._stop(now, doubt, after)]
        return [*voice, *self._go(now, after)]

    def _after_identity(self) -> State:  # lane OUT: VISIT_CHECK
        return State.DOC_CHECK

    def _refused(self, vehicle: VehicleRef) -> str | None:
        """A known vehicle that may not come in at all, whatever the gate keeper says."""
        if vehicle.blocked:
            return "VEHICLE_BLOCKED"
        return "COMPANY_INACTIVE" if vehicle.company_inactive else None

    def _stop(self, now: datetime, code: str, resume: State | None) -> list[Effect]:
        """A problem: a HOLD for the gate keeper, or in warn mode a flag and on to `resume`."""
        strict = self._strict(code)
        if self.rules.enforcement == "warn" and code in SOFT and resume is not None and not strict:
            self._flag(code)
            return self._go(now, resume, code)
        self.hold, self.resume = code, resume
        return self._go(now, State.HOLD, code)

    def _strict(self, code: str) -> bool:
        """A SOFT code that holds the lane even in warn mode."""
        return code == "PLATE_RFID_MISMATCH" and self.rules.tag_check

    def _go(self, now: datetime, to: State, reason: str | None = None) -> list[Effect]:
        before, self.state, self.since = self.state, to, now
        return [Transition(before, to, reason), *self._entering(to)]

    def _entering(self, to: State) -> list[Effect]:
        """What the service must do as the lane enters `to`."""
        if to is State.DOC_CHECK and self.vehicle is not None:
            return [LoadDocuments(self.vehicle)]
        if to is State.FACE_CHECK and self.vehicle is not None:
            return [CheckFace(self.vehicle)]
        if to is State.OPENING and self.vehicle is not None and self.flow is not None:
            flags = tuple(self.flags)
            return [OpenGate(self.flow, self.vehicle, self.document, self.crew, flags)]
        return []

    def _flag(self, code: str) -> None:
        if code not in self.flags:
            self.flags.append(code)

    def _reset(self) -> None:
        self.rfid_epc = self.plate_text = None
        self.rfid_vehicle = self.plate_vehicle = self.vehicle = None
        self.tags, self.tagged_at = {}, None
        self.document, self.crew, self.face_result = None, None, None
        self.typed_document = None
        self.hold = self.resume = self.outcome = None
        self.flags = []
        self.typed_by = self.no_doc_by = None
        self.approvers = {}
        self.plate_spelled = self.plate_by_tag = self.plate_typed = False
