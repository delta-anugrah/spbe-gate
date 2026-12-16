"""The IO module a config entry names, shared by the edge (api/lanes.py) and io_check."""

import os

from spbe_edge.config import IoModuleConfig
from spbe_edge.devices.io_esp32 import Esp32HttpRelay
from spbe_edge.devices.io_modbus import ModbusTcpIoModule
from spbe_edge.devices.io_usb import UsbHidRelay

Module = ModbusTcpIoModule | UsbHidRelay | Esp32HttpRelay


def build(mod: IoModuleConfig) -> Module | None:
    """None for a sim module: the tablet's arrive/leave stand in for it."""
    if mod.driver == "modbus_tcp":
        return ModbusTcpIoModule(mod.host, mod.port, mod.unit)
    if mod.driver == "usb_hid":
        return UsbHidRelay()
    if mod.driver == "esp32_http":
        key = os.environ.get(mod.key_env) if mod.key_env else None
        return Esp32HttpRelay(mod.host, mod.port, key)
    return None


def has_loop(module: Module) -> bool:
    """Only a Modbus module reads a loop; a relay board's lane keeps the tablet as its loop."""
    return isinstance(module, ModbusTcpIoModule)
