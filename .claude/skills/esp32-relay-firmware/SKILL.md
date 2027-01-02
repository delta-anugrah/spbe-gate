---
name: esp32-relay-firmware
description: How Vicki's ESP32 relay board (esp32relay.ino, the barrier relays and loop detectors on the gate WiFi) behaves and how to diagnose it. Use when a barrier does not move, a loop is not seen, the board is unreachable, its settings or key must change, or before reviewing a new firmware version from Vicki.
---

# ESP32 relay firmware

The firmware is not in this repo: Vicki owns it and sends the .ino file. The edge side is
`edge/spbe_edge/devices/io_esp32.py` (relays, `GET /loop`) and `edge/spbe_edge/devices/esp32_loop.py`
(the loop door on port 8039). No password or key goes in this file: they live in the firmware
and in `SPBE_RELAY_KEY` in the PC's edge.env.

## What the board does

- 4 relays on GPIO 26, 25, 33, 32 (IN1..IN4), active low, all OFF at boot and after a restart.
- 2 loop inputs on GPIO 27 and 13: dry contact to GND, internal pull-up.
  Occupied is reported after 50 ms, clear only after 1.5 s steady (radar dropouts must not lower a barrier on a truck).
- The board times each pulse itself, so a WiFi drop never leaves a relay on.
- Settings are stored in flash (namespace `cfg`): SSID, WiFi password, fixed IP, API key, loop push URL,
  default pulse ms, TX power. Saving restarts the board.
- Build: flash frequency 40 MHz (at 80 MHz the board fails at boot with "csum err").
  `-DNO_WIFI` builds a USB-only test without WiFi.

## Interfaces

| Path                                             | Auth                   | What                                                                                             |
| ------------------------------------------------ | ---------------------- | ------------------------------------------------------------------------------------------------ |
| `POST /cmd` form `c=<cmd>` (GET `?c=` works too) | header `X-Key`         | relay command; reply 4 chars, relay 1 first, `1` = on; empty `c` = status                        |
| `GET /loop`                                      | `X-Key`                | one char per loop, `1` = vehicle                                                                 |
| `GET /log`                                       | `X-Key`                | last 20 commands (RAM only), `<secs ago>\t<src>\t<cmd>\t<result>`                                |
| `/` and /settings                                | HTTP Basic, admin      | web page (relay buttons, live loops, history) and the settings form                              |
| loop push                                        | sends `X-Key`          | `POST <url> {"loop": n, "detected": bool}`, 3 tries then dropped (edge resyncs with GET /loop)   |
| USB serial 115200                                | none (physical access) | same commands as /cmd; `net` prints WiFi state; `wifi <ssid><TAB><pass>` saves WiFi and restarts |

Commands: `on <n>`, `off <n>`, `toggle <n>`, `pulse <n> [ms]` (50..10000, out of range uses the default),
`<cmd> all`. Serial prints `IP <addr>` once connected, `LOOP <n> <0|1>` on each loop change,
`AP <addr>` when the setup hotspot opens.

If the gate WiFi is down for over 60 s (at any time, not only at boot) the board opens the setup hotspot
`ESP32-GATE-SETUP`; settings are then at `http://<softap-ip>/settings`. It closes once the gate WiFi is back.

## Diagnose

1. From the PC SPBE, ask the status: `curl -s -X POST -H "X-Key: $SPBE_RELAY_KEY" -d "c=" http://<esp32-ip>/cmd`.
   `401` = wrong key, no answer = board off the WiFi.
2. Pulse one relay: same call with `-d "c=pulse <n> 1500"`. The reply shows it on; the module's LED must light and click.
   Reply says on but no click: wiring or GPIO, ask Vicki.
3. Loops: `curl -s -H "X-Key: $SPBE_RELAY_KEY" http://<esp32-ip>/loop`, then stand a vehicle on the loop.
4. Pushes: Perangkat > Palang shows the board's traffic (what it sent to port 8039 and whether the key matched).
5. No PC at hand: `python -u -m spbe_edge.devices.esp32_loop --esp32 <esp32-ip>` on a laptop (needs `SPBE_RELAY_KEY`),
   or the fake board `python -m spbe_edge.sim.esp32`.
6. Board lost on the network: USB cable, serial 115200, type `net`.
7. Barrier late or still down: the lane shows "Palang tidak merespons" from the first failed raise; the PC tries again
   every 1 s, no new try after 10 s (log: `barrier raise given up`). A lowering is never retried, and a board that comes back
   later raises nothing by itself (docs/SPEC-EDGE.md 3.4).

## Known gaps (check a new firmware against these)

- A command with no relay number (`pulse`, `on`) and the web page's "All ON" fire every relay, raise and lower
  together. The edge never sends that; a person on the web page can.
- One password serves the admin login, the setup hotspot and the factory WiFi default; the factory key is in the source.
  All over plain HTTP. Treat a shared .ino as a leaked key: change the key in /settings and in edge.env.
- The setup hotspot opens whenever the gate WiFi is down for 60 s, also mid-operation.
- One-request-at-a-time web server: a web page left open polls /loop every 0.5 s and can slow the edge's calls.
- No per-command HMAC yet: required before rollout to many SPBEs.
- Internal pull-up is weak for long loop cables: on site prefer an external pull-up or optocoupler.
