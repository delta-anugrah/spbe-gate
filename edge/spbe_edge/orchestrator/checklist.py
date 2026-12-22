"""The visit checklist the tablet shows (SOP-OPS-002 design, section 2): one row per step, in
process order, each Lolos (ok), Manual, Menunggu (wait), Gagal (fail) or Override, derived from
the lane's machine alone. No I/O; the controller puts the rows in the snapshot."""

from dataclasses import dataclass
from typing import Literal

from spbe_edge.orchestrator.lane_in import (
    CREW_SUBSTITUTE,
    FACE_HOLDS,
    FACILITY_WAIT,
    IDENTITY_HOLDS,
    LaneIn,
    State,
)
from spbe_edge.orchestrator.lane_out import LaneOut

Mark = Literal["ok", "manual", "wait", "fail", "override"]

# which hold codes (and warn-mode flags) belong to which step
CODES: dict[str, set[str]] = {
    "identity": IDENTITY_HOLDS | {"VEHICLE_BLOCKED", "ANPR_MISS"},
    "document": {"KIR_EXPIRED"},  # and every DOC_* code, see _key
    "face": FACE_HOLDS | {"LICENSE_EXPIRED", CREW_SUBSTITUTE},
    "checklist": {"CHECKLIST_TIMEOUT", "CHECKLIST_FAIL"},
    "facility": {FACILITY_WAIT},
    "visit": {"NO_OPEN_VISIT"},
    "exit": {"UNLOADING_INCOMPLETE", "QC_MISSING"},
    "count": {"QTY_MISMATCH"},
}
AT: dict[State, str] = {
    State.IDENTIFYING: "identity",
    State.DOC_CHECK: "document",
    State.FACE_CHECK: "face",
    State.CHECKLIST: "checklist",
    State.VISIT_CHECK: "visit",
    State.OPENING: "barrier",
    State.PASSING: "barrier",
}
SOP_KEYS = {"BAST": "bast", "VERIFY": "verify", "COUNT": "count", "GI": "gi"}


@dataclass(frozen=True)
class Row:
    key: str
    mark: Mark
    by: str | None = None  # who: the manual input's or the override's person, "CODE Nama"


def _key(code: str) -> str | None:
    if code.startswith("DOC_"):
        return "document"
    return next((k for k, codes in CODES.items() if code in codes), None)


def steps(m: LaneIn) -> list[str]:
    """The lane's steps for this vehicle, in process order."""
    flow = m.flow
    if isinstance(m, LaneOut):
        if flow == "OWNER":
            return ["identity", "visit", "barrier"]
        if m.rules.sop_exit:
            middle = ["bast"] if flow == "RECEIVING" else ["verify", "count", "gi"]
        else:
            middle = ["exit"] if m.rules.exit_check else []
        return ["identity", "visit", *middle, "barrier"]
    if flow == "OWNER":
        return ["identity", "barrier"]
    out = ["identity"]
    out += ["document"] if m.rules.doc_check else []
    out += ["face"] if m.rules.face_required else []
    out += ["checklist"]
    out += ["facility"] if flow == "RECEIVING" and m.rules.facility_check else []
    return [*out, "barrier"]


def _current(m: LaneIn, keys: list[str]) -> str | None:
    if m.state is State.HOLD:
        return _key(m.hold or "") or "identity"
    if m.state is State.REJECTED:
        flagged = [k for f in m.flags if (k := _key(f)) in keys]
        return flagged[-1] if flagged else "checklist"
    if m.state is State.EXIT_CHECK:
        if isinstance(m, LaneOut) and m.rules.sop_exit:
            missing = m.sop_missing()
            return SOP_KEYS[missing[0]] if missing else "barrier"
        return "exit"
    if m.state is State.DOC_CHECK and "document" not in keys:
        return "identity"  # the KIR alone is looked at there
    return AT.get(m.state)


def _sop_mark(m: LaneOut, key: str) -> Row | None:
    """A gate-out SOP step as recorded on the visit; None while not done."""
    sop = m.visit.sop if m.visit else None
    if key == "count":
        return Row(key, "ok") if m.exit_qty is not None else None
    if sop is None:
        return None
    if key == "bast" and sop.bast_by:
        return Row(key, "manual" if sop.bast_manual else "ok", sop.bast_by)
    if key == "verify" and sop.verified_by:
        return Row(key, "ok", sop.verified_by)
    if key == "gi" and sop.gi_number:
        return Row(key, "ok")
    if key == "gi" and sop.gi_queued_by:
        return Row(key, "manual", sop.gi_queued_by)
    return None


def rows(m: LaneIn) -> list[Row]:
    """The checklist of the vehicle at the lane; none while the lane is idle."""
    if m.state is State.IDLE:
        return []
    keys = steps(m)
    now = _current(m, keys)
    at = keys.index(now) if now in keys else len(keys)
    out: list[Row] = []
    for i, key in enumerate(keys):
        passed = i < at or m.state is State.PASSING
        allowed = [f for f in m.flags if _key(f) == key]
        if i == at and m.state is State.HOLD:
            out.append(Row(key, "wait" if m.hold == FACILITY_WAIT else "fail"))
        elif i == at and m.state is State.REJECTED:
            out.append(Row(key, "fail"))
        elif allowed and passed:
            out.append(Row(key, "override", m.approvers.get(allowed[-1])))
        elif isinstance(m, LaneOut) and (done := _sop_mark(m, key)) is not None:
            out.append(done)
        elif passed and key == "identity" and m.typed_by:
            out.append(Row(key, "manual", m.typed_by))
        elif passed and key == "document" and m.no_doc_by:  # "Lanjut tanpa dokumen"
            out.append(Row(key, "manual", m.no_doc_by))
        elif key == "facility" and m.facility_ready:  # ticked once the Manager says so, any step
            out.append(Row(key, "ok"))
        else:
            out.append(Row(key, "ok" if passed else "wait"))
    return out
