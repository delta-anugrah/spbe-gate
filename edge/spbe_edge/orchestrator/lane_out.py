"""Lane OUT (SPEC-EDGE §4.2): the vehicle leaving, as a state machine with no I/O. It is identified
as at lane IN; then its open visit must show what happened inside: the unloading readings (skid
tank) or the QC sampling (agent truck). The gate keeper enters the amount for the Good Received /
Good Issue; an agent truck's filled cylinders must match its LO.

With `sop_exit` (SOP-OPS-002) the lane waits at EXIT_CHECK instead: a skid tank for its BAST, an
agent truck for the Kepala Regu's verification, the gate keeper's count (= its LO) and the Good
Issue. Those are recorded on the visit from the tablet; `refresh` looks at the visit again. An
owner vehicle only needs its open visit.

With `exit_plate_check` off (Setelan Gate "Cek plat di gate keluar", the default) the vehicle is
identified by its tag alone, once settled (tag_settle_s): the plate is not waited for, not compared
and not said. No known tag is a HOLD even in warn mode: RFID_MISSING when a plate (read or typed)
names the vehicle, which the gate keeper may allow with a reason, else VEHICLE_UNKNOWN."""

from dataclasses import dataclass
from datetime import datetime

from spbe_edge.orchestrator.lane_in import (
    CloseVisit,
    Effect,
    LaneIn,
    LoadVisit,
    Say,
    State,
    VehicleRef,
    VisitRef,
    doc_amount,
)

__all__ = ["RECHECKS", "LaneOut", "VisitRef"]

VISIT_HOLDS = {"NO_OPEN_VISIT", "UNLOADING_INCOMPLETE", "QC_MISSING"}  # recheck once recorded
RECHECKS = VISIT_HOLDS | {"QTY_MISMATCH"}  # holds `recheck` answers


@dataclass
class LaneOut(LaneIn):
    visit: VisitRef | None = None
    exit_qty: float | None = None
    spells_plate = False  # the plate is spelled at the gate in only (voice_plate_spell)

    @property
    def flow(self) -> str | None:
        return self.visit.flow if self.visit else super().flow

    def visit_found(self, now: datetime, visit: VisitRef | None) -> list[Effect]:
        """The vehicle's open visit (repo.open_visit), with what was recorded inside."""
        if self.state is not State.VISIT_CHECK:
            return []
        if visit is None:  # an allow lets it out without a visit to close
            return self._stop(now, "NO_OPEN_VISIT", State.OPENING)
        self.visit, self.document = visit, visit.document
        if visit.flow == "OWNER":
            return self._go(now, State.OPENING)
        if self.rules.sop_exit:
            return [*self._go(now, State.EXIT_CHECK), *self._sop(now)]
        if not self.rules.exit_check:  # the gate only records the time out
            return self._go(now, State.OPENING)
        if visit.flow == "RECEIVING" and not visit.unloading_done:
            return self._stop(now, "UNLOADING_INCOMPLETE", State.EXIT_CHECK)
        if visit.flow == "DISPATCH" and not visit.qc_done:
            return self._stop(now, "QC_MISSING", State.EXIT_CHECK)
        return self._go(now, State.EXIT_CHECK)

    def exit(self, now: datetime, qty: float | None) -> list[Effect]:
        """kg received (skid tank; None: the SPA's, OQ #14) or cylinders filled (agent truck),
        for the GR / GI. A document with qty 0 ("tanpa jumlah") is not compared."""
        if self.state is not State.EXIT_CHECK:
            return []
        doc_qty = doc_amount(self.document)
        self.exit_qty = qty if qty is not None else doc_qty
        then = State.EXIT_CHECK if self.rules.sop_exit else State.OPENING
        if self.flow == "DISPATCH" and doc_qty is not None and self.exit_qty != doc_qty:
            return self._stop(now, "QTY_MISMATCH", then)
        return self._sop(now) if self.rules.sop_exit else self._go(now, State.OPENING)

    def refresh(self, now: datetime, visit: VisitRef | None) -> list[Effect]:
        """SOP: the visit as recorded now (BAST, verification, GI); on once nothing is missing."""
        if self.state is not State.EXIT_CHECK or not self.rules.sop_exit or visit is None:
            return []
        self.visit = visit
        return self._sop(now)

    def sop_missing(self) -> list[str]:
        """What the vehicle still waits for, in the SOP's order (6.9)."""
        v, sop = self.visit, self.visit.sop if self.visit else None
        if v is None:
            return []
        if v.flow == "RECEIVING":
            return [] if sop and sop.bast_by else ["BAST"]
        if v.flow != "DISPATCH":
            return []
        missing = [] if sop and sop.verified_by else ["VERIFY"]
        missing += [] if self.exit_qty is not None else ["COUNT"]
        missing += [] if sop and (sop.gi_number or sop.gi_queued_by) else ["GI"]
        return missing

    def _sop(self, now: datetime) -> list[Effect]:
        if self.state is not State.EXIT_CHECK or self.sop_missing():
            return []
        return self._go(now, State.OPENING)

    def recheck(self, now: datetime) -> list[Effect]:
        """Look at the visit again: the missing readings or QC were recorded meanwhile; or, after
        QTY_MISMATCH, count again (a typo, cylinders still being loaded)."""
        if self.state is not State.HOLD or self.hold not in RECHECKS:
            return []
        if self.hold == "QTY_MISMATCH":
            self.hold = self.resume = self.exit_qty = None
            return self._go(now, State.EXIT_CHECK, "RECOUNT")
        self.hold = self.resume = self.visit = None
        return self._go(now, State.VISIT_CHECK, "RECHECK")

    def _identify(self, now: datetime, final: bool) -> list[Effect]:
        if self.rules.exit_plate_check:
            return super()._identify(now, final)
        tag, plate = self.rfid_vehicle, self.plate_vehicle
        agreed = tag is not None and plate is not None and tag.id == plate.id
        if tag and not agreed and not final and not self._settled(now):
            return []
        if tag and self._several() and not agreed:
            return self._which_truck(now)
        if tag:
            self.plate_by_tag = True  # the tag's plate shown, and photographed (evidence.py)
            return self._identified(now, tag, said=(True, None))
        if not final:
            return []
        if plate:  # the plate only names the vehicle; the gate keeper allows it or not
            return self._identified(now, plate, "RFID_MISSING", said=(False, None))
        if self.state is State.HOLD:
            return []
        return [Say("rfid_tidak_valid"), *self._stop(now, "VEHICLE_UNKNOWN", None)]

    def _reads_plate(self) -> bool:
        return self.rules.exit_plate_check

    def _strict(self, code: str) -> bool:
        plate_ignored = code == "RFID_MISSING" and not self.rules.exit_plate_check
        return plate_ignored or super()._strict(code)

    def _after_identity(self) -> State:
        return State.VISIT_CHECK

    def _refused(self, vehicle: VehicleRef) -> str | None:
        return None  # blocked or its company Nonaktif while inside, KIR expired: it has to get out

    def _entering(self, to: State) -> list[Effect]:
        if to is State.VISIT_CHECK and self.vehicle is not None:
            return [LoadVisit(self.vehicle)]
        if to is State.OPENING:  # SOP: the GI was recorded on the visit, no transaction here
            qty = None if self.rules.sop_exit else self.exit_qty
            return [CloseVisit(self.visit, qty, tuple(self.flags))]
        return []

    def _reset(self) -> None:
        super()._reset()
        self.visit, self.exit_qty = None, None
