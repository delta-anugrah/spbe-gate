"""Sim IO module (SPEC-EDGE §3.2): its relays (coils) and inputs live in memory. A scenario or a
test puts a vehicle on a loop by setting that loop's input."""

from spbe_edge.clock import Clock


class SimIoModule:
    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self.coils: dict[int, bool] = {}
        self.inputs: dict[int, bool] = {}  # True: a vehicle on that loop

    async def pulse(self, coil: int, ms: int) -> None:
        self.coils[coil] = True
        try:
            await self._clock.sleep(ms / 1000)
        finally:
            self.coils[coil] = False

    async def set_coil(self, coil: int, on: bool) -> None:
        self.coils[coil] = on

    async def read_input(self, idx: int, fresh: bool = False) -> bool:
        return self.inputs.get(idx, False)
