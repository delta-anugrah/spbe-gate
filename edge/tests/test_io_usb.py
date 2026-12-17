"""The usb_hid relay board driver (devices/io_usb.py) without the board: finding it in a fake
sysfs, the bytes and ioctl it sends, the 500 ms open pulse, and a lane on it reads no loop."""

import asyncio
from datetime import UTC, datetime
from pathlib import Path

import pytest

from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.config import load_config
from spbe_edge.devices import io_usb
from spbe_edge.devices.io import LaneIo
from spbe_edge.devices.io_usb import UsbHidRelay
from spbe_edge.topics import BARRIER_CMD, BARRIER_STATE, BarrierCmd

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")
LANE, PULSE_MS = CFG.lanes[0], CFG.timeouts.barrier_pulse_ms
T0 = datetime(2026, 12, 16, 3, 0, tzinfo=UTC)


def _node(sys_dir: Path, name: str, uevent: str) -> None:
    (sys_dir / name / "device").mkdir(parents=True)
    (sys_dir / name / "device" / "uevent").write_text(uevent)


def test_find_picks_the_relay_among_other_hid_devices(tmp_path: Path) -> None:
    _node(tmp_path, "hidraw0", "DRIVER=hid-generic\nHID_ID=0003:0000046D:0000C077\n")
    _node(tmp_path, "hidraw1", "DRIVER=hid-generic\nHID_ID=0003:000016c0:000005df\n")
    assert io_usb.find(tmp_path) == Path("/dev/hidraw1")


def test_find_answers_none_without_the_board(tmp_path: Path) -> None:
    _node(tmp_path, "hidraw0", "HID_ID=0003:0000046D:0000C077\n")
    assert io_usb.find(tmp_path) is None


def test_the_commands_and_ioctl_match_the_board() -> None:
    assert io_usb.report(io_usb.ON, 1) == bytearray([0, 0xFF, 1, 0, 0, 0, 0, 0, 0])
    assert io_usb.report(io_usb.OFF, 2) == bytearray([0, 0xFD, 2, 0, 0, 0, 0, 0, 0])
    assert io_usb._hidiocsfeature(9) == 0xC0094806  # HIDIOCSFEATURE(9) from linux/hidraw.h


class Recorded(UsbHidRelay):
    def __init__(self) -> None:
        super().__init__()
        self.sent: list[tuple[int, int]] = []

    def _send(self, buf: bytearray) -> None:
        self.sent.append((buf[1], buf[2]))


async def test_pulse_turns_the_channel_on_then_off() -> None:
    relay = Recorded()
    await relay.pulse(1, 10)
    assert relay.sent == [(io_usb.ON, 1), (io_usb.OFF, 1)]


def test_ok_follows_the_board_being_plugged_in(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(io_usb, "find", lambda: Path("/dev/hidraw1"))
    assert UsbHidRelay().ok
    monkeypatch.setattr(io_usb, "find", lambda: None)
    assert not UsbHidRelay().ok


async def test_a_channel_outside_the_board_is_refused() -> None:
    relay = Recorded()
    with pytest.raises(ValueError):
        await relay.set_coil(0, True)  # Modbus counts from 0, the board from 1
    assert relay.sent == []


async def test_a_missing_board_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(io_usb, "find", lambda: None)
    relay = UsbHidRelay()
    with pytest.raises(FileNotFoundError):
        await relay.set_coil(1, True)


async def test_a_lane_on_the_board_opens_without_reading_a_loop() -> None:
    clock, bus, relay = FakeClock(T0), Bus(), Recorded()
    lane = LANE.model_copy(update={"io": LANE.io.model_copy(update={"barrier_coils": [1]})})
    io = LaneIo(lane, relay, PULSE_MS, bus, clock, watch_loop=False)
    with bus.subscribe(LANE.id, BARRIER_STATE) as barrier:
        running = asyncio.create_task(io.run())
        await asyncio.sleep(0)
        bus.publish(LANE.id, BARRIER_CMD, BarrierCmd(action="open", reason="test"))
        for _ in range(20):  # the pulse sleeps on the real clock; PULSE_MS is 500
            if barrier.qsize():
                break
            await asyncio.sleep(0.05)
        running.cancel()
        await asyncio.gather(running, return_exceptions=True)

        assert barrier.get_nowait().state == "open"
        assert relay.sent == [(io_usb.ON, 1), (io_usb.OFF, 1)]  # and no loop read raised
