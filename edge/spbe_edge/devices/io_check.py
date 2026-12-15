"""A technician's check of the modbus_tcp IO modules before trucks come, on the PC SPBE:

    python -m spbe_edge.devices.io_check                 # each lane's loop, once
    python -m spbe_edge.devices.io_check --watch         # the loops every 0.5 s, until Ctrl+C
    python -m spbe_edge.devices.io_check --open IN-1     # pulse IN-1's barrier relay once

The config is SPBE_CONFIG's file (the edge's own), else config.yaml; --config names another."""

import argparse
import asyncio
import os
import sys

from spbe_edge.config import Settings, load_config
from spbe_edge.devices.io_modbus import ModbusTcpIoModule


async def check(config: str, open_lane: str | None, watch: bool) -> int:
    cfg = load_config(config)
    modules = {
        m.id: ModbusTcpIoModule(m.host, m.port, m.unit)
        for m in cfg.devices.io_modules
        if m.driver == "modbus_tcp"
    }
    try:
        return await _check(cfg, modules, open_lane, watch)
    finally:
        for mod in modules.values():
            mod.close()


async def _check(
    cfg: Settings, modules: dict[str, ModbusTcpIoModule], open_lane: str | None, watch: bool
) -> int:
    lanes = [lane for lane in cfg.lanes if lane.io.module in modules]
    if not lanes:
        print("Tidak ada lajur dengan IO module driver modbus_tcp di config.")
        return 1
    failed = False
    if open_lane is not None:
        lane = next((ln for ln in lanes if ln.id == open_lane), None)
        if lane is None:
            print(f"Lajur {open_lane} tidak ada, atau IO module-nya bukan modbus_tcp.")
            return 1
        mod, ms = modules[lane.io.module], cfg.timeouts.barrier_pulse_ms
        try:
            await mod.pulse(lane.io.barrier_coil, ms)
            print(f"{lane.id}: coil {lane.io.barrier_coil} dipulse {ms} ms")
        except Exception as e:  # what the technician needs is the reason, not a traceback
            print(f"{lane.id}: palang GAGAL ({mod.host}:{mod.port} unit {mod.unit}): {e!r}")
            failed = True
    while True:
        for lane in lanes:
            mod = modules[lane.io.module]
            try:
                on = await mod.read_input(lane.io.loop_input)
                state = "ADA kendaraan" if on else "kosong"
            except Exception as e:  # same: the reason, then the next lane
                state, failed = f"GAGAL dibaca ({mod.host}:{mod.port} unit {mod.unit}): {e!r}", True
            print(f"{lane.id}: loop input {lane.io.loop_input} {state}")
        if not watch:
            return 1 if failed else 0
        await asyncio.sleep(0.5)


def main() -> None:
    p = argparse.ArgumentParser(description="Cek IO module (palang dan loop) lewat Modbus TCP")
    p.add_argument("--config", default=os.environ.get("SPBE_CONFIG", "config.yaml"))
    p.add_argument("--open", metavar="LAJUR", help="pulse palang lajur ini sekali")
    p.add_argument("--watch", action="store_true", help="baca loop terus tiap 0,5 detik")
    args = p.parse_args()
    try:
        sys.exit(asyncio.run(check(args.config, args.open, args.watch)))
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
