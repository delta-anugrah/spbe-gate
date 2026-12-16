"""A device's failure as a stable code for the pages (devices/fault.py), never its exception."""

import asyncio

import httpx
import pytest

from spbe_edge.devices.fault import fault_code


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (TimeoutError(), "TIMEOUT"),
        (httpx.ConnectTimeout("t"), "TIMEOUT"),
        (ConnectionResetError("the reader closed the connection"), "DISCONNECTED"),
        (BrokenPipeError(), "DISCONNECTED"),
        (asyncio.IncompleteReadError(b"", 6), "DISCONNECTED"),
        (httpx.RemoteProtocolError("r"), "DISCONNECTED"),
        (ConnectionRefusedError(61, "Connect call failed"), "UNREACHABLE"),
        (FileNotFoundError("USB relay (16c0:05df) not found"), "UNREACHABLE"),
        (OSError(65, "No route to host"), "UNREACHABLE"),
        (httpx.ConnectError("c"), "UNREACHABLE"),
        (ValueError("esp32 answered b'xx'"), "FAILED"),
        (RuntimeError(), "FAILED"),
    ],
)
def test_each_failure_has_one_code(error: BaseException, code: str) -> None:
    assert fault_code(error) == code
