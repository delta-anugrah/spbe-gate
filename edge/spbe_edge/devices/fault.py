"""Why a device stopped answering, as a stable code the web turns into a plain word for the operator
(apps/web/src/lib/device-fault.ts). The exception text stays in the edge's log, never on a page."""

from typing import Literal

import httpx

Fault = Literal["DISCONNECTED", "UNREACHABLE", "TIMEOUT", "FAILED"]


def fault_code(e: BaseException) -> Fault:
    """DISCONNECTED: it was connected and dropped; UNREACHABLE: refused, no route, unknown host,
    unplugged; TIMEOUT: no answer in time; FAILED: anything else (a bad answer, a bug)."""
    if isinstance(e, TimeoutError | httpx.TimeoutException):  # before OSError: TimeoutError is one
        return "TIMEOUT"
    if isinstance(
        e,
        ConnectionResetError
        | ConnectionAbortedError
        | BrokenPipeError
        | EOFError
        | httpx.RemoteProtocolError
        | httpx.ReadError,
    ):
        return "DISCONNECTED"
    if isinstance(e, OSError | httpx.ConnectError):
        return "UNREACHABLE"
    return "FAILED"
