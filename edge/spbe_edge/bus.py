"""In-process event bus (SPEC-EDGE §2): typed topics under lane/{lane}/, published and read inside
the one edge process (asyncio), no broker. A retained topic (`state`) hands its last value to every
new subscriber."""

import asyncio
from collections import defaultdict
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Generic, TypeVar, cast

from pydantic import BaseModel

M = TypeVar("M", bound=BaseModel)


@dataclass(frozen=True)
class Topic(Generic[M]):
    name: str  # the part of the topic after the lane prefix
    payload: type[M]
    retained: bool = False


class Subscription(asyncio.Queue[M]):
    """One lane's topic, from subscribe() on, in order. Unbounded: a dropped `loop` or `rfid`
    would be a vehicle the gate never saw."""

    def __aiter__(self) -> AsyncIterator[M]:
        return self

    async def __anext__(self) -> M:
        return await self.get()


class Bus:
    def __init__(self) -> None:
        self._subs: defaultdict[tuple[str, str], list[Subscription[Any]]] = defaultdict(list)
        self._retained: dict[tuple[str, str], BaseModel] = {}

    def publish(self, lane: str, topic: Topic[M], payload: M) -> None:
        if not isinstance(payload, topic.payload):
            raise TypeError(f"lane/{lane}/{topic.name} carries {topic.payload.__name__}")
        key = (lane, topic.name)
        if topic.retained:
            self._retained[key] = payload
        for sub in self._subs.get(key, []):
            sub.put_nowait(payload)

    def pending(self) -> int:
        """Messages published but not yet taken by their subscribers (a backlog)."""
        return sum(sub.qsize() for subs in self._subs.values() for sub in subs)

    @contextmanager
    def subscribe(self, lane: str, topic: Topic[M]) -> Iterator[Subscription[M]]:
        key = (lane, topic.name)
        sub: Subscription[M] = Subscription()
        if topic.retained and key in self._retained:
            sub.put_nowait(cast(M, self._retained[key]))
        self._subs[key].append(sub)
        try:
            yield sub
        finally:
            self._subs[key].remove(sub)
