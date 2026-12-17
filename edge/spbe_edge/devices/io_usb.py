"""USB HID relay board (VID 16C0, PID 05DF, product "USBRelay1/2/4/8"): the barrier relay plugged
straight into the PC SPBE, Linux only (hidraw). A coil is the relay's channel as printed on the
board, from 1. The board has no inputs, so a lane on it has no loop: the tablet's arrive/leave
stay the loop, as with a sim module. Each command finds the board again and opens it, so a board
pulled out and plugged back in works on the next command; only the first board found is used."""

import asyncio
import fcntl
import os
from pathlib import Path

# bus USB, vendor, product, as /sys/class/hidraw/*/device/uevent writes it
HID_ID = "HID_ID=0003:000016C0:000005DF"
ON, OFF = 0xFF, 0xFD
SYS = Path("/sys/class/hidraw")


def _hidiocsfeature(length: int) -> int:
    # _IOC(_IOC_WRITE | _IOC_READ, 'H', 0x06, len) from linux/hidraw.h
    return (3 << 30) | (length << 16) | (ord("H") << 8) | 0x06


def find(sys_dir: Path = SYS) -> Path | None:
    """The first relay board's /dev/hidrawN, or None."""
    for node in sorted(sys_dir.glob("hidraw*")):
        try:
            uevent = (node / "device" / "uevent").read_text()
        except OSError:
            continue
        if HID_ID in uevent.upper().splitlines():
            return Path("/dev") / node.name
    return None


def report(cmd: int, ch: int) -> bytearray:
    """Report id 0, the command, the channel, 6 bytes of padding."""
    return bytearray([0, cmd, ch, 0, 0, 0, 0, 0, 0])


class UsbHidRelay:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()

    @property
    def ok(self) -> bool:
        """The board is plugged in (/api/health): known before the first barrier opens."""
        return find() is not None

    async def pulse(self, coil: int, ms: int) -> None:
        await self.set_coil(coil, True)
        try:
            await asyncio.sleep(ms / 1000)
        finally:  # a relay left on holds the barrier open: the safe way to fail
            await self.set_coil(coil, False)

    async def set_coil(self, coil: int, on: bool) -> None:
        if not 1 <= coil <= 8:
            raise ValueError(f"usb relay channel {coil}: must be 1..8, as printed on the board")
        async with self._lock:
            self._send(report(ON if on else OFF, coil))

    async def read_input(self, idx: int, fresh: bool = False) -> bool:
        raise NotImplementedError("a USB relay board has no inputs")

    def close(self) -> None:
        pass  # nothing held open between commands

    def _send(self, buf: bytearray) -> None:
        dev = find()
        if dev is None:
            raise FileNotFoundError("USB relay (16c0:05df) not found: is it plugged in?")
        fd = os.open(dev, os.O_RDWR)
        try:
            fcntl.ioctl(fd, _hidiocsfeature(len(buf)), buf)
        finally:
            os.close(fd)
