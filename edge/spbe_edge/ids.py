"""UUIDv7 ids (SPEC-DATA): time-ordered, so rows and events sort by creation time."""

import os
import time
import uuid


def uuid7() -> uuid.UUID:
    ms = time.time_ns() // 1_000_000
    rand = int.from_bytes(os.urandom(10), "big")
    value = (
        ((ms & ((1 << 48) - 1)) << 80)  # 48-bit unix ms
        | (0x7 << 76)  # version
        | ((rand >> 68) << 64)  # 12 random bits
        | (0b10 << 62)  # RFC 4122 variant
        | (rand & ((1 << 62) - 1))  # 62 random bits
    )
    return uuid.UUID(int=value)
