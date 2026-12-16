"""Lane OUT (SPEC-EDGE §4.2): the vehicle leaving, as a state machine with no I/O. It is identified
as at lane IN; then its open visit must show what happened inside: the unloading readings (skid
tank) or the QC sampling (agent truck). The gate keeper enters the amount for the Good Received /
Good Issue; an agent truck's filled cylinders must match its LO."""

from dataclasses import dataclass
from datetime import datetime

from spbe_edge.orchestrator.lane_in import (
    CloseVisit,
    Effect,
    LaneIn,
    LoadVisit,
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
        if self.flow == "DISPATCH" and doc_qty is not None and self.exit_qty != doc_qty:
            return self._stop(now, "QTY_MISMATCH", State.OPENING)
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

    def _after_identity(self) -> State:
        return State.VISIT_CHECK

    def _refused(self, vehicle: VehicleRef) -> str | None:
        return None  # blocked while inside, or its KIR expired: it still has to get out

    def _entering(self, to: State) -> list[Effect]:
        if to is State.VISIT_CHECK and self.vehicle is not None:
            return [LoadVisit(self.vehicle)]
        if to is State.OPENING:
            return [CloseVisit(self.visit, self.exit_qty, tuple(self.flags))]
        return []

    def _reset(self) -> None:
        super()._reset()
        self.visit, self.exit_qty = None, None
