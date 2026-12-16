"""Gate voice clips (spec 2026-12-16-suara-gate-design.md): what each lane decision says, once per
attempt, behind its Setelan Gate switch; where it plays; the gate speaker's queue."""

import asyncio
import time
import uuid
from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_api_lanes import (  # noqa: F401 (fixture)
    CFG,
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

from spbe_edge.api import lanes as lanes_api
from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.config import SpeakerConfig
from spbe_edge.db import models as m
from spbe_edge.devices import speaker as speaker_mod
from spbe_edge.devices.speaker import GateSpeaker
from spbe_edge.orchestrator.controller import (
    RETRY_DOC,
    RETRY_FACE,
    RETRY_IDENTITY,
    LaneController,
)
from spbe_edge.orchestrator.lane_in import Effect, Say
from spbe_edge.topics import FaceResult
from spbe_edge.vision.anpr.plate_rules import normalize

CLIP_FILES = {p.stem for p in speaker_mod.CLIPS.glob("*.wav")}


def said(*effects: Iterable[Effect]) -> list[str]:
    return [e.clip for batch in effects for e in batch if isinstance(e, Say)]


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
        "gerbang_terbuka",
        "gerbang_tertutup",
    ]
    assert set(said(*out)) <= CLIP_FILES  # every clip has its wav


def test_warn_mode_never_says_valid_for_a_step_that_passed_with_a_flag() -> None:
    tag_only = lane("warn")
    tag_only.arrive(at(0))
    tag_only.rfid(at(0.3), "E1", SKID)
    no_plate = tag_only.tick(at(7))  # identify_s: the tag alone, ANPR_MISS
    plate_only = lane("warn")
    plate_only.arrive(at(0))
    plate_only.plate(at(0.3), SKID.plate, SKID)
    no_tag = plate_only.tick(at(7))  # RFID_MISSING, flagged
    both = lane("warn")
    both.arrive(at(0))
    both.rfid(at(0.3), "E1", SKID)
    both.plate(at(0.5), "D 1 X", replace(SKID, id=uuid.uuid4()))
    mismatch = both.tick(at(7))

    assert (said(no_plate), tag_only.flags) == (["rfid_valid", "plat_tidak_terbaca"], ["ANPR_MISS"])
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


def test_the_snapshot_keeps_the_last_twenty_clips() -> None:
    c = controller()
    for _ in range(25):
        c._speak(uuid.uuid4(), "gerbang_terbuka")

    seqs = [v.seq for v in c.snapshot().voice]
    assert len(seqs) == 20 and seqs == sorted(set(seqs)) and seqs[-1] - seqs[0] >= 19


def test_a_switch_off_says_nothing_of_its_step() -> None:
    c = controller()
    c._voice_on = {"voice_rfid": False, "voice_plate": True, "voice_doc": True}
    attempt = uuid.uuid4()
    for clip in ["rfid_valid", "plat_valid", "dokumen_valid"]:
        c._speak(attempt, clip)

    assert [v.clip for v in c.snapshot().voice] == ["plat_valid", "dokumen_valid"]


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
    await c.plate(unknown)  # another vehicle's plate, or none known
    await clock.advance(2)
    await c.tick()  # identify_s gone: PLATE_RFID_MISMATCH
    await c.plate(unknown)  # the ANPR again: not the gate keeper, nothing said again
    await c.plate(unknown, typed=True)  # the gate keeper's own retry: heard again

    assert (c.machine.state.name, c.machine.hold) == ("HOLD", "PLATE_RFID_MISMATCH")
    assert [v.clip for v in c.snapshot().voice] == [
        "rfid_tidak_valid",
        "plat_tidak_terbaca",
        "rfid_tidak_valid",
        "plat_tidak_terbaca",
    ]


def test_a_retry_may_say_only_a_failure_again() -> None:
    for retry in (RETRY_IDENTITY, RETRY_DOC, RETRY_FACE):
        assert retry and not any(c.endswith("_valid") and "tidak" not in c for c in retry)
        assert retry <= CLIP_FILES


async def test_a_number_or_face_retried_says_its_failure_again_and_nothing_else_does(
    db: async_sessionmaker[AsyncSession],
) -> None:
    async with db() as s, s.begin():  # every optional check on, as the API tests run
        s.add_all(m.GateSetting(key=k, enabled=True) for k in m.GATE_SWITCHES)
    cfg = CFG.model_copy(update={"site": CFG.site.model_copy(update={"enforcement": "block"})})
    clock = FakeClock(SEED_DAY)
    c = LaneController(cfg.lanes[0], cfg, db, Bus(), clock)
    plate = normalize("B 9123 KXA")
    assert plate is not None

    def no_match() -> FaceResult:
        assert c.attempt_id is not None
        return FaceResult(
            ts=clock.now(), attempt_id=c.attempt_id, reason="NO_MATCH", crew_id=None, score=0.1,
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
    again = (await gate.http.get("/api/lanes/IN-1")).json()

    clips = [v["clip"] for v in idle["voice"]]
    assert clips == [
        "rfid_valid",
        "plat_valid",
        "dokumen_valid",
        "wajah_valid",
        "gerbang_terbuka",
        "gerbang_tertutup",
    ]
    seqs = [v["seq"] for v in idle["voice"]]
    assert seqs == sorted(set(seqs))
    assert idle["audio_output"] == "both" and speaker.clips == clips
    assert {v["attempt_id"] for v in idle["voice"]} == {idle["voice"][0]["attempt_id"]}
    assert again["voice"] == idle["voice"] and speaker.clips == clips  # a poll says nothing new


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
    calls = aplay_fake(monkeypatch, [FakeProc() for _ in range(12)])
    t = [0.0]
    s = GateSpeaker(SpeakerConfig(driver="aplay"), now=lambda: t[0])
    s.say("gerbang_terbuka")  # queued at 0, its turn 16 s later: stale
    t[0] = 16.0
    await drain(s)
    stale = list(calls)
    s.say("gerbang_tertutup")  # queued at 16, its turn 14 s later: still played
    t[0] = 30.0
    await drain(s)
    late = [Path(c[-1]).stem for c in calls]
    calls.clear()
    visit = ["rfid_valid", "plat_valid", "dokumen_valid", "wajah_valid", "gerbang_terbuka"]
    for clip in ["rfid_tidak_valid", *visit, "gerbang_tertutup", "rfid_valid", "plat_valid"]:
        s.say(clip)  # 9 into a queue of 8: rfid_tidak_valid drops
    await drain(s)

    assert speaker_mod.STALE_S == 15.0 and speaker_mod.QUEUE_MAX == 8
    assert stale == [] and late == ["gerbang_tertutup"]
    assert [Path(c[-1]).stem for c in calls] == [
        *visit,
        "gerbang_tertutup",
        "rfid_valid",
        "plat_valid",
    ]
    assert calls[0][:2] == ("aplay", "-q") and "-D" not in calls[0]  # no device: ALSA's default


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


def test_every_clip_the_lanes_say_has_its_wav() -> None:
    clips = {
        "rfid_valid",
        "rfid_tidak_valid",
        "plat_valid",
        "plat_tidak_terbaca",
        "dokumen_valid",
        "dokumen_tidak_valid",
        "wajah_valid",
        "wajah_tidak_terdaftar",
        "gerbang_terbuka",
        "gerbang_tertutup",
    }
    assert clips == CLIP_FILES
