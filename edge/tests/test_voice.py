"""Gate voice clips (spec 2026-12-16-suara-gate-design.md): what each lane decision says, once per
attempt, behind its Setelan Gate switch; where it plays; the gate speaker's queue."""

import asyncio
import json
import time
import uuid
from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
from helpers import ListSource, Scripted
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_api_lanes import (  # noqa: F401 (fixture)
    CFG,
    SCRIPT,
    SEED_DAY,
    SKID_TAG,
    Gate,
    enroll,
    faces,
    gate,
)
from test_lane_in import AMT, SKID, SPA, at, identified, lane
from test_lane_out import UNLOADED
from test_lane_out import lane as lane_out
from test_lane_sop import AMT as SOP_AMT
from test_lane_sop import ON as SOP_ON
from test_lane_sop import SKID as SOP_SKID
from test_lane_sop import SOP, TRUCK
from test_lane_sop import at as sop_at
from test_lane_sop import identified as sop_identified
from test_lane_sop import state as sop_state

from spbe_edge.api import lanes as lanes_api
from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.config import SpeakerConfig
from spbe_edge.db import models as m
from spbe_edge.devices import speaker as speaker_mod
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.devices.speaker import GateSpeaker
from spbe_edge.orchestrator.controller import (
    RETRY_DOC,
    RETRY_FACE,
    RETRY_IDENTITY,
    LaneController,
)
from spbe_edge.orchestrator.lane_in import (
    SPELL,
    Effect,
    LaneIn,
    Rules,
    Say,
    State,
    VehicleRef,
    _spelled,
)
from spbe_edge.topics import AnprRead, FaceResult
from spbe_edge.vision.anpr.plate_rules import normalize

CLIP_FILES = {p.stem for p in speaker_mod.CLIPS.glob("*.wav")}


def said(*effects: Iterable[Effect]) -> list[str]:
    """The step clips; a spelled plate (eja_*) is `spelled`'s."""
    return [c for c in clips(*effects) if not c.startswith(f"{SPELL}_")]


def clips(*effects: Iterable[Effect]) -> list[str]:
    return [e.clip for batch in effects for e in batch if isinstance(e, Say)]


def spelled(*effects: Iterable[Effect]) -> list[str]:
    return [c for c in clips(*effects) if c.startswith(f"{SPELL}_")]


# --- what each decision says (the state machine) ------------------------------------------------


def test_a_clean_pass_says_every_step_valid_then_the_gate() -> None:
    g = lane()
    out = [g.arrive(at(0)), g.rfid(at(0.3), "E1", SKID), g.plate(at(0.8), SKID.plate, SKID)]
    out += [g.documents(at(1)), g.number(at(1), SPA), g.face(at(2), "MATCH", AMT)]
    out += [g.checklist(at(5), apd_ok=True, seal_ok=True, qty_ok=None)]
    out += [g.opened(at(5.1), uuid.uuid4()), g.leave(at(9))]

    assert said(*out) == [
        "rfid_valid",
        "plat_valid",
        "dokumen_valid",
        "wajah_valid",
        "apd_lengkap",
        "gerbang_terbuka",
        "gerbang_tertutup",
    ]
    assert set(said(*out)) <= CLIP_FILES  # every clip has its wav


def test_warn_mode_never_says_valid_for_a_step_that_passed_with_a_flag() -> None:
    tag_only = lane("warn")
    tag_only.arrive(at(0))
    tag_only.rfid(at(0.3), "E1", SKID)
    no_plate = tag_only.tick(at(7))  # identify_s: the tag's plate stands in, as if read
    plate_only = lane("warn")
    plate_only.arrive(at(0))
    plate_only.plate(at(0.3), SKID.plate, SKID)
    no_tag = plate_only.tick(at(7))  # RFID_MISSING, flagged
    both = lane("warn")
    both.arrive(at(0))
    both.rfid(at(0.3), "E1", SKID)
    both.plate(at(0.5), "D 1 X", replace(SKID, id=uuid.uuid4()))
    mismatch = both.tick(at(7))

    assert (said(no_plate), tag_only.flags) == (["rfid_valid", "plat_valid"], [])
    assert (said(no_tag), plate_only.flags) == (
        ["rfid_tidak_valid", "plat_valid"],
        ["RFID_MISSING"],
    )
    assert said(mismatch) == ["rfid_tidak_valid", "plat_tidak_terbaca"]


def test_a_face_that_did_not_match_or_named_nobody_is_never_valid() -> None:
    warned = lane("warn")
    identified(warned)
    warned.number(at(1), SPA)
    no_match = warned.face(at(2), "NO_MATCH", None)  # warn: flagged, on to the checklist
    nobody = lane()
    identified(nobody)
    nobody.number(at(1), SPA)
    no_row = nobody.face(at(2), "MATCH", None)  # a match whose crew row is gone

    assert said(no_match) == ["wajah_tidak_terdaftar"] and warned.flags == ["FACE_MISMATCH"]
    assert said(no_row) == []


def test_a_substitute_crew_is_never_valid() -> None:
    held = at_checklist_or_hold(SOP_ON)
    unnamed = at_checklist_or_hold(SOP)

    assert said(held) == ["wajah_tidak_cocok"] and "wajah_valid" not in said(held)
    assert said(unnamed) == ["wajah_tidak_terdaftar"]  # crew check off: as a face nobody knows


def at_checklist_or_hold(rules: Rules) -> list[Effect]:
    g = LaneIn(rules)
    sop_identified(g, SOP_SKID)
    return g.face(sop_at(1), "MATCH", SOP_AMT, substitute=True)


def test_document_clips_follow_the_typed_number_and_none_with_the_check_off() -> None:
    g = lane()
    identified(g)
    bad = g.number(at(1), None)  # no live document by that number: DOC_NOT_FOUND
    good = g.number(at(2), SPA)  # retyped from the hold
    off = lane()
    off.rules = replace(off.rules, doc_check=False)
    skipped = [
        off.arrive(at(0)),
        off.rfid(at(0.3), "E1", SKID),
        off.plate(at(0.5), SKID.plate, SKID),
    ]

    assert (said(bad), said(good)) == (["dokumen_tidak_valid"], ["dokumen_valid"])
    assert not any(c.startswith("dokumen") for c in said(*skipped))


def test_an_unknown_vehicle_is_not_valid_and_a_blocked_one_says_nothing() -> None:
    unknown = lane()
    unknown.arrive(at(0))
    nobody = unknown.tick(at(7))
    blocked = lane()
    blocked.arrive(at(0))
    blocked.rfid(at(0.3), "E1", replace(SKID, blocked=True))
    refused = blocked.plate(at(0.5), SKID.plate, replace(SKID, blocked=True))

    assert said(nobody) == ["rfid_tidak_valid", "plat_tidak_terbaca"]
    assert said(refused) == [] and blocked.hold == "VEHICLE_BLOCKED"


def test_lane_out_says_the_identity_and_the_gate() -> None:
    g = lane_out()
    out = [g.arrive(at(0)), g.rfid(at(0.3), "E1", SKID), g.plate(at(0.8), SKID.plate, SKID)]
    out += [g.visit_found(at(1), UNLOADED), g.exit(at(5), 14950), g.opened(at(5.1), UNLOADED.id)]
    out += [g.leave(at(9))]

    assert said(*out) == [
        "rfid_valid",
        "plat_valid",
        "gerbang_terbuka",
        "gerbang_tertutup",
    ]


def at_checklist(rules: Rules, vehicle: VehicleRef, facility_ready: bool = True) -> LaneIn:
    g = LaneIn(rules)
    g.facility_ready = facility_ready
    sop_identified(g, vehicle)
    g.face(sop_at(1), "MATCH", SOP_AMT)
    assert sop_state(g) is State.CHECKLIST
    return g


def test_apd_is_said_when_the_checklist_passes_it_and_before_the_gate_opens() -> None:
    g = at_checklist(SOP, SOP_SKID)
    passed = g.checklist(sop_at(2), apd_ok=True, seal_ok=None, qty_ok=None)
    opened = g.opened(sop_at(3), uuid.uuid4())

    assert said(passed, opened) == ["apd_lengkap", "gerbang_terbuka"]


def test_a_failed_apd_says_nothing_and_a_failed_seal_still_says_the_apd_was_complete() -> None:
    bad_apd = at_checklist(SOP, SOP_SKID)
    nothing = bad_apd.checklist(sop_at(2), apd_ok=False, seal_ok=None, qty_ok=None)
    bad_seal = at_checklist(replace(SOP, cargo_check=True), SOP_SKID)
    apd_only = bad_seal.checklist(sop_at(2), apd_ok=True, seal_ok=False, qty_ok=None)

    assert (said(nothing), sop_state(bad_apd)) == ([], State.REJECTED)
    assert (said(apd_only), sop_state(bad_seal)) == (["apd_lengkap"], State.REJECTED)


def test_the_facility_is_said_when_it_is_ready_at_the_checklist_between_apd_and_gate() -> None:
    g = at_checklist(SOP_ON, SOP_SKID)  # facility_check on, the Manager's switch ready
    passed = g.checklist(sop_at(2), apd_ok=True, seal_ok=None, qty_ok=None)
    opened = g.opened(sop_at(3), uuid.uuid4())

    assert said(passed, opened) == ["apd_lengkap", "fasilitas_bongkar_siap", "gerbang_terbuka"]


def test_the_facility_is_said_once_when_the_manager_marks_it_ready_during_the_wait() -> None:
    g = at_checklist(SOP_ON, SOP_SKID, facility_ready=False)
    waiting = g.checklist(sop_at(2), apd_ok=True, seal_ok=None, qty_ok=None)
    still = g.facility(sop_at(3), ready=False)
    ready = g.facility(sop_at(4), ready=True)
    opened = g.opened(sop_at(5), uuid.uuid4())
    polled = g.facility(sop_at(6), ready=True)  # the lane looks again: nothing left to say

    assert (g.hold, sop_state(g)) == (None, State.PASSING)
    assert said(waiting) == ["apd_lengkap"] and said(still) == []  # waiting says no facility clip
    assert said(ready, opened) == ["fasilitas_bongkar_siap", "gerbang_terbuka"]
    assert said(polled) == []


def test_an_allow_from_the_facility_wait_says_nothing_about_the_facility() -> None:
    g = at_checklist(SOP_ON, SOP_SKID, facility_ready=False)
    g.checklist(sop_at(2), apd_ok=True, seal_ok=None, qty_ok=None)
    allowed = g.override(sop_at(3), "allow", "fasilitas dicek manual")

    assert said(allowed) == [] and sop_state(g) is State.OPENING


def test_the_apd_tick_is_said_at_the_checklist_only() -> None:
    early = LaneIn(SOP)
    sop_identified(early, SOP_SKID)  # at the face check: no box to tick yet
    g = at_checklist(SOP, SOP_SKID)
    ticked = g.apd(sop_at(2))
    g.checklist(sop_at(3), apd_ok=True, seal_ok=None, qty_ok=None)

    assert said(early.apd(sop_at(1))) == [] and said(ticked) == ["apd_lengkap"]
    assert said(g.apd(sop_at(4))) == [] and sop_state(g) is State.OPENING  # past it: nothing


def test_the_facility_is_said_when_the_manager_marks_it_ready_before_the_checklist() -> None:
    g = at_checklist(SOP_ON, SOP_SKID, facility_ready=False)
    pressed = g.facility(sop_at(2), ready=True)
    polled = g.facility(sop_at(3), ready=True)  # read again: no new press
    already = at_checklist(SOP_ON, SOP_SKID)  # ready before the truck came: said at the checklist
    no_press = already.facility(sop_at(2), ready=True)
    truck = at_checklist(SOP_ON, TRUCK, facility_ready=False)

    assert (said(pressed), said(polled), said(no_press)) == (["fasilitas_bongkar_siap"], [], [])
    assert said(truck.facility(sop_at(2), ready=True)) == []
    assert sop_state(g) is State.CHECKLIST  # the press alone opens nothing


def test_no_facility_clip_for_an_agent_truck_or_with_the_check_off() -> None:
    for rules, vehicle in ((SOP_ON, TRUCK), (SOP, SOP_SKID)):
        g = at_checklist(rules, vehicle, facility_ready=False)
        passed = g.checklist(sop_at(2), apd_ok=True, seal_ok=None, qty_ok=None)
        assert said(passed) == ["apd_lengkap"] and sop_state(g) is State.OPENING


# --- once per attempt, behind its switch, to the right player (the controller) -------------------


class FakeSpeaker:
    def __init__(self) -> None:
        self.clips: list[str] = []

    def say(self, clip: str) -> None:
        self.clips.append(clip)

    async def run(self) -> None:  # start_lanes runs it like the real one
        return None


def controller(speaker: FakeSpeaker | None = None) -> LaneController:
    clock = FakeClock(datetime(2026, 12, 16, tzinfo=UTC))
    sessions = cast(async_sessionmaker[AsyncSession], None)  # _speak touches no DB
    return LaneController(CFG.lanes[0], CFG, sessions, Bus(), clock, speaker)


def test_a_clip_is_said_once_per_attempt_and_seq_never_repeats() -> None:
    started_ms = int(time.time() * 1000)
    c = controller()
    first, second = uuid.uuid4(), uuid.uuid4()
    for clip in ["wajah_tidak_terdaftar", "wajah_tidak_terdaftar", "wajah_valid"]:  # a retry
        c._speak(first, clip)
    c._speak(second, "wajah_tidak_terdaftar")  # the next vehicle hears it again
    time.sleep(0.01)  # a restart takes seconds; a burst runs seq a few ms ahead of the clock
    restarted = controller()  # a new edge process: its seq still above the old one's
    restarted._speak(first, "gerbang_terbuka")

    voice = c.snapshot().voice
    assert [(v.clip, v.attempt_id) for v in voice] == [
        ("wajah_tidak_terdaftar", first),
        ("wajah_valid", first),
        ("wajah_tidak_terdaftar", second),
    ]
    seqs = [v.seq for v in voice] + [restarted.snapshot().voice[0].seq]
    assert started_ms <= seqs[0] and seqs == sorted(set(seqs))  # strictly increasing
    assert seqs[-1] < 2**53  # a JS number holds it exactly
    assert c.snapshot().voice == voice  # a poll changes nothing


def test_the_snapshot_keeps_the_last_forty_clips() -> None:
    c = controller()
    for _ in range(45):
        c._speak(uuid.uuid4(), "gerbang_terbuka")

    seqs = [v.seq for v in c.snapshot().voice]
    assert len(seqs) == 40 and seqs == sorted(set(seqs)) and seqs[-1] - seqs[0] >= 39


def test_a_switch_off_says_nothing_of_its_step() -> None:
    c = controller()
    c._voice_on = {"voice_rfid": False, "voice_plate": True, "voice_doc": True}
    attempt = uuid.uuid4()
    for clip in ["rfid_valid", "plat_valid", "dokumen_valid"]:
        c._speak(attempt, clip)

    assert [v.clip for v in c.snapshot().voice] == ["plat_valid", "dokumen_valid"]


def test_the_apd_and_facility_switches_silence_only_their_own_clip() -> None:
    attempt = uuid.uuid4()
    for off, kept in (
        ("voice_apd", ["fasilitas_bongkar_siap", "gerbang_terbuka"]),
        ("voice_facility", ["apd_lengkap", "gerbang_terbuka"]),
    ):
        c = controller()
        c._voice_on = {"voice_apd": off != "voice_apd", "voice_facility": off != "voice_facility"}
        for clip in ["apd_lengkap", "fasilitas_bongkar_siap", "gerbang_terbuka"]:
            c._speak(attempt, clip)
        assert [v.clip for v in c.snapshot().voice] == kept

    unread = controller()  # no switches read yet (or a key missing): on
    for clip in ["apd_lengkap", "apd_lengkap", "fasilitas_bongkar_siap"]:  # once per attempt
        unread._speak(attempt, clip)
    assert [v.clip for v in unread.snapshot().voice] == ["apd_lengkap", "fasilitas_bongkar_siap"]


def test_the_snapshot_says_when_a_plate_reread_or_a_face_rescan_is_taken() -> None:
    c = controller()  # CFG: warn mode
    g = c.machine
    idle = c.snapshot()
    g.arrive(at(0))
    g.rfid(at(0.3), "E1", SKID)
    g.tick(at(10))  # the tag's plate stands in: nothing to read again
    tag_only = c.snapshot()
    g.number(at(11), SPA)
    g.face(at(12), "NO_MATCH", None)  # warn: flagged, on to the checklist
    both = c.snapshot()

    assert (idle.plate_reread, idle.face_rescan) == (False, False)
    assert (tag_only.state, tag_only.plate_reread, tag_only.face_rescan) == (
        State.DOC_CHECK,
        False,
        False,
    )
    assert (both.state, both.plate_reread, both.face_rescan) == (State.CHECKLIST, False, True)


def test_the_voice_epoch_is_one_id_per_edge_process() -> None:
    a, b = controller(), controller()
    epoch = a.snapshot().voice_epoch

    assert len(epoch) == 32 and int(epoch, 16) >= 0  # uuid4 hex
    assert a.snapshot().voice_epoch == epoch == b.snapshot().voice_epoch  # every lane, every poll


async def test_a_typed_plate_says_a_failed_identity_again_an_anpr_read_does_not(
    db: async_sessionmaker[AsyncSession],
) -> None:
    cfg = CFG.model_copy(update={"site": CFG.site.model_copy(update={"enforcement": "block"})})
    clock = FakeClock(SEED_DAY)
    async with db() as s, s.begin():  # the voice switches on
        s.add_all(m.GateSetting(key=k, enabled=True) for k in m.GATE_SWITCHES)
    c = LaneController(cfg.lanes[0], cfg, db, Bus(), clock)
    unknown = normalize("D 8123 ABC")  # the agent truck's plate on the skid tank's tag
    assert unknown is not None

    await c.arrive()
    await c.rfid(SKID_TAG)
    await c.plate(unknown)  # another vehicle's plate, or none known: spelled (voice_plate_spell)
    await clock.advance(2)
    await c.tick()  # identify_s gone: PLATE_RFID_MISMATCH
    await c.plate(unknown)  # the ANPR again: not the gate keeper, nothing said again
    await c.plate(unknown, typed=True)  # the gate keeper's own retry: heard again, not spelled

    assert (c.machine.state.name, c.machine.hold) == ("HOLD", "PLATE_RFID_MISMATCH")
    assert [v.clip for v in c.snapshot().voice] == [
        *("eja_d", "eja_jeda", "eja_8", "eja_1", "eja_2", "eja_3"),
        *("eja_jeda", "eja_a", "eja_b", "eja_c"),
        "rfid_tidak_valid",
        "plat_tidak_terbaca",
        "rfid_tidak_valid",
        "plat_tidak_terbaca",
    ]


async def test_the_snapshot_says_who_read_the_plate_backup_the_local_anpr_or_nobody(
    db: async_sessionmaker[AsyncSession],
) -> None:
    clock = FakeClock(SEED_DAY)
    c = LaneController(CFG.lanes[0], CFG, db, Bus(), clock)

    def read(raw: str) -> AnprRead:
        return AnprRead(
            ts=clock.now(), plate="B 9123 KXA", conf=0.0, raw_text=raw, attempt_id=c.attempt_id
        )

    await c.arrive()
    assert c.snapshot().plate_source is None  # nothing read yet
    await c._anpr(read("claude:B9123KXA"))
    assert (c.snapshot().plate, c.snapshot().plate_source) == ("B 9123 KXA", "backup")
    await c._anpr(read("B9123KXA"))
    assert c.snapshot().plate_source == "local"
    typed = normalize("B 9123 KXA")
    assert typed is not None
    await c.plate(typed, typed=True)
    assert c.snapshot().plate_source is None  # typed by the gate keeper


def test_a_retry_may_say_only_a_failure_again() -> None:
    for retry in (RETRY_IDENTITY, RETRY_DOC, RETRY_FACE):
        assert retry and not any(c.endswith("_valid") and "tidak" not in c for c in retry)
        assert retry <= CLIP_FILES


@pytest.mark.parametrize(
    ("crew_check", "hold", "named"),
    [(True, "CREW_SUBSTITUTE", "DRV-001"), (False, "FACE_MISMATCH", None)],
)
async def test_a_crew_of_another_company_never_gets_the_truck_in(
    db: async_sessionmaker[AsyncSession], crew_check: bool, hold: str, named: str | None
) -> None:
    async with db() as s, s.begin():
        s.add(m.GateSetting(key="crew_check", enabled=crew_check))
        outsider = await s.scalar(select(m.Crew.id).where(m.Crew.code == "DRV-001"))
    cfg = CFG.model_copy(update={"site": CFG.site.model_copy(update={"enforcement": "block"})})
    clock = FakeClock(SEED_DAY)
    c = LaneController(cfg.lanes[0], cfg, db, Bus(), clock)
    plate = normalize("B 9123 KXA")
    assert plate is not None
    await c.arrive()
    await c.rfid(SKID_TAG)
    await c.plate(plate)
    assert c.machine.state.name == "FACE_CHECK" and c.attempt_id is not None

    await c.face(
        FaceResult(
            ts=clock.now(),
            attempt_id=c.attempt_id,
            reason="MATCH",
            crew_id=outsider,
            score=0.8,
            live_score=0.9,
            outsider=True,
        )
    )

    crew = c.snapshot().crew
    assert (c.machine.state.name, c.machine.hold) == ("HOLD", hold)
    assert (crew.code if crew else None) == named


async def test_a_number_or_face_retried_says_its_failure_again_and_nothing_else_does(
    db: async_sessionmaker[AsyncSession],
) -> None:
    async with db() as s, s.begin():  # every optional check on, as the API tests run
        on = (k for k in m.GATE_SWITCHES if k != "voice_plate_spell")  # the steps, no spelling
        s.add_all(m.GateSetting(key=k, enabled=True) for k in on)
    cfg = CFG.model_copy(update={"site": CFG.site.model_copy(update={"enforcement": "block"})})
    clock = FakeClock(SEED_DAY)
    c = LaneController(cfg.lanes[0], cfg, db, Bus(), clock)
    plate = normalize("B 9123 KXA")
    assert plate is not None

    def no_match() -> FaceResult:
        assert c.attempt_id is not None
        return FaceResult(
            ts=clock.now(),
            attempt_id=c.attempt_id,
            reason="NO_MATCH",
            crew_id=None,
            score=0.1,
            live_score=0.9,
        )

    await c.arrive()
    await c.rfid(SKID_TAG)
    await c.plate(plate)  # the ANPR reads it again: nothing new said
    await c.plate(plate)
    await c.document("SPA", "SPA-2026-00123")  # a typo: DOC_NOT_FOUND
    await c.tick()  # a poll, a tick: nothing said again
    await c.document("SPA", "SPA-2026-00124")  # retyped, still wrong: heard again
    await c.document("SPA", "SPA-2026-000123")
    assert (c.machine.state.name, c.machine.hold) == ("FACE_CHECK", None)
    await c.face(no_match())  # FACE_MISMATCH holds
    assert (c.machine.state.name, c.machine.hold) == ("HOLD", "FACE_MISMATCH")
    await c.face(no_match())  # a late duplicate answer: ignored
    await c.tick()
    held = c.machine.hold
    await c.retry_face()  # still not him: heard again
    await c.face(no_match())

    assert held == "FACE_MISMATCH"
    assert [v.clip for v in c.snapshot().voice] == [
        "rfid_valid",
        "plat_valid",
        "dokumen_tidak_valid",
        "dokumen_tidak_valid",
        "dokumen_valid",
        "wajah_tidak_terdaftar",
        "wajah_tidak_terdaftar",
    ]


@pytest.mark.parametrize(
    ("output", "on_gate"), [("tablet", []), ("gate", ["plat_valid"]), ("both", ["plat_valid"])]
)
def test_the_gate_speaker_plays_only_for_gate_or_both(output: Any, on_gate: list[str]) -> None:
    speaker = FakeSpeaker()
    c = controller(speaker)
    c.audio_output = output
    c._speak(uuid.uuid4(), "plat_valid")

    assert speaker.clips == on_gate
    assert c.snapshot().audio_output == output and len(c.snapshot().voice) == 1


async def test_a_pass_through_the_api_shows_its_clips_and_plays_them_at_the_gate(
    gate: Gate,  # noqa: F811 (the fixture)
    db: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    speaker = FakeSpeaker()
    monkeypatch.setattr(lanes_api, "GateSpeaker", lambda _cfg: speaker)  # lanes start lazily
    async with db() as s, s.begin():
        s.add(m.AudioOutput(output="both"))
    await enroll(gate, "AMT-001")
    gate.camera.play(faces(30))
    await gate.post("arrive")
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "B 9123 KXA"})
    await gate.paper(SKID_TAG)
    await gate.until("CHECKLIST")
    await gate.post("checklist", {"apd_ok": True, "seal_ok": True})
    idle = await gate.post("leave")
    again = (await gate.http.get("/api/v1/lanes/IN-1")).json()

    clips = [v["clip"] for v in idle["voice"]]
    assert clips == [
        "rfid_valid",
        "plat_valid",
        "dokumen_valid",
        "wajah_valid",
        "apd_lengkap",
        "gerbang_terbuka",
        "gerbang_tertutup",
    ]
    seqs = [v["seq"] for v in idle["voice"]]
    assert seqs == sorted(set(seqs))
    assert idle["audio_output"] == "both" and speaker.clips == clips
    assert {v["attempt_id"] for v in idle["voice"]} == {idle["voice"][0]["attempt_id"]}
    assert again["voice"] == idle["voice"] and speaker.clips == clips  # a poll says nothing new


def heard(snapshot: dict[str, Any]) -> list[str]:
    return [v["clip"] for v in snapshot["voice"]]


async def test_a_refused_checklist_says_nothing_and_the_saved_one_says_the_apd_once(
    gate: Gate,  # noqa: F811 (the fixture)
) -> None:
    await gate.post("arrive")  # no crew enrolled: warn mode flags it, so the opening needs a note
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "B 9123 KXA"})
    await gate.paper(SKID_TAG)
    await gate.until("CHECKLIST")
    refused = await gate.http.post(
        "/api/v1/lanes/IN-1/checklist", json={"apd_ok": True, "seal_ok": True}
    )
    waiting = (await gate.http.get("/api/v1/lanes/IN-1")).json()
    saved = await gate.post(
        "checklist", {"apd_ok": True, "seal_ok": True, "notes": "awak belum rekam wajah"}
    )
    polled = (await gate.http.get("/api/v1/lanes/IN-1")).json()

    assert refused.status_code == 422 and "apd_lengkap" not in heard(waiting)
    assert (
        heard(saved)[-2:] == ["apd_lengkap", "gerbang_terbuka"]
        and heard(saved).count("apd_lengkap") == 1
    )
    assert heard(polled) == heard(saved)


async def test_a_failed_apd_through_the_api_says_nothing(
    gate: Gate,  # noqa: F811 (the fixture)
) -> None:
    await gate.post("arrive")
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "B 9123 KXA"})
    await gate.paper(SKID_TAG)
    await gate.until("CHECKLIST")
    rejected = await gate.post("checklist", {"apd_ok": False, "seal_ok": True})

    assert rejected["state"] == "REJECTED"
    assert not {"apd_lengkap", "fasilitas_bongkar_siap", "gerbang_terbuka"} & set(heard(rejected))


@pytest.mark.parametrize("ready_first", [True, False])
async def test_a_skid_tank_hears_the_facility_when_it_is_ready_in_either_path(
    gate: Gate,  # noqa: F811 (the fixture)
    db: async_sessionmaker[AsyncSession],
    ready_first: bool,
) -> None:
    async with db() as s, s.begin():
        await s.merge(m.GateSetting(key="facility_check", enabled=True))
        await s.merge(m.GateSetting(key="facility_ready", enabled=ready_first))
    await enroll(gate, "AMT-001")
    gate.camera.play(faces(30))
    await gate.post("arrive")
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "B 9123 KXA"})
    await gate.paper(SKID_TAG)
    await gate.until("CHECKLIST")
    first = await gate.post("checklist", {"apd_ok": True, "seal_ok": True})
    if not ready_first:  # the Manager's switch is off: a wait, with no facility clip yet
        assert (first["state"], first["hold"]) == ("HOLD", "FACILITY_WAIT")
        assert heard(first)[-1] == "apd_lengkap"
        async with db() as s, s.begin():
            await s.merge(m.GateSetting(key="facility_ready", enabled=True))
        await gate.post("refresh")
        first = await gate.until("PASSING")

    assert first["state"] == "PASSING"
    assert heard(first) == [
        "rfid_valid",
        "plat_valid",
        "dokumen_valid",
        "wajah_valid",
        "apd_lengkap",
        "fasilitas_bongkar_siap",
        "gerbang_terbuka",
    ]


async def test_the_apd_tick_and_the_managers_press_are_heard_at_once_and_not_again_at_the_save(
    gate: Gate,  # noqa: F811 (the fixture)
    db: async_sessionmaker[AsyncSession],
) -> None:
    async with db() as s, s.begin():
        await s.merge(m.GateSetting(key="facility_check", enabled=True))
        await s.merge(m.GateSetting(key="facility_ready", enabled=False))
    await enroll(gate, "AMT-001")
    gate.camera.play(faces(30))
    await gate.post("arrive")
    early = await gate.post("ppe")  # identifying: no box to tick, nothing said
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "B 9123 KXA"})
    await gate.paper(SKID_TAG)
    await gate.until("CHECKLIST")
    async with db() as s, s.begin():  # the Manager marks it ready (POST /api/v1/sop/facility)
        await s.merge(m.GateSetting(key="facility_ready", enabled=True))
    pressed = await gate.post("refresh")  # what the tablet calls right after the press
    ticked = await gate.post("ppe")
    retick = await gate.post("ppe")  # unticked and ticked again: said once
    saved = await gate.post("checklist", {"apd_ok": True, "seal_ok": True})

    assert "apd_lengkap" not in heard(early)
    assert (pressed["state"], heard(pressed)[-1]) == ("CHECKLIST", "fasilitas_bongkar_siap")
    assert heard(ticked)[-1] == "apd_lengkap" and heard(retick) == heard(ticked)
    assert saved["state"] == "PASSING"
    assert heard(saved)[-3:] == ["fasilitas_bongkar_siap", "apd_lengkap", "gerbang_terbuka"]
    assert heard(saved).count("apd_lengkap") == heard(saved).count("fasilitas_bongkar_siap") == 1


# --- the gate speaker ----------------------------------------------------------------------------


class FakeProc:
    def __init__(self, code: int = 0, hang: bool = False, stuck: bool = False) -> None:
        self.returncode: int | None = None
        self._code, self._hang, self._stuck = code, hang, stuck  # stuck: survives the kill
        self.killed = False

    async def communicate(self) -> tuple[bytes, bytes]:
        if self._hang:
            await asyncio.sleep(3600)
        self.returncode = self._code
        return b"", b"aplay: main:831: audio open error: No such file or directory"

    def kill(self) -> None:
        self.killed = True

    async def wait(self) -> int:
        if self._stuck:
            await asyncio.sleep(3600)
        self.returncode = -9
        return -9


def aplay_fake(monkeypatch: pytest.MonkeyPatch, procs: list[FakeProc]) -> list[tuple[str, ...]]:
    calls: list[tuple[str, ...]] = []

    async def spawn(*argv: str, **_kw: object) -> FakeProc:
        calls.append(argv)
        return procs.pop(0)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
    monkeypatch.setattr(speaker_mod, "GAP_S", 0)  # drain() only yields; the gap has its own test
    return calls


async def drain(s: GateSpeaker) -> None:
    task = asyncio.create_task(s.run())
    for _ in range(100):
        await asyncio.sleep(0)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


async def test_aplay_plays_each_clip_in_order_on_its_device(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = aplay_fake(monkeypatch, [FakeProc(), FakeProc()])
    s = GateSpeaker(SpeakerConfig(driver="aplay", device="plughw:CARD=Device"))
    s.say("rfid_valid")
    s.say("plat_valid")
    await drain(s)

    assert [c[:4] for c in calls] == [("aplay", "-q", "-D", "plughw:CARD=Device")] * 2
    assert [c[-1] for c in calls] == [
        str(speaker_mod.CLIPS / f"{c}.wav") for c in ("rfid_valid", "plat_valid")
    ]


async def test_a_full_queue_drops_the_oldest_and_a_stale_clip_is_skipped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = aplay_fake(monkeypatch, [FakeProc() for _ in range(30)])
    t = [0.0]
    s = GateSpeaker(SpeakerConfig(driver="aplay"), now=lambda: t[0])
    s.say("gerbang_terbuka")  # queued at 0, its turn 21 s later: stale
    t[0] = 21.0
    await drain(s)
    stale = list(calls)
    s.say("gerbang_tertutup")  # queued at 21, its turn 19 s later: still played
    t[0] = 40.0
    await drain(s)
    late = [Path(c[-1]).stem for c in calls]
    calls.clear()
    visit = ["rfid_valid", "plat_valid", "dokumen_valid", "wajah_valid", "gerbang_terbuka"]
    plate = ["eja_b", "eja_jeda", *["eja_1"] * 4, "eja_jeda", "eja_a", "eja_a"]  # B 1111 AA
    for clip in ["rfid_tidak_valid", *plate, *plate, *visit, "gerbang_tertutup"]:
        s.say(clip)  # 25 into a queue of 24: rfid_tidak_valid drops
    await drain(s)

    assert speaker_mod.STALE_S == 20.0 and speaker_mod.QUEUE_MAX == 24
    assert stale == [] and late == ["gerbang_tertutup"]
    assert [Path(c[-1]).stem for c in calls] == [
        *plate,
        *plate,
        *visit,
        "gerbang_tertutup",
    ]
    assert calls[0][:2] == ("aplay", "-q") and "-D" not in calls[0]  # no device: ALSA's default


async def test_a_clip_already_waiting_is_not_queued_twice_but_spelled_letters_are(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = aplay_fake(monkeypatch, [FakeProc() for _ in range(8)])
    s = GateSpeaker(SpeakerConfig(driver="aplay"))
    for clip in ["rfid_tidak_valid", "plat_tidak_terbaca", "rfid_tidak_valid", "eja_1", "eja_1"]:
        s.say(clip)
    await drain(s)
    s.say("rfid_tidak_valid")  # played already, not waiting: said again
    await drain(s)

    assert [Path(c[-1]).stem for c in calls] == [
        "rfid_tidak_valid",
        "plat_tidak_terbaca",
        "eja_1",
        "eja_1",
        "rfid_tidak_valid",
    ]


async def test_each_clip_ends_then_a_short_gap_before_the_next(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    aplay_fake(monkeypatch, [FakeProc(), FakeProc()])
    monkeypatch.setattr(speaker_mod, "GAP_S", 0.05)
    loop = asyncio.get_running_loop()
    started: list[float] = []
    spawn = asyncio.create_subprocess_exec

    async def timed(*argv: str, **kw: Any) -> Any:
        started.append(loop.time())
        return await spawn(*argv, **kw)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", timed)
    s = GateSpeaker(SpeakerConfig(driver="aplay"))
    s.say("rfid_valid")
    s.say("plat_valid")
    task = asyncio.create_task(s.run())
    await asyncio.sleep(0.2)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)

    assert len(started) == 2 and started[1] - started[0] >= 0.05


async def test_a_failing_or_hung_aplay_is_logged_once_a_minute_and_never_raises(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    hung = FakeProc(hang=True)
    aplay_fake(monkeypatch, [FakeProc(code=1), hung, FakeProc()])
    monkeypatch.setattr(speaker_mod, "PLAY_TIMEOUT_S", 0.01)
    s = GateSpeaker(SpeakerConfig(driver="aplay"))
    for clip in ["rfid_valid", "plat_valid", "dokumen_valid"]:
        s.say(clip)
    task = asyncio.create_task(s.run())
    await asyncio.sleep(0.2)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)

    warnings = [r for r in caplog.records if r.name == speaker_mod.__name__]
    assert hung.killed and len(warnings) == 1 and "aplay exit 1" in warnings[0].getMessage()


async def test_no_aplay_on_the_pc_and_the_off_driver_never_raise(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def missing(*_a: str, **_kw: object) -> FakeProc:
        raise FileNotFoundError("aplay")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", missing)
    s = GateSpeaker(SpeakerConfig(driver="aplay"))
    s.say("rfid_valid")
    await drain(s)  # logged, not raised
    off = GateSpeaker(SpeakerConfig())  # driver off: nothing queued at all
    off.say("rfid_valid")

    assert not off._queue


async def test_a_killed_aplay_that_will_not_exit_does_not_stall_the_queue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert speaker_mod.KILL_WAIT_S == 2.0
    stuck = FakeProc(hang=True, stuck=True)
    calls = aplay_fake(monkeypatch, [stuck, FakeProc()])
    monkeypatch.setattr(speaker_mod, "PLAY_TIMEOUT_S", 0.01)
    monkeypatch.setattr(speaker_mod, "KILL_WAIT_S", 0.01)
    s = GateSpeaker(SpeakerConfig(driver="aplay"))
    s.say("rfid_valid")
    s.say("plat_valid")
    task = asyncio.create_task(s.run())
    await asyncio.sleep(0.2)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)

    assert stuck.killed and len(calls) == 2  # the next clip played anyway


async def test_stopping_the_edge_mid_clip_kills_aplay(monkeypatch: pytest.MonkeyPatch) -> None:
    playing = FakeProc(hang=True)
    aplay_fake(monkeypatch, [playing])
    s = GateSpeaker(SpeakerConfig(driver="aplay"))
    s.say("gerbang_terbuka")
    task = asyncio.create_task(s.run())
    await asyncio.sleep(0.05)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)

    assert playing.killed and task.cancelled()


def test_the_off_driver_warns_once_a_minute_when_the_gate_should_play(
    caplog: pytest.LogCaptureFixture,
) -> None:
    t = [0.0]
    off = GateSpeaker(SpeakerConfig(), now=lambda: t[0])
    off.say("rfid_valid")
    off.say("plat_valid")  # same minute: quiet
    t[0] = 60.0
    off.say("dokumen_valid")

    warnings = [r.getMessage() for r in caplog.records if r.name == speaker_mod.__name__]
    assert len(warnings) == 2
    assert all("speaker off in config but audio_output=gate/both" in w for w in warnings)


async def test_the_sim_driver_logs_each_clip_where_dev_sees_it(
    caplog: pytest.LogCaptureFixture,
) -> None:
    s = GateSpeaker(SpeakerConfig(driver="sim"))
    s.say("wajah_valid")
    await drain(s)

    sim = [r for r in caplog.records if r.name == speaker_mod.__name__]
    shown = [(r.levelname, r.getMessage()) for r in sim]
    assert shown == [("WARNING", "speaker (sim): wajah_valid")]


@pytest.mark.parametrize(
    ("driver", "clip", "status", "logged"),
    [
        ("sim", "apd_lengkap", 204, ["speaker (sim): apd_lengkap"]),
        ("sim", "../../etc/passwd", 422, []),
        ("off", "rfid_valid", 409, []),
    ],
)
async def test_tes_suara_queues_only_a_known_clip_on_a_speaker_that_is_on(
    db: async_sessionmaker[AsyncSession],
    face_key: bytes,
    caplog: pytest.LogCaptureFixture,
    driver: Any,
    clip: str,
    status: int,
    logged: list[str],
) -> None:
    svc = Services(
        cfg=CFG.model_copy(update={"speaker": SpeakerConfig(driver=driver)}),
        sessions=db,
        face=Scripted(SCRIPT).engine(),
        cameras=CameraRegistry(lambda _cfg: ListSource([])),
        face_key=face_key,
    )
    transport = httpx.ASGITransport(app=create_app(svc))
    async with httpx.AsyncClient(transport=transport, base_url="http://edge") as http:
        r = await http.post("/api/v1/speaker/test", json={"clip": clip})
        await asyncio.sleep(0.05)  # the lanes' speaker task plays it
    await lanes_api.stop_lanes(svc)

    assert r.status_code == status, r.text
    assert [x.getMessage() for x in caplog.records if x.name == speaker_mod.__name__] == logged
    if status == 409:
        assert r.json()["detail"]["reason"] == "SPEAKER_OFF"


def test_every_clip_the_lanes_say_has_its_wav() -> None:
    clips = {
        "rfid_valid",
        "rfid_tidak_valid",
        "plat_valid",
        "plat_tidak_terbaca",
        "plat_tidak_terdaftar",
        "dokumen_valid",
        "dokumen_tidak_valid",
        "wajah_valid",
        "wajah_tidak_terdaftar",
        "wajah_tidak_cocok",
        "gerbang_terbuka",
        "gerbang_tertutup",
        "apd_lengkap",
        "fasilitas_bongkar_siap",
    }
    spelling = {f"{SPELL}_{c}" for c in "abcdefghijklmnopqrstuvwxyz0123456789"} | {"eja_jeda"}
    assert len(spelling) == 37
    assert clips | spelling == CLIP_FILES
    tablet = Path(__file__).parents[2] / "apps" / "web" / "public" / "suara"
    assert {p.stem for p in tablet.glob("*.mp3")} == CLIP_FILES  # the tablet's copy of each


# --- the plate spelled aloud (voice_plate_spell, migration 0021) ---------------------------------


def test_lane_in_spells_its_first_plate_read_once_before_the_identity_clips() -> None:
    g = lane()
    g.arrive(at(0))
    first = g.plate(at(0.3), "B 1121 AA", None)  # repeated characters all said
    again = g.plate(at(0.5), "B 1121 AA", None)  # a second, better read: silent
    out = g.rfid(at(0.8), "E1", SKID)

    assert spelled(first) == [
        *("eja_b", "eja_jeda", "eja_1", "eja_1", "eja_2", "eja_1"),
        *("eja_jeda", "eja_a", "eja_a"),
    ]
    assert clips(again) == [] and spelled(out) == []
    # read but in no register: the tag's plate stands in (Abel 2026-12-23)
    assert said(g.tick(at(7))) == ["rfid_valid", "plat_valid"]


def test_a_typed_plate_or_a_plate_at_lane_out_is_never_spelled() -> None:
    typed = lane()
    typed.arrive(at(0))
    out_lane = lane_out()
    out_lane.arrive(at(0))

    assert clips(typed.plate(at(0.3), SKID.plate, None, read=False)) == []
    assert spelled(out_lane.plate(at(0.3), SKID.plate, SKID)) == []


def test_a_character_outside_a_to_z_and_0_to_9_is_skipped() -> None:
    g = lane()
    g.arrive(at(0))
    assert spelled(g.plate(at(0.3), "b 9-1 é", None)) == [
        *("eja_b", "eja_jeda", "eja_9", "eja_1"),
    ]


SPELLING = json.loads((Path(__file__).parent / "fixtures" / "eja-plat.json").read_text())["cases"]


@pytest.mark.parametrize("case", SPELLING, ids=[c["plate"] for c in SPELLING])
def test_a_plate_is_spelled_as_the_tablet_spells_it(case: dict[str, Any]) -> None:
    """The same cases as the web's "Bacakan" (plate-speech.test.ts): the two must never drift."""
    assert [e.clip for e in _spelled(case["plate"]) if isinstance(e, Say)] == case["clips"]


def test_an_unread_plate_with_a_known_tag_says_valid() -> None:
    g = lane()
    g.arrive(at(0))
    g.rfid(at(0.3), "E1", SKID)
    assert said(g.tick(at(7))) == ["rfid_valid", "plat_valid"]


def test_the_spelling_switch_is_off_until_read_and_repeats_letters_when_on() -> None:
    attempt = uuid.uuid4()
    plate = ["eja_b", "eja_jeda", "eja_1", "eja_1", "eja_jeda", "eja_a"]
    unread = controller()  # no switches read yet: the spelling is off (no row: off)
    on = controller()
    on._voice_on = {"voice_plate_spell": True, "voice_plate": True}
    for c in (unread, on):
        for clip in [*plate, "plat_valid", "plat_valid"]:
            c._speak(attempt, clip)

    assert [v.clip for v in unread.snapshot().voice] == ["plat_valid"]
    assert [v.clip for v in on.snapshot().voice] == [*plate, "plat_valid"]
