"""The bon printer: an 80 mm thermal printer speaking ESC/POS on the PC SPBE's USB port. Linux's
usblp driver shows it as /dev/usb/lp0 (the edge's user needs the `lp` group); no such file: no
printer plugged in. SimPrinter keeps what it was sent (tests, a PC without a printer)."""

import glob
from pathlib import Path
from typing import Protocol

USB_LP = "/dev/usb/lp*"


class NoPrinter(Exception):
    """No printer plugged in, or it cannot be written to."""


class Printer(Protocol):
    def write(self, data: bytes) -> None: ...  # raises NoPrinter


class UsbLpPrinter:
    def __init__(self, pattern: str = USB_LP) -> None:
        self.pattern = pattern

    def found(self) -> Path | None:
        paths = sorted(glob.glob(self.pattern))
        return Path(paths[0]) if paths else None

    def write(self, data: bytes) -> None:
        path = self.found()
        if path is None:
            raise NoPrinter("no printer")
        try:
            with path.open("wb") as port:  # small: a bon is a few hundred bytes
                port.write(data)
        except OSError as e:  # unplugged meanwhile, out of paper, no permission
            raise NoPrinter(e.strerror or "write failed") from e


class SimPrinter:
    def __init__(self) -> None:
        self.sent: list[bytes] = []

    def write(self, data: bytes) -> None:
        self.sent.append(data)
