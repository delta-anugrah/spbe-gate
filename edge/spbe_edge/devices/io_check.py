"""A technician's check of the modbus_tcp IO modules and the usb_hid or esp32_http relay boards
before trucks come, on the PC SPBE (a relay board has no loop: --open only):

    python -m spbe_edge.devices.io_check                 # each lane's loop, once
    python -m spbe_edge.devices.io_check --watch         # the loops every 0.5 s, until Ctrl+C
    python -m spbe_edge.devices.io_check --open IN-1     # pulse IN-1's barrier relays once
    python -m spbe_edge.devices.io_check --open IN-1 --which kiri   # only its left barrier

The config is SPBE_CONFIG's file (the edge's own), else config.yaml; --config names another."""

import argparse
import asyncio
import os
import sys

from spbe_edge.config import Settings, load_config
from spbe_edge.devices.io_build import Module, build, has_loop
from spbe_edge.devices.io_modbus import ModbusTcpIoModule
from spbe_edge.devices.io_usb import UsbHidRelay
from spbe_edge.topics import Barriers, chosen_coils

WHICH: dict[str, Barriers] = {"kiri": "left", "kanan": "right", "keduanya": "both"}


async def check(config: str, open_lane: str | None, watch: bool, which: Barriers = "both") -> int:
    cfg = load_config(config)
    modules: dict[str, Module] = {}
    for m in cfg.devices.io_modules:
        if (built := build(m)) is not None:
            modules[m.id] = built
    try:
        return await _check(cfg, modules, open_lane, watch, which)
    finally:
        for mod in modules.values():
            mod.close()


async def _check(
    cfg: Settings,
    modules: dict[str, Module],
    open_lane: str | None,
    watch: bool,
    which: Barriers,
) -> int:
    lanes = [lane for lane in cfg.lanes if lane.io.module in modules]
    if not lanes:
        print("Tidak ada lajur dengan IO module selain sim di config.")
        return 1
    failed = False
    if open_lane is not None:
        lane = next((ln for ln in lanes if ln.id == open_lane), None)
        if lane is None:
            print(f"Lajur {open_lane} tidak ada, atau IO module-nya sim.")
            return 1
        mod, ms = modules[lane.io.module], cfg.timeouts.barrier_pulse_ms
        if which == "right" and len(lane.io.barrier_coils) == 1:
            print(f"{lane.id}: lajur ini hanya punya satu palang, tidak ada palang kanan.")
            return 1
        coils = chosen_coils(lane.io.barrier_coils, which)
        try:
            await asyncio.gather(*(mod.pulse(c, ms) for c in coils))
            print(f"{lane.id}: coil {', '.join(map(str, coils))} dipulse {ms} ms")
        except Exception as e:  # what the technician needs is the reason, not a traceback
            print(f"{lane.id}: palang GAGAL ({_where(mod)}): {e!r}")
            failed = True
    lanes = [ln for ln in lanes if has_loop(modules[ln.io.module])]
    if not lanes:  # relay boards only: no loop to read
        return 1 if failed else 0
    while True:
        for lane in lanes:
            mod = modules[lane.io.module]
            try:
                on = await mod.read_input(lane.io.loop_input)
                state = "ADA kendaraan" if on else "kosong"
            except Exception as e:  # same: the reason, then the next lane
                state, failed = f"GAGAL dibaca ({_where(mod)}): {e!r}", True
            print(f"{lane.id}: loop input {lane.io.loop_input} {state}")
        if not watch:
            return 1 if failed else 0
        await asyncio.sleep(0.5)


def _where(mod: Module) -> str:
    if isinstance(mod, UsbHidRelay):
        return "relay USB"
    if isinstance(mod, ModbusTcpIoModule):
        return f"{mod.host}:{mod.port} unit {mod.unit}"
    return f"ESP32 {mod.host}:{mod.port}"


def main() -> None:
    p = argparse.ArgumentParser(
        description="Cek IO module (palang dan loop): Modbus TCP, relay USB atau ESP32"
    )
    p.add_argument("--config", default=os.environ.get("SPBE_CONFIG", "config.yaml"))
    p.add_argument("--open", metavar="LAJUR", help="pulse palang lajur ini sekali")
    p.add_argument(
        "--which",
        choices=list(WHICH),
        default="keduanya",
        help="palang mana yang di-pulse dengan --open (bawaan: keduanya)",
    )
    p.add_argument("--watch", action="store_true", help="baca loop terus tiap 0,5 detik")
    args = p.parse_args()
    try:
        sys.exit(asyncio.run(check(args.config, args.open, args.watch, WHICH[args.which])))
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
