"""The IO module a config entry names, shared by the edge (api/lanes.py) and io_check."""

import logging
import os

from spbe_edge.config import IoModuleConfig
from spbe_edge.devices.io_esp32 import Esp32HttpRelay
from spbe_edge.devices.io_modbus import ModbusTcpIoModule
from spbe_edge.devices.io_usb import UsbHidRelay

Module = ModbusTcpIoModule | UsbHidRelay | Esp32HttpRelay
log = logging.getLogger(__name__)


def build(mod: IoModuleConfig) -> Module | None:
    """None for a sim module: the tablet's arrive/leave stand in for it."""
    if mod.driver == "modbus_tcp":
        return ModbusTcpIoModule(mod.host, mod.port, mod.unit)
    if mod.driver == "usb_hid":
        return UsbHidRelay()
    if mod.driver == "esp32_http":
        key = os.environ.get(mod.key_env) if mod.key_env else None
        if not key:  # the firmware may not check one yet (2026-12-16); never silently
            log.warning(
                "io module %s: esp32_http with no key, anyone on its WiFi opens it and its loop "
                "pushes are refused",
                mod.id,
            )
        return Esp32HttpRelay(mod.host, mod.port, key, mod.loops)
    return None


def has_loop(module: Module, loop_input: int) -> bool:
    """A Modbus module reads a loop, an ESP32 board the loops wired to it; any other relay board's
    lane keeps the tablet as its loop."""
    if isinstance(module, Esp32HttpRelay):
        return 1 <= loop_input <= module.loops
    return isinstance(module, ModbusTcpIoModule)
