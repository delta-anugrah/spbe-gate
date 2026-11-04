"""The bus topics of the devices (SPEC-EDGE §2) and their payloads. anpr, face, face/request and
state get theirs with the services that publish them (M6, M5, M3)."""

import uuid
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from spbe_edge.bus import Topic
from spbe_edge.ids import uuid7


class _Payload(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")  # every subscriber gets the same object


class _Event(_Payload):
    event_id: uuid.UUID = Field(default_factory=uuid7)  # idempotent at sync
    ts: AwareDatetime


class RfidRead(_Event):
    epc: str
    antenna: int
    rssi: float  # dBm


class LoopState(_Event):
    state: Literal["occupied", "clear"]


class BarrierCmd(_Payload):
    event_id: uuid.UUID = Field(default_factory=uuid7)
    action: Literal["open", "close"]
    reason: str


class BarrierState(_Payload):
    ts: AwareDatetime
    state: Literal["open", "closed", "fault"]


class Alert(_Event):
    code: str  # BARRIER_CLOSE_BLOCKED, ...; the tablet words it
    message: str
    severity: Literal["info", "warning", "critical"]


RFID = Topic("rfid", RfidRead)
LOOP = Topic("loop", LoopState)
BARRIER_CMD = Topic("barrier/cmd", BarrierCmd)
BARRIER_STATE = Topic("barrier/state", BarrierState)
ALERT = Topic("alert", Alert)
