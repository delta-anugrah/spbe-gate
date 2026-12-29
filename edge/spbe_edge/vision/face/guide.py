"""Guided enrollment (SPEC-EDGE §6.4): what the tablet shows while the edge takes the photos. The
crew only looks straight at the camera (Abel 2026-12-30: the head turns asked before cost too many
registrations); a photo or a screen held up is left to liveness and the gate keeper beside them."""

from dataclasses import dataclass


@dataclass
class Progress:
    """A guided enrollment as the tablet shows it."""

    needed: int  # photos
    photos: int = 0
    hint: str | None = None  # why the last frame did not count, as a reason code
