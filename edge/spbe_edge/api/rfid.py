"""The RFID readers set on the Reader RFID page (SPEC-EDGE §3.3): what each read lately, for that
page and the Tag RFID page, a tag put in front of a sim reader (dev, QA), and an electron_tcp
reader's own controls: relays, a test beep, its network settings."""

import logging
from collections.abc import Awaitable
from ipaddress import IPv4Address
from typing import Protocol, TypeVar, runtime_checkable

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from spbe_edge.api.deps import Svc
from spbe_edge.db.repo import ReaderSetup
from spbe_edge.devices.base import RfidReader
from spbe_edge.devices.fault import fault_code
from spbe_edge.devices.rfid_readers import ReaderStatus

log = logging.getLogger(__name__)
router = APIRouter()
ELECTRON = "electron_tcp"
T = TypeVar("T")


class SimTagIn(BaseModel):
    epc: str = Field(pattern=r"^[0-9A-F]{8,64}$")
    antenna: int = Field(default=1, ge=1, le=16)
    rssi: float = Field(default=-50, ge=-100, le=0)
    strength: int | None = Field(default=None, ge=0, le=100)  # None: from the RSSI


class RelayIn(BaseModel):
    relay1: bool
    relay2: bool


class BeepIn(BaseModel):
    times: int = Field(ge=1, le=5)


class NetworkIn(BaseModel):
    ip: IPv4Address
    netmask: IPv4Address
    gateway: IPv4Address
    port: int = Field(ge=1, le=65535)


class NetworkOut(BaseModel):
    ip: str
    netmask: str
    gateway: str
    port: int
    dhcp: bool
    mac: str


@runtime_checkable
class ElectronControl(Protocol):
    """What an electron_tcp reader does besides reading (devices/rfid_electron.py)."""

    async def set_relay(self, relay1: bool, relay2: bool) -> None: ...

    async def test_beep(self, times: int) -> None: ...


class NetworkInfo(Protocol):
    ip: str
    netmask: str
    gateway: str
    port: int
    dhcp: bool
    mac: str


# shortcut: stand-ins until devices/rfid_electron_net.py lands, then import its two functions here
async def read_network(host: str) -> NetworkInfo:
    raise NotImplementedError


async def set_network(host: str, ip: str, netmask: str, gateway: str, port: int) -> None:
    raise NotImplementedError


@router.get("/rfid/readers")
async def rfid_readers(svc: Svc) -> list[ReaderStatus]:
    """The running readers: connected or why not, and the tags of the last 30 s, latest first."""
    return svc.rfid.status()


@router.post("/rfid/readers/{code}/sim", status_code=status.HTTP_204_NO_CONTENT)
async def sim_tag(code: str, body: SimTagIn, svc: Svc) -> None:
    if (sim := svc.rfid.sim(code)) is None:
        raise HTTPException(404, {"reason": "NO_SIM_READER"})
    sim.inject(body.epc, body.antenna, body.rssi, body.strength)


@router.post("/rfid/readers/{code}/relay", status_code=status.HTTP_204_NO_CONTENT)
async def reader_relay(code: str, body: RelayIn, svc: Svc) -> None:
    await _ask(code, _control(svc, code).set_relay(body.relay1, body.relay2))


@router.post("/rfid/readers/{code}/beep", status_code=status.HTTP_204_NO_CONTENT)
async def reader_beep(code: str, body: BeepIn, svc: Svc) -> None:
    await _ask(code, _control(svc, code).test_beep(body.times))


@router.get("/rfid/readers/{code}/network")
async def reader_network(code: str, svc: Svc) -> NetworkOut:
    """Works while the TCP link is down too: that is when a wrong address needs fixing."""
    info = await _ask(code, read_network(_electron(svc, code)[0].host))
    return NetworkOut(
        ip=info.ip,
        netmask=info.netmask,
        gateway=info.gateway,
        port=info.port,
        dhcp=info.dhcp,
        mac=info.mac,
    )


@router.post("/rfid/readers/{code}/network", status_code=status.HTTP_204_NO_CONTENT)
async def reader_set_network(code: str, body: NetworkIn, svc: Svc) -> None:
    """The reader's own address; the web then saves the new host and port on its row."""
    host = _electron(svc, code)[0].host
    new = (str(body.ip), str(body.netmask), str(body.gateway), body.port)
    await _ask(code, set_network(host, *new))
    log.warning("RFID reader %s: network set to %s/%s gw %s port %s", code, *new)


def _electron(svc: Svc, code: str) -> tuple[ReaderSetup, RfidReader, bool]:
    if (running := svc.rfid.running(code)) is None:
        raise HTTPException(404, {"reason": "NO_READER"})
    if running[0].driver != ELECTRON:
        raise HTTPException(409, {"reason": "NOT_ELECTRON"})
    return running


def _control(svc: Svc, code: str) -> ElectronControl:
    _setup, reader, connected = _electron(svc, code)
    if not isinstance(reader, ElectronControl):  # a driver without the controls: not Electron's
        raise HTTPException(409, {"reason": "NOT_ELECTRON"})
    if not connected:
        raise HTTPException(503, {"reason": "READER_OFFLINE"})
    return reader


async def _ask(code: str, call: Awaitable[T]) -> T:
    try:
        return await call
    except Exception as e:  # any driver failure: a code on the page, the text only in the log
        log.exception("RFID reader %s did not answer", code)
        raise HTTPException(503, {"reason": "READER_NO_ANSWER", "fault": fault_code(e)}) from e
