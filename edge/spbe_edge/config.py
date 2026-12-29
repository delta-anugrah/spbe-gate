"""Edge config: the YAML file from SPEC-EDGE §1, overridable by `SPBE_*` env vars (SPBE_DB__URL)."""

import logging
from collections import Counter
from collections.abc import Callable, Hashable, Iterable
from pathlib import Path
from typing import Annotated, Any, Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeFloat,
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


class PembaruanConfig(_Section):
    """Site PC updates (agen-lokasi's updater): its status file and the tablet's request folder."""

    status_file: str = "/var/lib/perta-pas/pembaruan/status.json"  # root writes, the edge reads
    minta_dir: str = "/var/lib/perta-pas/pembaruan-minta"  # root:pembaruan 2770; edge writes `cek`
    hold_file: str = "/var/lib/spbe-gate/pemeliharaan.json"  # the lane hold kept across a restart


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
    # lowering relays [left, right]; none: closes by itself; one relay twice lowers both at once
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
        if set(c) & set(self.barrier_coils):
            raise ValueError(f"close_coils must differ from barrier_coils, got {c}")
        return self

    @property
    def shared_close(self) -> bool:
        """One lowering relay for both barriers: lowering either lowers both."""
        return len(self.close_coils) == 2 and self.close_coils[0] == self.close_coils[1]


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
    loops: NonNegativeInt = 0  # esp32_http: loop detectors wired to it, lanes' loop_input 1..loops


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
    barrier_reverse_s: PositiveFloat = 6.0  # after a lowering: a loop going occupied raises it
    # the first registered tag waits this long for another truck's; over rfid.py's REPEAT + RIVAL
    tag_settle_s: NonNegativeFloat = 2.5


class AnprDetectorConfig(_Section):
    model: str
    conf: Fraction
    input: PositiveInt


class AnprOcrConfig(_Section):
    engine: Literal["paddle_rec"]
    model_dir: str


class AnprClaudeConfig(_Section):
    """Claude reads the plate alongside the local OCR (vision/anpr/claude.py); off by default."""

    enabled: bool = False
    model: str = "claude-sonnet-5-5"
    key_env: str = "SPBE_ANTHROPIC_KEY"  # the env var holding the API key, never the key itself
    timeout_s: PositiveFloat = 4.0
    max_tries: PositiveInt = 3  # frames per pass, each a fresh one, still within identify_s
    retry_gap_s: PositiveFloat = 0.5


class AnprConfig(_Section):
    mode: Literal["local", "camera_http"]
    detector: AnprDetectorConfig
    ocr: AnprOcrConfig
    min_text_conf: Fraction
    vote_frames: PositiveInt
    claude: AnprClaudeConfig = AnprClaudeConfig()


class EvidenceConfig(_Section):
    """The pass's evidence photos (edge/spbe_edge/evidence.py); no dir: none kept."""

    dir: str | None = None
    retention_days: PositiveInt = 90
    max_width: PositiveInt = 640
    quality: int = Field(default=70, ge=30, le=95)


class CctvConfig(_Section):
    """The gate CCTV's photo per pass for the cloud (edge/spbe_edge/foto_gate.py); no url or no
    foto_dir: none taken. event_dir: the same for a vehicle no pass knows (event_photos.py).
    The url holds the camera's password: set by env, never logged."""

    url: str = ""
    timeout_s: PositiveFloat = 4.0
    foto_dir: str | None = None
    event_dir: str | None = None


class RecordingConfig(_Section):
    """Recording of the ANPR cameras (edge/spbe_edge/recording.py); no dir: none. Mode terus keeps
    every segment_s file; gerakan keeps only the clip_s pieces with motion and a plate read
    (recording_clips.py). stream main = channel 101, sub = 102; the oldest files go once the
    folder passes max_gb or the disk has less than min_free_gb left (the database needs room
    too)."""

    dir: str | None = None
    mode: Literal["terus", "gerakan"] = "gerakan"
    clip_s: PositiveInt = 30
    stream: Literal["main", "sub"] = "main"
    max_gb: PositiveFloat = 100.0
    min_free_gb: PositiveFloat = 10.0
    segment_s: PositiveInt = 600


class PreviewConfig(_Section):
    """The tablet's live MJPEG previews (api/stream.py): each open one sends about fps x one JPEG
    a second over the PC's hotspot (5 fps x ~150 kB at 1280 px q85; 640 px q70 blurred a plate,
    pc-spbe-01 2026-12-21; 15 fps at 960 px q80 was 1-2 MB/s)."""

    fps: PositiveFloat = 5.0
    max_width: PositiveInt = 1280
    quality: int = Field(default=85, ge=30, le=95)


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
    pembaruan: PembaruanConfig = PembaruanConfig()
    lanes: list[LaneConfig] = Field(min_length=1)
    devices: DevicesConfig
    timeouts: TimeoutsConfig
    anpr: AnprConfig
    face: FaceConfig
    evidence: EvidenceConfig = EvidenceConfig()
    cctv: CctvConfig = CctvConfig()
    recording: RecordingConfig = RecordingConfig()
    preview: PreviewConfig = PreviewConfig()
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
        modules = [m.id for m in self.devices.io_modules]
        for lane in self.lanes:
            if lane.io.module not in modules:
                raise ValueError(f"lane {lane.id}: unknown io module {lane.io.module!r}")
        _unique("io module id", modules)
        boards = {m.id: m.loops for m in self.devices.io_modules if m.driver == "esp32_http"}
        for lane in self.lanes:
            if (n := boards.get(lane.io.module)) and not 1 <= lane.io.loop_input <= n:
                raise ValueError(f"lane {lane.id}: loop_input must be 1..{n} on {lane.io.module}")
        _unique("lane id", [lane.id for lane in self.lanes])
        # IN and OUT may share a whole raise-and-lower portal; any other shared coil is refused
        portals = {
            (ln.io.module, tuple(ln.io.barrier_coils), tuple(ln.io.close_coils) or ln.id): ln.io
            for ln in self.lanes
        }
        _unique(
            "lane (module, barrier_coil)",
            [
                (io.module, c)
                for io in portals.values()
                for c in {*io.barrier_coils, *io.close_coils}  # a shared lowering relay once
            ],
        )
        # IN and OUT on one portal may stand on one loop (the gate's, pc-spbe-01); no other lanes
        _unique(
            "lane (module, loop_input)",
            {
                (
                    ln.io.module,
                    ln.io.loop_input,
                    tuple(ln.io.barrier_coils),
                    tuple(ln.io.close_coils) or ln.id,
                )
                for ln in self.lanes
            },
            key=lambda k: k[:2],
        )
        return self


def _unique(
    what: str, items: Iterable[Hashable], key: Callable[[Any], Hashable] = lambda x: x
) -> None:
    dupes = [item for item, n in Counter(map(key, items)).items() if n > 1]
    if dupes:
        raise ValueError(f"duplicate {what}: {dupes}")


def load_config(path: str | Path) -> Settings:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a YAML mapping at top level, got {type(data).__name__}")
    return Settings(**data)
