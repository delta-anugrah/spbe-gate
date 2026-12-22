"""tools/fake_electron_reader.py: CRC vectors, and one inventory against the running fake."""

import importlib.util
import socket
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parents[2] / "tools" / "fake_electron_reader.py"
_spec = importlib.util.spec_from_file_location("fake_electron_reader", TOOL)
assert _spec is not None and _spec.loader is not None
fake = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = fake  # dataclasses look their module up there
_spec.loader.exec_module(fake)

EPC = "E28068940000501EC0B8F1AA"


def test_crc_vectors() -> None:
    for cmd, tail in ((0x21, b"\xd9\x6a"), (0x01, b"\xdb\x4b")):
        body = bytes([4, 0, cmd])
        crc = fake.crc16(body)
        assert bytes([crc & 0xFF, crc >> 8]) == tail


def test_inventory_on_the_running_fake() -> None:
    proc = subprocess.Popen(
        [sys.executable, str(TOOL), "--port", "0", "--udp-port", "-1", "--mode", "answer"]
        + ["--tag", EPC],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert proc.stdout is not None and proc.stdin is not None
        port = int(proc.stdout.readline().split("TCP ")[1].split(",")[0].rsplit(":", 1)[1])
        with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
            s.sendall(bytes.fromhex("04 00 01 DB 4B"))
            reply = s.recv(64)
        assert reply == fake.frame(0x01, 0x01, bytes([1, 12]) + bytes.fromhex(EPC))
        proc.stdin.write("quit\n")
        proc.stdin.flush()
        assert proc.wait(timeout=5) == 0
    finally:
        proc.kill()
