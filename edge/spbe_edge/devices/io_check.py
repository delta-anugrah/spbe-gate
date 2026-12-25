"""A technician's check of the modbus_tcp IO modules and the usb_hid or esp32_http relay boards
before trucks come, on the PC SPBE (a relay board has no loop: --open and --close only):

    python -m spbe_edge.devices.io_check                 # each lane's loop, once
    python -m spbe_edge.devices.io_check --watch         # the loops every 0.5 s, until Ctrl+C
    python -m spbe_edge.devices.io_check --open IN-1     # pulse IN-1's barrier relays once
    python -m spbe_edge.devices.io_check --open IN-1 --which 1   # only barrier 1 (relay left)
    python -m spbe_edge.devices.io_check --close IN-1    # pulse its lowering relays (close_coils)
    python -m spbe_edge.devices.io_check --close IN-1 --force    # also with no clear loop read

--close reads the loops of the lane's portal first and refuses unless all read clear (hard rule
3); --force skips that, for a technician who sees the portal clear at a broken or missing loop.

The config is SPBE_CONFIG's file (the edge's own), else config.yaml; --config names another. The
relay numbers saved on the Palang tab win over the file's, as in the edge: the DB is the config's
db.url (SPBE_DB__URL from edge.env, as user spbegate); unreadable, the file's numbers are used."""

import argparse
import asyncio
import os
import sys

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from spbe_edge.config import LaneConfig, Settings, load_config
from spbe_edge.devices.base import FreshInput
from spbe_edge.devices.io_build import Module, build, has_loop
from spbe_edge.devices.io_modbus import ModbusTcpIoModule
from spbe_edge.devices.io_usb import UsbHidRelay
from spbe_edge.devices.relays import with_saved
from spbe_edge.topics import Barriers, chosen_coils

# Palang 1 / Palang 2 as the screens name them; kiri/kanan stay as old aliases
WHICH: dict[str, Barriers] = {
    "1": "left",
    "2": "right",
    "keduanya": "both",
    "kiri": "left",
    "kanan": "right",
}


async def check(
    config: str,
    open_lane: str | None,
    watch: bool,
    which: Barriers = "both",
    close_lane: str | None = None,
    force: bool = False,
) -> int:
    cfg = await _saved(load_config(config))
    modules: dict[str, Module] = {}
    for m in cfg.devices.io_modules:
        if (built := build(m)) is not None:
            modules[m.id] = built
    try:
        return await _check(cfg, modules, open_lane, watch, which, close_lane, force)
    finally:
        for mod in modules.values():
            mod.close()


async def _check(
    cfg: Settings,
    modules: dict[str, Module],
    open_lane: str | None,
    watch: bool,
    which: Barriers,
    close_lane: str | None = None,
    force: bool = False,
) -> int:
    lanes = [lane for lane in cfg.lanes if lane.io.module in modules]
    if not lanes:
        print("Tidak ada jalur dengan IO module selain sim di config.")
        return 1
    failed = False
    for lane_id, close in ((open_lane, False), (close_lane, True)):
        if lane_id is None:
            continue
        pressed = await _press(cfg, modules, lanes, lane_id, which, close, force)
        if pressed is None:
            return 1
        failed = failed or not pressed
    lanes = [ln for ln in lanes if has_loop(modules[ln.io.module], ln.io.loop_input)]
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


async def _press(
    cfg: Settings,
    modules: dict[str, Module],
    lanes: list[LaneConfig],
    lane_id: str,
    which: Barriers,
    close: bool,
    force: bool = False,
) -> bool | None:
    """Pulse a lane's raise (or lower) relays once: True done, False failed, None refused."""
    lane = next((ln for ln in lanes if ln.id == lane_id), None)
    if lane is None:
        print(f"Jalur {lane_id} tidak ada, atau IO module-nya sim.")
        return None
    if which == "right" and len(lane.io.barrier_coils) == 1:
        print(f"{lane.id}: jalur ini hanya punya satu palang, tidak ada palang 2.")
        return None
    if close and not lane.io.close_coils:
        print(f"{lane.id}: jalur ini tidak punya relay turun (close_coils), palang turun sendiri.")
        return None
    if close and not force and not await _portal_clear(modules, lanes, lane):
        return None
    mod, ms = modules[lane.io.module], cfg.timeouts.barrier_pulse_ms
    coils = chosen_coils(lane.io.close_coils if close else lane.io.barrier_coils, which)
    try:
        await asyncio.gather(*(mod.pulse(c, ms) for c in coils))
        print(f"{lane.id}: coil {', '.join(map(str, coils))} dipulse {ms} ms")
    except Exception as e:  # what the technician needs is the reason, not a traceback
        print(f"{lane.id}: palang GAGAL ({_where(mod)}): {e!r}")
        return False
    return True


async def _portal_clear(
    modules: dict[str, Module], lanes: list[LaneConfig], lane: LaneConfig
) -> bool:
    """Every loop under the lane's barriers (IN and OUT may share them) read clear now; else
    print why not. A lane with no loop counts as not clear: only --force lowers there."""
    portal = [
        ln
        for ln in lanes
        if (ln.io.module, ln.io.barrier_coils) == (lane.io.module, lane.io.barrier_coils)
    ]
    for ln in portal:
        mod = modules[ln.io.module]
        if not has_loop(mod, ln.io.loop_input):
            print(f"{ln.id}: tidak ada loop yang bisa dibaca. Pastikan kosong, lalu pakai --force.")
            return False
        idx = ln.io.loop_input
        try:  # afresh, past an ESP32's cached loops
            on = await (
                mod.read_input_now(idx) if isinstance(mod, FreshInput) else mod.read_input(idx)
            )
        except Exception as e:  # unreadable counts as occupied
            print(f"{ln.id}: loop GAGAL dibaca ({_where(mod)}): {e!r}. Palang tidak diturunkan.")
            return False
        if on:
            print(f"{ln.id}: loop ADA kendaraan. Palang tidak diturunkan.")
            return False
    return True


async def _saved(cfg: Settings) -> Settings:
    engine = create_async_engine(cfg.db.url)
    try:
        return await with_saved(cfg, async_sessionmaker(engine))
    finally:
        await engine.dispose()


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
    p.add_argument("--open", metavar="JALUR", help="pulse palang jalur ini sekali")
    p.add_argument("--close", metavar="JALUR", help="pulse relay turun palang jalur ini sekali")
    p.add_argument(
        "--which",
        choices=list(WHICH),
        default="keduanya",
        help="palang mana yang di-pulse dengan --open atau --close: 1, 2 atau keduanya (bawaan)",
    )
    p.add_argument("--watch", action="store_true", help="baca loop terus tiap 0,5 detik")
    p.add_argument(
        "--force",
        action="store_true",
        help="--close tanpa loop kosong (loop rusak atau tidak ada): pastikan sendiri tidak ada "
        "kendaraan di bawah palang",
    )
    args = p.parse_args()
    try:
        which = WHICH[args.which]
        sys.exit(
            asyncio.run(check(args.config, args.open, args.watch, which, args.close, args.force))
        )
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
