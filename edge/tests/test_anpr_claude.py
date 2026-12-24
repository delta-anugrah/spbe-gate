"""The Claude fallback plate read: one frame to the Messages API when the local ANPR reads nothing;
an answer that is not an Indonesian plate is dropped, and no failure ever raises."""

import json
from collections.abc import Callable

import httpx
import numpy as np
import pytest

from spbe_edge.config import AnprClaudeConfig
from spbe_edge.vision.anpr.claude import API_URL, ClaudePlateReader, build_claude_reader

FRAME = np.zeros((120, 160, 3), np.uint8)


def _answer(text: str) -> httpx.Response:
    return httpx.Response(200, json={"content": [{"type": "text", "text": text}]})


def _reader(handler: Callable[[httpx.Request], httpx.Response]) -> ClaudePlateReader:
    return ClaudePlateReader(
        key="sk-test", model="claude-test", timeout_s=1.0, transport=httpx.MockTransport(handler)
    )


async def test_a_plate_answer_is_normalized_and_the_request_is_the_messages_api() -> None:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return _answer("B 9123 KXA")

    got = await _reader(handler).read(FRAME)

    assert got is not None
    plate, raw = got
    assert (plate.key, raw) == ("B9123KXA", "B 9123 KXA")
    (req,) = sent
    assert str(req.url) == API_URL
    assert req.headers["x-api-key"] == "sk-test"
    assert req.headers["anthropic-version"] == "2023-06-01"
    body = json.loads(req.content)
    assert body["model"] == "claude-test"
    assert body["max_tokens"] > 0
    (message,) = body["messages"]
    images = [b for b in message["content"] if b["type"] == "image"]
    assert len(images) == 1
    assert images[0]["source"]["type"] == "base64"
    assert images[0]["source"]["media_type"] == "image/jpeg"
    assert images[0]["source"]["data"]
    assert any(b["type"] == "text" for b in message["content"])


async def test_a_thinking_block_before_the_text_is_skipped() -> None:
    blocks = [{"type": "thinking", "thinking": ""}, {"type": "text", "text": "D 8783 FW"}]
    got = await _reader(lambda _r: httpx.Response(200, json={"content": blocks})).read(FRAME)
    assert got is not None and got[0].key == "D8783FW"


@pytest.mark.parametrize("text", ["NONE", "PT PERTAMINA PATRA NIAGA"])
async def test_no_plate_or_a_non_plate_answer_is_dropped(text: str) -> None:
    assert await _reader(lambda _r: _answer(text)).read(FRAME) is None


@pytest.mark.parametrize(
    "text",
    [
        'The plate on the front bumper reads "D 8710 FH".',
        "The plate on the rear of the truck reads **D 8710 FH**",
        "D 8710 FH\n\nThe plate D 8710 FH is on the bumper.",
    ],
)
async def test_the_plate_is_taken_out_of_a_sentence(text: str) -> None:
    got = await _reader(lambda _r: _answer(text)).read(FRAME)
    assert got is not None and got[0].key == "D8710FH"


@pytest.mark.parametrize(
    "text",
    [
        "The plate is partially obscured, it may be D 8710 FH.",
        "I cannot read it clearly: D 8710 FH",
        "One truck shows D 8710 FH, the other B 9123 KXA.",
        "NONE. The hull number is LP 1234 AB.",
        "The tank reads LPG 3 KG and 021 555 1234.",
    ],
)
async def test_an_unsure_or_ambiguous_sentence_reads_nothing(text: str) -> None:
    assert await _reader(lambda _r: _answer(text)).read(FRAME) is None


async def test_an_http_error_reads_nothing_and_logs_its_code_not_the_body(
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert await _reader(lambda _r: httpx.Response(401, text="bad key")).read(FRAME) is None
    assert "HTTP 401" in caplog.text
    assert "bad key" not in caplog.text and "sk-test" not in caplog.text


async def test_a_timeout_reads_nothing() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("slow", request=request)

    assert await _reader(handler).read(FRAME) is None


async def test_a_body_that_is_not_json_reads_nothing() -> None:
    assert await _reader(lambda _r: httpx.Response(200, text="<html>")).read(FRAME) is None


def test_the_reader_is_off_unless_enabled() -> None:
    assert build_claude_reader(AnprClaudeConfig(enabled=False)) is None


def test_enabled_without_a_key_is_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SPBE_ANTHROPIC_KEY", raising=False)
    assert build_claude_reader(AnprClaudeConfig(enabled=True)) is None


def test_enabled_with_a_key_reads_with_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPBE_ANTHROPIC_KEY", "sk-real")
    reader = build_claude_reader(AnprClaudeConfig(enabled=True))
    assert reader is not None
    assert reader.key == "sk-real"
    assert reader.model == AnprClaudeConfig().model
