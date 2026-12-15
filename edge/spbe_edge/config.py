"""Edge config: the YAML file from SPEC-EDGE §1, overridable by `SPBE_*` env vars (SPBE_DB__URL)."""

from collections import Counter
from collections.abc import Hashable, Iterable
from pathlib import Path
from typing import Annotated, Literal, Self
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
    token_file: str | None = None  # 0600 file holding 64 hex; None makes /serah/v1 answer 503


class RfidBinding(_Section):
    reader: str
    antenna: PositiveInt
    min_rssi: float


class CameraConfig(_Section):
    url: str  # rtsp://... | webcam index ("0") | image folder (file) | name (browser: the tablet's)
    driver: Literal["rtsp", "webcam", "file", "browser"]

    @model_validator(mode="after")
    def _webcam_url_is_device_index(self) -> Self:
        if self.driver == "webcam" and not self.url.isdigit():
            raise ValueError(f"webcam url must be a device index like '0', got {self.url!r}")
        return self


class IoBinding(_Section):
    module: str
    barrier_coil: NonNegativeInt
    loop_input: NonNegativeInt


class LaneConfig(_Section):
    id: str
    direction: Literal["IN", "OUT"]
    purpose: Literal["RECEIVING", "DISPATCH", "MIXED"]
    rfid: RfidBinding
    anpr_camera: CameraConfig
    face_camera: CameraConfig | None = None
    io: IoBinding
    face_required: bool

    @model_validator(mode="after")
    def _face_camera_when_required(self) -> Self:
        if self.face_required and self.face_camera is None:
            raise ValueError(f"lane {self.id}: face_required needs a face_camera")
        return self


class RfidReaderConfig(_Section):
    id: str
    driver: Literal["chainway_ur4", "sim"]
    host: str
    port: Port


class IoModuleConfig(_Section):
    id: str
    driver: Literal["modbus_tcp", "sim"]
    host: str
    port: Port
    unit: NonNegativeInt


class DevicesConfig(_Section):
    rfid_readers: list[RfidReaderConfig]
    io_modules: list[IoModuleConfig]


class TimeoutsConfig(_Section):
    identify_s: PositiveFloat
    face_s: PositiveFloat
    checklist_s: PositiveFloat
    passing_s: PositiveFloat
    barrier_pulse_ms: PositiveInt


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
        readers = [r.id for r in self.devices.rfid_readers]
        modules = [m.id for m in self.devices.io_modules]
        for lane in self.lanes:
            if lane.rfid.reader not in readers:
                raise ValueError(f"lane {lane.id}: unknown rfid reader {lane.rfid.reader!r}")
            if lane.io.module not in modules:
                raise ValueError(f"lane {lane.id}: unknown io module {lane.io.module!r}")
        _unique("rfid reader id", readers)
        _unique("io module id", modules)
        _unique("lane id", [lane.id for lane in self.lanes])
        # one lane per antenna/coil/loop: a shared coil would let one lane open another's barrier
        _unique("lane (reader, antenna)", [(ln.rfid.reader, ln.rfid.antenna) for ln in self.lanes])
        _unique(
            "lane (module, barrier_coil)", [(ln.io.module, ln.io.barrier_coil) for ln in self.lanes]
        )
        _unique(
            "lane (module, loop_input)", [(ln.io.module, ln.io.loop_input) for ln in self.lanes]
        )
        return self


def _unique(what: str, items: Iterable[Hashable]) -> None:
    dupes = [item for item, n in Counter(items).items() if n > 1]
    if dupes:
        raise ValueError(f"duplicate {what}: {dupes}")


def load_config(path: str | Path) -> Settings:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a YAML mapping at top level, got {type(data).__name__}")
    return Settings(**data)
