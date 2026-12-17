"""Edge config: the YAML file from SPEC-EDGE §1, overridable by `SPBE_*` env vars (SPBE_DB__URL)."""

import logging
from collections import Counter
from collections.abc import Hashable, Iterable
from pathlib import Path
from typing import Annotated, Any, Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

Port = Annotated[int, Field(ge=1, le=65535)]
Fraction = Annotated[float, Field(ge=0.0, le=1.0)]


log = logging.getLogger(__name__)


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a typo'd key must fail, not be silently ignored


class SiteConfig(_Section):
    code: str
    timezone: str
    enforcement: Literal["warn", "block"]

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError) as e:
            raise ValueError(f"unknown timezone {v!r}") from e
        return v


class DbConfig(_Section):
    url: str


class CentralConfig(_Section):
    base_url: str
    api_key_env: str  # name of the env var holding the key; the key itself never sits in YAML
    uplink_interval_s: PositiveFloat
    downlink_master_interval_s: PositiveFloat
    downlink_docs_interval_s: PositiveFloat


class SerahConfig(_Section):
    port: PositiveInt = 8471  # loopback only; agen-lokasi's hand-off (spbe_edge/serah.py)
    token_file: str | None = None  # 0600 file holding 64 hex; None makes /v1/outbox answer 503


class CameraConfig(_Section):
    url: str  # rtsp://... | webcam index ("0") | image folder (file) | any name (tablet)
    driver: Literal["rtsp", "webcam", "file", "tablet"]

    @model_validator(mode="after")
    def _webcam_url_is_device_index(self) -> Self:
        if self.driver == "webcam" and not self.url.isdigit():
            raise ValueError(f"webcam url must be a device index like '0', got {self.url!r}")
        return self


class IoBinding(_Section):
    module: str
    barrier_coils: list[NonNegativeInt] = Field(min_length=1, max_length=2)  # [left, right]
    # the lowering relays, [left, right]; empty: the barrier closes by itself (or set_coil off)
    close_coils: list[NonNegativeInt] = []
    loop_input: NonNegativeInt

    @model_validator(mode="before")
    @classmethod
    def _one_coil_form(cls, data: Any) -> Any:
        """A config written before the double barrier still loads: `barrier_coil: 0`."""
        if isinstance(data, dict) and "barrier_coil" in data:
            if "barrier_coils" in data:
                raise ValueError("give barrier_coil or barrier_coils, not both")
            data = {k: v for k, v in data.items() if k != "barrier_coil"} | {
                "barrier_coils": [data["barrier_coil"]]
            }
        return data

    @field_validator("barrier_coils")
    @classmethod
    def _distinct_coils(cls, v: list[int]) -> list[int]:
        if len(set(v)) != len(v):
            raise ValueError(f"barrier_coils must differ, got {v}")
        return v

    @model_validator(mode="after")
    def _close_coils_pair_up(self) -> Self:
        c = self.close_coils
        if not c:
            return self
        if len(c) != len(self.barrier_coils):
            raise ValueError(f"close_coils must match barrier_coils one to one, got {c}")
        if len(set(c)) != len(c) or set(c) & set(self.barrier_coils):
            raise ValueError(f"close_coils must differ from each other and barrier_coils, got {c}")
        return self


def _drop_moved(data: Any, key: str) -> Any:
    """A config written before ADR 0003 still loads: its RFID part is ignored, with a warning."""
    if isinstance(data, dict) and key in data:
        log.warning("config %s ignored: RFID readers are set on the Reader RFID page", key)
        return {k: v for k, v in data.items() if k != key}
    return data


class LaneConfig(_Section):
    id: str
    direction: Literal["IN", "OUT"]
    purpose: Literal["RECEIVING", "DISPATCH", "MIXED"]
    anpr_camera: CameraConfig
    face_camera: CameraConfig | None = None
    io: IoBinding
    face_required: bool

    @model_validator(mode="before")
    @classmethod
    def _rfid_moved(cls, data: Any) -> Any:
        return _drop_moved(data, "rfid")

    @model_validator(mode="after")
    def _face_camera_when_required(self) -> Self:
        if self.face_required and self.face_camera is None:
            raise ValueError(f"lane {self.id}: face_required needs a face_camera")
        return self


class IoModuleConfig(_Section):
    id: str
    driver: Literal["modbus_tcp", "usb_hid", "esp32_http", "sim"]  # usb_hid: host/port/unit unused
    host: str
    port: Port
    unit: NonNegativeInt  # modbus_tcp only
    key_env: str | None = None  # esp32_http: the env var holding its key, never the key itself
    # esp32_http: how many inputs its firmware answers on `in` (the loop); 0: none, no loop
    inputs: int = Field(default=0, ge=0, le=16)

    @model_validator(mode="after")
    def _inputs_only_on_esp32(self) -> Self:
        if self.inputs and self.driver != "esp32_http":
            raise ValueError(f"io module {self.id}: inputs is for esp32_http only")
        return self


class DevicesConfig(_Section):
    io_modules: list[IoModuleConfig]

    @model_validator(mode="before")
    @classmethod
    def _readers_moved(cls, data: Any) -> Any:
        return _drop_moved(data, "rfid_readers")


class TimeoutsConfig(_Section):
    identify_s: PositiveFloat
    face_s: PositiveFloat
    checklist_s: PositiveFloat
    passing_s: PositiveFloat
    barrier_pulse_ms: PositiveInt
    # one portal for IN and OUT: a vehicle just through starts no pass the other way until unread
    crossread_s: PositiveFloat = 10.0
    # barrier open but no vehicle on the loop this long: an alert, the tablet offers Selesai
    pass_wait_s: PositiveFloat = 300.0
    # one portal: a pass short of the barrier unchanged this long, loop clear: freed, or told
    gate_idle_s: PositiveFloat = 120.0


class AnprDetectorConfig(_Section):
    model: str
    conf: Fraction
    input: PositiveInt


class AnprOcrConfig(_Section):
    engine: Literal["paddle_rec"]
    model_dir: str


class AnprConfig(_Section):
    mode: Literal["local", "camera_http"]
    detector: AnprDetectorConfig
    ocr: AnprOcrConfig
    min_text_conf: Fraction
    vote_frames: PositiveInt


class EvidenceConfig(_Section):
    """The pass's evidence photos (edge/spbe_edge/evidence.py); no dir: none kept."""

    dir: str | None = None
    retention_days: PositiveInt = 90
    max_width: PositiveInt = 640
    quality: int = Field(default=70, ge=30, le=95)


class SpeakerConfig(_Section):
    """The gate speaker on the mini PC (devices/speaker.py), used when Setelan Gate's audio output
    is gate or both: aplay on a PC SPBE, sim logs the clips, off plays nothing."""

    driver: Literal["aplay", "sim", "off"] = "off"
    device: str = ""  # ALSA device, e.g. plughw:CARD=Device (`aplay -L`); empty: the default


class FaceConfig(_Section):
    detector: Literal["yunet"]
    embedder: Literal["sface", "arcface_onnx"]
    liveness: Literal["minifasnet", "none"]
    min_face_px: PositiveInt
    max_yaw_deg: PositiveFloat
    min_blur_laplacian: PositiveFloat
    match_threshold: Fraction
    live_threshold: Fraction
    window_frames: PositiveInt
    min_votes: PositiveInt
    keep_enrollment_photos: bool

    @model_validator(mode="after")
    def _votes_fit_window(self) -> Self:
        if self.min_votes > self.window_frames:
            raise ValueError("face.min_votes must be <= face.window_frames")
        return self


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SPBE_", env_nested_delimiter="__", extra="forbid")

    site: SiteConfig
    db: DbConfig
    central: CentralConfig
    serah: SerahConfig = SerahConfig()
    lanes: list[LaneConfig] = Field(min_length=1)
    devices: DevicesConfig
    timeouts: TimeoutsConfig
    anpr: AnprConfig
    face: FaceConfig
    evidence: EvidenceConfig = EvidenceConfig()
    speaker: SpeakerConfig = SpeakerConfig()

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return env_settings, init_settings  # env beats the YAML values, which arrive as init kwargs

    @model_validator(mode="after")
    def _check_wiring(self) -> Self:
        modules = {m.id: m for m in self.devices.io_modules}
        for lane in self.lanes:
            if lane.io.module not in modules:
                raise ValueError(f"lane {lane.id}: unknown io module {lane.io.module!r}")
            n = modules[lane.io.module].inputs
            if n and not 1 <= lane.io.loop_input <= n:
                raise ValueError(f"lane {lane.id}: loop_input must be 1..{n} (the module's inputs)")
        _unique("io module id", [m.id for m in self.devices.io_modules])
        _unique("lane id", [lane.id for lane in self.lanes])
        # IN and OUT may share a whole raise-and-lower portal, and its loop; nothing else is shared
        portals = dict(_by_portal(self.lanes))
        _unique(
            "lane (module, barrier_coil)",
            [
                (io.module, c)
                for io in portals.values()
                for c in [*io.barrier_coils, *io.close_coils]
            ],
        )
        loops = {(portal, io.loop_input): io.module for portal, io in _by_portal(self.lanes)}
        _unique("lane (module, loop_input)", [(mod, n) for (_, n), mod in loops.items()])
        return self


def _by_portal(lanes: list[LaneConfig]) -> list[tuple[tuple[object, ...], IoBinding]]:
    """Each lane's binding with its portal: lanes share one only with the same raise and lower
    relays on the same module."""
    return [
        ((ln.io.module, tuple(ln.io.barrier_coils), tuple(ln.io.close_coils) or ln.id), ln.io)
        for ln in lanes
    ]


def _unique(what: str, items: Iterable[Hashable]) -> None:
    dupes = [item for item, n in Counter(items).items() if n > 1]
    if dupes:
        raise ValueError(f"duplicate {what}: {dupes}")


def load_config(path: str | Path) -> Settings:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a YAML mapping at top level, got {type(data).__name__}")
    return Settings(**data)
