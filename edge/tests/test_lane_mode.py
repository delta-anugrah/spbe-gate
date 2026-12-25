"""A lane's gate mode (migration 0037): on MANUAL an idle lane takes a tag or the loop only in the
window the gate keeper's "Mulai scan" opens; a pass in hand is never touched; the mode is kept on
the PC (orchestrator/controller.py, api/lanes.py)."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_api_lanes import CFG, SEED_DAY, Gate, gate  # noqa: F401 (the fixture)
from test_gate_portal import OUTSIDE

from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.orchestrator.controller import SCAN_WINDOW, LaneController, Refused
from spbe_edge.orchestrator.lane_in import State
from spbe_edge.topics import LoopState

Sessions = async_sessionmaker[AsyncSession]


async def manual(db: Sessions) -> tuple[LaneController, FakeClock]:
    clock = FakeClock(SEED_DAY)
    lane = LaneController(CFG.lanes[0], CFG, db, Bus(), clock)  # IN-1, a loop of its own
    await lane.set_mode("MANUAL")
    return lane, clock


async def test_a_manual_lane_ignores_a_tag_and_the_loop_while_idle(db: Sessions) -> None:
    lane, clock = await manual(db)

    await lane.rfid(OUTSIDE)  # a truck passing by, in view of the antenna
    await lane._loop(LoopState(ts=clock.now(), state="occupied"))

    assert lane.machine.state is State.IDLE and lane.attempt_id is None
    assert (lane.snapshot().mode, lane.snapshot().scan_left_s) == ("MANUAL", None)


async def test_mulai_scan_then_a_tag_starts_the_pass_and_closes_the_window(db: Sessions) -> None:
    lane, clock = await manual(db)

    await lane.start_scan()
    open_for = lane.snapshot().scan_left_s
    await clock.advance(SCAN_WINDOW.total_seconds() - 1)
    await lane.rfid(OUTSIDE)

    assert open_for == SCAN_WINDOW.total_seconds()
    assert lane.machine.state is State.IDENTIFYING and lane.snapshot().scan_left_s is None


async def test_the_window_runs_out_silently_and_the_lane_stays_idle(db: Sessions) -> None:
    lane, clock = await manual(db)
    await lane.start_scan()

    await clock.advance(SCAN_WINDOW.total_seconds())
    await lane.rfid(OUTSIDE)

    assert lane.machine.state is State.IDLE and lane.snapshot().scan_left_s is None


async def test_a_cancelled_window_takes_no_tag(db: Sessions) -> None:
    lane, _ = await manual(db)
    await lane.start_scan()

    await lane.cancel_scan()
    await lane.rfid(OUTSIDE)

    assert lane.machine.state is State.IDLE


async def test_a_pass_in_hand_goes_on_whatever_the_mode(db: Sessions) -> None:
    clock = FakeClock(SEED_DAY)
    lane = LaneController(CFG.lanes[0], CFG, db, Bus(), clock)
    await lane.rfid(OUTSIDE)  # AUTO: the pass starts

    attempt = lane.attempt_id
    await lane.set_mode("MANUAL")
    await lane.rfid(OUTSIDE)  # the same truck read again mid-pass: taken as on AUTO
    going_on = (lane.machine.state, lane.attempt_id)
    await lane.leave()  # through or backed out: the next one waits for "Mulai scan"
    await lane.rfid(OUTSIDE)

    assert going_on == (State.IDENTIFYING, attempt) and attempt is not None
    assert lane.machine.state is State.IDLE


async def test_mulai_scan_is_refused_on_auto_and_on_a_busy_lane(db: Sessions) -> None:
    clock = FakeClock(SEED_DAY)
    lane = LaneController(CFG.lanes[0], CFG, db, Bus(), clock)
    with pytest.raises(Refused) as auto:
        await lane.start_scan()
    await lane.rfid(OUTSIDE)
    await lane.set_mode("MANUAL")
    with pytest.raises(Refused) as busy:
        await lane.start_scan()

    assert (auto.value.reason, busy.value.reason) == ("NOT_MANUAL", "LANE_BUSY")


async def test_the_mode_is_kept_over_a_restart_and_defaults_to_auto(db: Sessions) -> None:
    other = LaneController(CFG.lanes[1], CFG, db, Bus(), FakeClock(SEED_DAY))
    await manual(db)  # IN-1 set to MANUAL

    restarted = LaneController(CFG.lanes[0], CFG, db, Bus(), FakeClock(SEED_DAY))
    await restarted.load_mode()
    await other.load_mode()

    assert (restarted.mode, other.mode) == ("MANUAL", "AUTO")


async def test_a_restart_mid_window_comes_back_manual_with_the_window_closed(
    db: Sessions,
) -> None:
    lane, _ = await manual(db)
    await lane.start_scan()  # the edge restarts before the tag comes

    restarted = LaneController(CFG.lanes[0], CFG, db, Bus(), FakeClock(SEED_DAY))
    await restarted.rfid(OUTSIDE)  # the first tag after the restart, before any tick read the mode

    assert (restarted.mode, restarted.snapshot().scan_left_s) == ("MANUAL", None)
    assert restarted.machine.state is State.IDLE


async def test_a_truck_parked_in_view_starts_nothing_once_the_lane_is_manual(
    db: Sessions,
) -> None:
    lane, clock = await manual(db)

    for _ in range(3):  # its tag read again and again, the loop under it
        await lane.rfid(OUTSIDE)
        await lane._loop(LoopState(ts=clock.now(), state="occupied"))
        await clock.advance(1)

    assert lane.machine.state is State.IDLE and lane.attempt_id is None


async def test_mulai_scan_is_refused_while_the_portals_other_lane_has_a_truck(
    db: Sessions,
) -> None:
    clock, bus = FakeClock(SEED_DAY), Bus()
    lane_in, lane_out = (LaneController(ln, CFG, db, bus, clock) for ln in CFG.lanes)
    lane_in.portal, lane_out.portal = [lane_out], [lane_in]
    await lane_in.rfid(OUTSIDE)  # AUTO lane IN has its truck
    await lane_out.set_mode("MANUAL")

    with pytest.raises(Refused) as busy:
        await lane_out.start_scan()
    await lane_in.leave()
    await lane_out.start_scan()  # free again

    assert busy.value.reason == "SCAN_PORTAL_BUSY" and lane_out.snapshot().scan_left_s == 15


async def test_the_mode_route_validates_and_answers_the_snapshot(
    gate: Gate,  # noqa: F811 (the fixture)
) -> None:
    http = gate.http
    bad = await http.put("/api/lanes/IN-1/mode", json={"mode": "SOMETIMES"})
    auto = await http.post("/api/lanes/IN-1/scan")
    set_ = await http.put("/api/lanes/IN-1/mode", json={"mode": "MANUAL"})
    scan = await http.post("/api/lanes/IN-1/scan")
    closed = await http.delete("/api/lanes/IN-1/scan")
    unknown = await http.post("/api/lanes/NOPE/scan")

    assert bad.status_code == 422 and unknown.status_code == 404
    assert (auto.status_code, auto.json()["detail"]) == (409, {"reason": "NOT_MANUAL"})
    assert set_.json()["mode"] == "MANUAL", set_.text
    assert scan.json().get("scan_left_s") == 15, scan.text
    assert closed.json()["scan_left_s"] is None
