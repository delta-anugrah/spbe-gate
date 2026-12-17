from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from spbe_edge.config import Settings, load_config

EXAMPLE = Path(__file__).parents[1] / "config.example.yaml"


def example() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    return data


def test_example_config_loads() -> None:
    cfg = load_config(EXAMPLE)

    assert cfg.site.enforcement == "warn"
    assert [(lane.id, lane.direction) for lane in cfg.lanes] == [("IN-1", "IN"), ("OUT-1", "OUT")]
    assert cfg.lanes[1].face_camera is None
    assert cfg.timeouts.barrier_pulse_ms == 500


def test_a_config_from_before_the_reader_rfid_page_still_loads(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    data = example()
    data["lanes"][0]["rfid"] = {"reader": "ur4-1", "antenna": 1, "min_rssi": -65}
    data["devices"]["rfid_readers"] = [
        {"id": "ur4-1", "driver": "chainway_ur4", "host": "10.10.1.5", "port": 8888}
    ]
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")

    cfg = load_config(path)

    assert [lane.id for lane in cfg.lanes] == ["IN-1", "OUT-1"]  # the RFID part is ignored
    assert "Reader RFID page" in caplog.text


def test_env_overrides_single_yaml_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPBE_DB__URL", "postgresql+asyncpg://u:p@db:5432/spbe_edge")
    monkeypatch.setenv("SPBE_SITE__ENFORCEMENT", "block")

    cfg = load_config(EXAMPLE)

    assert cfg.db.url == "postgresql+asyncpg://u:p@db:5432/spbe_edge"
    assert cfg.site.enforcement == "block"
    assert cfg.site.code == "SPBE-DEMO"  # sibling key still comes from the YAML


def _coils(c: dict[str, Any], lane: int, coils: list[int]) -> None:
    """Give a lane the two-barrier form in place of its old barrier_coil."""
    io = c["lanes"][lane]["io"]
    del io["barrier_coil"]
    io["barrier_coils"] = coils


def test_old_and_new_barrier_forms_load() -> None:
    old = Settings(**example())
    data = example()
    _coils(data, 0, [2, 3])
    new = Settings(**data)

    assert [ln.io.barrier_coils for ln in old.lanes] == [[0], [1]]
    assert new.lanes[0].io.barrier_coils == [2, 3]
    assert not hasattr(new.lanes[0].io, "barrier_coil")


def _portal(c: dict[str, Any], lane: int, coils: list[int], close: list[int]) -> None:
    """Give a lane raise and lower relays."""
    _coils(c, lane, coils)
    c["lanes"][lane]["io"]["close_coils"] = close


def _beside_portal(c: dict[str, Any], coils: list[int], close: list[int]) -> None:
    """IN-1 on the portal 1/3 up, 2/4 down; OUT-1 on the relays given."""
    _portal(c, 0, [1, 3], [2, 4])
    _portal(c, 1, coils, close)


def test_in_and_out_may_share_one_whole_portal() -> None:
    data = example()
    _portal(data, 0, [1, 3], [2, 4])
    _portal(data, 1, [1, 3], [2, 4])
    cfg = Settings(**data)

    assert [ln.io.close_coils for ln in cfg.lanes] == [[2, 4], [2, 4]]
    assert Settings(**example()).lanes[0].io.close_coils == []  # no lowering relays: as before


def _one_loop(c: dict[str, Any]) -> None:
    """OUT-1 on IN-1's loop input."""
    c["lanes"][1]["io"]["loop_input"] = c["lanes"][0]["io"]["loop_input"]


def _esp32(c: dict[str, Any], inputs: int) -> None:
    c["devices"]["io_modules"][0].update(driver="esp32_http", inputs=inputs)


def _one_loop_two_portals(c: dict[str, Any]) -> None:
    _beside_portal(c, [5, 6], [7, 8])
    _one_loop(c)


def _loop_past_the_inputs(c: dict[str, Any]) -> None:
    _esp32(c, 1)
    c["lanes"][0]["io"]["loop_input"] = 2


def test_lanes_under_one_portal_may_share_its_loop() -> None:
    data = example()
    _portal(data, 0, [1, 3], [2, 4])
    _portal(data, 1, [1, 3], [2, 4])
    _esp32(data, 1)
    data["lanes"][0]["io"]["loop_input"] = 1
    _one_loop(data)
    cfg = Settings(**data)

    assert [ln.io.loop_input for ln in cfg.lanes] == [1, 1]
    assert cfg.devices.io_modules[0].inputs == 1
    assert Settings(**example()).devices.io_modules[0].inputs == 0  # no inputs: as before


@pytest.mark.parametrize("content", ["", "- just\n- a list\n"], ids=["empty-file", "list"])
def test_non_mapping_file_is_rejected(tmp_path: Path, content: str) -> None:
    path = tmp_path / "config.yaml"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match="expected a YAML mapping"):
        load_config(path)


@pytest.mark.parametrize(
    ("mutate", "error"),
    [
        pytest.param(
            lambda c: c["site"].update(enforcement="strict"), "enforcement", id="enforcement-typo"
        ),
        pytest.param(
            lambda c: c["site"].update(timezone="Asia/Jakart"), "timezone", id="unknown-timezone"
        ),
        pytest.param(lambda c: c["db"].update(urll="x"), "urll", id="unknown-key"),
        pytest.param(
            lambda c: c["face"].update(match_threshold=1.2),
            "match_threshold",
            id="threshold-above-1",
        ),
        pytest.param(lambda c: c.update(lanes=[]), "lanes", id="no-lanes"),
        pytest.param(
            lambda c: c["lanes"][0]["io"].update(module="io-9"),
            "io module 'io-9'",
            id="unknown-io-module",
        ),
        pytest.param(lambda c: c["lanes"][1].update(id="IN-1"), "lane id", id="duplicate-lane-id"),
        pytest.param(
            lambda c: c["lanes"][1]["io"].update(barrier_coil=0),
            "barrier_coil",
            id="two-lanes-one-coil",
        ),
        pytest.param(lambda c: _coils(c, 1, [2, 0]), "barrier_coil", id="two-barriers-one-taken"),
        pytest.param(
            lambda c: c["lanes"][1]["io"].update(barrier_coils=[2]), "not both", id="both-forms"
        ),
        pytest.param(lambda c: _coils(c, 1, [2, 2]), "must differ", id="one-coil-twice"),
        pytest.param(lambda c: _coils(c, 1, [2, 3, 4]), "barrier_coils", id="three-barriers"),
        pytest.param(lambda c: _coils(c, 1, []), "barrier_coils", id="no-barrier"),
        pytest.param(
            lambda c: _beside_portal(c, [1, 3], [2, 5]),
            "barrier_coil",
            id="portals-partly-shared",
        ),
        pytest.param(
            lambda c: _beside_portal(c, [5, 6], [2, 7]),
            "barrier_coil",
            id="lowering-relay-of-another-lane",
        ),
        pytest.param(lambda c: _portal(c, 1, [2, 3], [4]), "one to one", id="close-coils-length"),
        pytest.param(
            lambda c: _portal(c, 1, [2, 3], [3, 4]), "close_coils must differ", id="close-is-raise"
        ),
        pytest.param(
            lambda c: _portal(c, 1, [2, 3], [4, 4]), "close_coils must differ", id="close-twice"
        ),
        pytest.param(
            lambda c: c["lanes"][1]["io"].update(loop_input=0),
            "loop_input",
            id="two-lanes-one-loop",
        ),
        pytest.param(
            _one_loop_two_portals,
            "loop_input",
            id="one-loop-two-portals",
        ),
        pytest.param(
            lambda c: c["devices"]["io_modules"][0].update(inputs=1),
            "esp32_http only",
            id="inputs-on-modbus",
        ),
        pytest.param(
            _loop_past_the_inputs,
            r"1\.\.1",
            id="loop-input-past-the-esp32-inputs",
        ),
        pytest.param(
            lambda c: c["lanes"][0].update(face_camera=None),
            "face_camera",
            id="face-required-no-camera",
        ),
        pytest.param(
            lambda c: c["face"].update(min_votes=8), "min_votes", id="votes-exceed-window"
        ),
        pytest.param(
            lambda c: c["lanes"][0].update(face_camera={"url": "cam", "driver": "webcam"}),
            "device index",
            id="webcam-url-not-an-index",
        ),
    ],
)
def test_invalid_config_is_rejected(mutate: Callable[[dict[str, Any]], object], error: str) -> None:
    cfg = example()
    mutate(cfg)

    with pytest.raises(ValidationError, match=error):
        Settings(**cfg)
