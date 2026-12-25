"""Claude as the second plate reader beside the local OCR (pilot, 2026-12-21): one picture (a
whole frame, or a close-up of the plate the local OCR read) goes to the Anthropic Messages API, and
only an answer that passes the Indonesian plate rules (plate_rules.normalize) counts. Never
raises: any failure is just no plate."""

import base64
import logging
import os
import re
from dataclasses import dataclass
from typing import Protocol

import cv2
import httpx
import numpy as np

from spbe_edge.config import AnprClaudeConfig
from spbe_edge.devices.base import Image
from spbe_edge.vision.anpr.plate_rules import Plate, normalize

log = logging.getLogger(__name__)
API_URL = "https://api.anthropic.com/v1/messages"
MAX_SIDE = 1568  # the API scales a larger image down anyway; sending less is faster
PROMPT = (
    "This is a frame from the ANPR camera at an LPG plant's truck gate in Indonesia, or a close-up "
    "of one plate in it. "
    "Read the license plate (TNKB) of the truck at the front of the lane: region code of 1-2 "
    "letters, a number of 1-4 digits, a series of 0-3 letters, for example B 9123 KXA. "
    "Ignore every other text: company names, phone numbers, hull or fleet numbers, words on the "
    "body or tank, and the month-year expiry row under the plate numbers. "
    "Answer with the plate characters only, never a sentence. If no plate is visible or any "
    "character is unclear, answer NONE. Do not guess."
)
# a plate written as one, inside a sentence Claude answered with all the same
IN_TEXT = re.compile(r"\b[A-Z]{1,2} ?\d{1,4} ?[A-Z]{1,3}\b")
UNSURE = re.compile(
    r"\b(none|no|not|cannot|may|might|maybe|likely|possibly|probably|perhaps|appears?|seems?)\b"
    r"|n't|clear|blur|obscur|partial|readable|legible|guess",
    re.IGNORECASE,
)


def plate_in(answer: str) -> Plate | None:
    """The plate Claude answered: the whole answer, or the only one named in a sentence that
    shows no doubt (pc-spbe-01 2026-12-23: 'The plate on the front bumper reads "D 8710 FH"')."""
    if (whole := normalize(answer)) is not None:
        return whole
    if UNSURE.search(answer):
        return None
    found = {p for text in IN_TEXT.findall(answer) if (p := normalize(text)) is not None}
    return found.pop() if len(found) == 1 else None


class PlateFallback(Protocol):
    async def read(self, img: Image) -> tuple[Plate, str] | None: ...


@dataclass(frozen=True)
class ClaudePlateReader:
    key: str
    model: str
    timeout_s: float
    transport: httpx.AsyncBaseTransport | None = None  # tests only

    async def read(self, img: Image) -> tuple[Plate, str] | None:
        """The plate in the frame and Claude's own answer, or None."""
        try:
            async with httpx.AsyncClient(timeout=self.timeout_s, transport=self.transport) as c:
                r = await c.post(
                    API_URL,
                    headers={"x-api-key": self.key, "anthropic-version": "2023-06-01"},
                    json=self._body(img),
                )
                r.raise_for_status()
                body = r.json()
            # Sonnet 5.5 may put a (blank) thinking block first: take the text block
            answer = next((b["text"] for b in body["content"] if b.get("type") == "text"), "")
            answer = str(answer).strip()
        except httpx.HTTPStatusError as e:  # 401 key, 429 limit, 529 overloaded: the code tells
            log.warning("claude plate read failed: HTTP %d", e.response.status_code)
            return None
        except Exception as e:  # never the key or the body in the log
            log.warning("claude plate read failed: %s", type(e).__name__)
            return None
        plate = plate_in(answer)
        if plate is None:
            log.info("claude plate read: no plate (%r, %s)", answer[:160], body.get("stop_reason"))
            return None
        log.info("claude plate read: %s", plate.display)
        return plate, answer

    def _body(self, img: Image) -> dict[str, object]:
        h, w = img.shape[:2]
        if (scale := MAX_SIDE / max(h, w)) < 1:
            size = (round(w * scale), round(h * scale))
            img = np.asarray(cv2.resize(img, size, interpolation=cv2.INTER_AREA), np.uint8)
        ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])
        if not ok:
            raise ValueError("jpeg encode failed")
        image = {
            "type": "base64",
            "media_type": "image/jpeg",
            "data": base64.b64encode(jpg.tobytes()).decode(),
        }
        # Sonnet 5.5 turns thinking off this way (a plate needs none); other models 400 on it
        off = {"thinking": {"type": "between_tools"}} if "sonnet-5-5" in self.model else {}
        return {
            "model": self.model,
            "max_tokens": 256,
            **off,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image", "source": image},
                        {"type": "text", "text": PROMPT},
                    ],
                }
            ],
        }


def build_claude_reader(cfg: AnprClaudeConfig) -> ClaudePlateReader | None:
    if not cfg.enabled:
        return None
    key = os.environ.get(cfg.key_env)
    if not key:
        log.warning("anpr.claude enabled but %s is empty: no Claude fallback", cfg.key_env)
        return None
    return ClaudePlateReader(key, cfg.model, cfg.timeout_s)
