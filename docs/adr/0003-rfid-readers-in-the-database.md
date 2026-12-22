# ADR 0003: RFID readers are set on a web page, in the database

- Status: accepted
- Date: 2026-12-15
- Deciders: marco (owner)

## Context

The gate's RFID readers and which lane each antenna serves sat in the edge's YAML config (the `rfid_readers` list and each lane's `rfid` key), written once by the setup script. No real reader was ever started by the running edge: the tablet typed the tags. The owner wants the readers added, changed and removed by a Developer from the web app, used by the gate right away, and a desk where a tag is read and registered to a vehicle.

## Decision

The readers and their antennas live in `rfid_readers` and `rfid_antennas` (edge migration 0010), edited on the Reader RFID tab of the Developer-only Perangkat page. The edge reads them every 5 s (`edge/spbe_edge/devices/rfid_readers.py`): it connects, drops or reconnects the readers that changed and rebinds antennas to lanes without a restart. An antenna with no lane is a registration desk, whose reads only reach the Tag RFID tab of Kendaraan and its Pasang tag dialog. A reader needs at least one antenna (the web refuses an empty list since 2026-12-16), and a new one starts with antenna 1 on the first lane: a reader with no antenna on a lane reads tags but never moves the gate. The config no longer holds RFID; an old config's RFID part is ignored with a warning.

## Alternatives

- Keep the readers in the config and write it from the web app: the web app would edit a file the edge only reads at start, so a change needs an edge restart.
- The web app talks to the readers itself: a second connection to a reader that serves one client, and the gate rules (RSSI, rivals, repeats) would live in two places.
- Push changes to the edge instead of reading every 5 s: an extra endpoint and a missed push leaves the edge wrong until the next one; 5 s is fast enough for a setup page.

## Consequences

- A reader is set up on the web page after install; the setup script no longer asks about it (`deploy/pc-spbe/pasang.sh`).
- The edge keeps working offline from the centre: the readers are in its own database.
- Reading the tables every 5 s is one small query; a reader saved with a wrong address shows its error on the page instead of stopping the edge.
- The reader's frame format (antenna from 0, signed RSSI byte) comes from one firmware; OQ #21 until checked on site.
- A second driver, `electron_tcp` (Electron HW-VX6346KL, migration 0035), sends no RSSI: a read's `strength` (0-100) is what lanes compare, from RSSI for `uhf_tcp` and from the read rate for `electron_tcp`; its settings (power, beep, channels, scan time, strength window) are columns of `rfid_readers`, so the page sets them like the address. OQ #29 until checked on site.

## Enforced by

- `edge/tests/test_rfid_readers.py`: the edge runs what the tables hold and follows their changes on reload.
- `edge/tests/test_config.py`: a config with the old RFID keys still loads, without them.
- `apps/web/src/server/rfid-readers.int.test.ts` and `apps/web/src/server/access.test.ts`: only a Developer sets readers.
