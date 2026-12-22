# Palang Darurat and the safe lowering rule (design, 2026-12-22)

Owner: Abel. Branch `feat/palang-darurat` from `dev`, one PR to `dev`.

## Why

- A gate keeper has no way to move a barrier outside a held pass (HOLD override). In an emergency
  (evacuation, fire truck, ambulance, system fault) the barriers must move from the gate page at any
  time, with or without a vehicle in the lane.
- The Developer's Perangkat tab Palang (`edge/spbe_edge/api/barrier.py` `_press`) pulses the relays
  straight on the module: its lowering skips hard rule 3 (never close onto an occupied loop). Only
  the automatic close goes through `LaneIo.close` (`edge/spbe_edge/devices/io.py`), which refuses.

## Rule 1: every lowering goes through `LaneIo.close`

- Automatic (orchestrator `LEFT`), Perangkat's Turun buttons and Palang Darurat's Turun all call
  `LaneIo.close(which)` on the lane's `svc.lane_io[lane_id]`. No other code pulses `close_coils`.
- Refused while: the lane's loop reads occupied (fresh read), is still settling, or is unreadable
  (counts as occupied); or another lane on the same portal holds it or reads occupied.
- `close` returns why it refused instead of a bare bool, e.g. a small result
  `None | "LOOP_OCCUPIED" | "LOOP_UNREADABLE" | "PORTAL_BUSY" | "FAULT"`; the existing
  `BARRIER_CLOSE_BLOCKED` alert stays.
- The HTTP answer for a refused manual close: `409 {"reason": "LOOP_OCCUPIED" | "LOOP_UNREADABLE" |
  "PORTAL_BUSY"}`. The tablet shows, in Indonesian:
  - LOOP_OCCUPIED: "Palang tidak bisa ditutup: masih ada kendaraan di bawah palang."
  - LOOP_UNREADABLE: "Palang tidak bisa ditutup: loop detector tidak terbaca. Tutup langsung di unit palang."
  - PORTAL_BUSY: "Palang tidak bisa ditutup: lajur lain masih memakai palang ini."
- Raising never checks the loop (raising cannot hurt anyone). A manual raise also goes through
  `LaneIo.open(which)` so the lane's barrier state and `_holds` stay right.
- A lane with no loop input (relay board, `watch_loop` False) keeps today's behaviour: no loop to
  read; Palang Darurat's Turun then asks for a second confirmation ("Pastikan tidak ada kendaraan
  di bawah palang").

## Rule 2: Palang Darurat (gate keeper)

- Where: the gate page (`/gate-langsung`, and `/gate` while the live gate is off), a red button
  "Palang Darurat" always visible in the page header, whatever state the lanes are in.
- What: a dialog per portal (a shared IN-1/OUT-1 portal is one row, "Gate 1 (masuk & keluar)", as
  Perangkat names it): Palang 1 / Palang 2 / Keduanya, each Naik / Turun. A one-barrier portal shows
  Naik / Turun only. A Turun without its lowering relay is greyed out, as on Perangkat.
- Reason, required before any button works: Evakuasi / kebakaran; Kendaraan darurat (damkar,
  ambulans); Sistem / alat error; Lainnya (typed, `REASON_MIN`..500 characters, `aman()` text).
- One confirmation, then the pulse. Turun answers the refusals of Rule 1 as a warning in the dialog.
- Emergency hold: a Palang Darurat Naik puts the portal on hold. While held, the orchestrator's
  automatic close (`LEFT`) is skipped (logged), so an evacuation keeps the barrier up after a truck
  passes. The hold ends with a Palang Darurat Turun that succeeds, or "Selesai darurat" (ends the
  hold without moving anything). The gate page shows "Mode darurat aktif" on that portal while held.
  The hold is in memory only: an edge restart ends it (safe default: lanes back to automatic).
- Who: a new action `barrier_emergency` on the gate feature in `apps/web/src/lib/features.ts`,
  given to GATE_KEEPER by default; Developer holds every action already. The web proxy sets
  `X-Staff-Id` as for overrides.
- Record: every press (done or refused) writes a `gate_events` row, type `BARRIER`, `attempt_id`
  and `visit_id` NULL (or the lane's current visit if any), payload
  `{"source": "EMERGENCY" | "PERANGKAT", "action": "open" | "close" | "end_hold", "which", "reason",
  "result": "done" | <refusal code>, "staff_id"}`, and a `log.warning` line. The logbook shows it.

## Edge API

- `POST /io/barriers/{lane_id}/emergency` body `{"action": "open" | "close" | "end_hold",
  "which": "left" | "right" | "both", "reason": str}` → 204, or 409 with the refusal reason, 422 for
  a bad reason (`UNSAFE_TEXT`, length), 404 `NO_LANE`, 502 `RELAY_FAILED`.
- `GET /io/barriers` adds `emergency: {"held": bool, "since": datetime | null}` per lane, so the
  gate page and Perangkat both show the hold.
- Perangkat's `open`/`close` keep their paths; `close` now answers the same 409s.

## Not in this change (follow-ups)

- Sending barrier events to the cloud (bpt's `palang` jenis, Event Palang SPBE): today
  `gate_events` BARRIER rows stay on the PC. Separate task across spbe-gate and bpt.
- A barrier already going down cannot be stopped by software; that needs the barrier controller's
  own photocell or auto-reverse (check the UJBS unit). Loop detectors see metal only, not people.

## Tests

- Edge: `LaneIo.close` refusal codes (occupied, unreadable, portal busy, no loop input); Perangkat's
  close refused on an occupied loop (it pulsed before); emergency open/close/end_hold, reason
  validation, hold skips the orchestrator's `LEFT` close and ends on Turun / end_hold / restart; a
  `gate_events` row per press. `make test-edge`.
- Web: access (`barrier_emergency` action: gate keeper yes, a role without it no), the proxy route,
  the dialog (reason required, refusal message shown, greyed buttons); an e2e spec on the gate page
  through `e2e/fake-agent.ts`. `make check`, `make e2e`.
