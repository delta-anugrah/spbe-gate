# Palang Darurat and the safe lowering rule (design, 2026-12-22)

Owner: Abel. Branch feat/palang-darurat from `dev`, one PR to `dev`.

## Why

- A gate keeper has no way to move a barrier outside a held pass (HOLD override). In an emergency
  (evacuation, fire truck, ambulance, system fault) the barriers must move from the gate page at any
  time, with or without a vehicle in the lane.
- The Developer's Perangkat tab Palang (`edge/spbe_edge/api/barrier.py` `_press`) pulses the relays
  straight on the module: its lowering skips hard rule 3 (never close onto an occupied loop). Only
  the automatic close goes through LaneIo.close (`edge/spbe_edge/devices/io.py`), which refuses.

## Rule 1: every lowering goes through LaneIo.close

- Automatic (orchestrator `LEFT`), Perangkat's Turun buttons and Palang Darurat's Turun all call
  `LaneIo.close(which)` on the lane's `svc.lane_io[lane_id]`. No other code pulses `close_coils`, except the bench tool
  `io_check --close` (`edge/spbe_edge/devices/io_check.py`), which reads the loops of every lane on the portal
  first and refuses (occupied, unreadable, or no loop wired) unless `--force` (a technician who sees the
  portal clear at a broken or missing loop).
- Refused while: the lane's loop reads occupied (fresh read), is still settling, or is unreadable
  (counts as occupied); or another lane on the same portal holds it or reads occupied. Each sharing
  lane's loop is read afresh too: unreadable → `LOOP_UNREADABLE`, occupied or still claimed →
  `PORTAL_BUSY`.
- One move at a time per portal: an asyncio.Lock shared by the portal's lanes (LaneIo.portal_lock,
  set by link_portals) covers the check and the pulse of every open and close, so a raise and a
  lowering never interleave.
- A refused hand close (Perangkat, Palang Darurat) keeps the lane's claim. The orchestrator's
  automatic `LEFT` close lets go before the portal check, so the last lane to let go lowers a shared
  barrier.
- `close` returns why it refused instead of a bare bool, e.g. a small result
  `None | "LOOP_OCCUPIED" | "LOOP_UNREADABLE" | "PORTAL_BUSY" | "FAULT"`; the existing
  `BARRIER_CLOSE_BLOCKED` alert stays.
- The HTTP answer for a refused manual close: `409 {"reason": "LOOP_OCCUPIED" | "LOOP_UNREADABLE" |
"PORTAL_BUSY"}`. The tablet shows, in Indonesian:
  - LOOP_OCCUPIED: "Palang tidak bisa ditutup: masih ada kendaraan di bawah palang."
  - LOOP_UNREADABLE: "Palang tidak bisa ditutup: loop detector tidak terbaca. Tutup langsung di unit palang."
  - PORTAL_BUSY: "Palang tidak bisa ditutup: lajur lain masih memakai palang ini."
- Raising never checks the loop (raising cannot hurt anyone). A manual raise also goes through
  `LaneIo.open(which, claim)` so the lane's barrier state stays right. A Perangkat raise does not
  claim the portal (`claim=False`): a technician who forgets Turun never blocks the other lane's
  close, which still reads its own loop. An emergency raise claims it, so only Palang Darurat's
  Turun lowers it.
- A portal where any lane has no loop input (relay board, `watch_loop` False) has no loop to read:
  a hand close there (Perangkat or Palang Darurat) is refused `409 {"reason": "NO_LOOP_CONFIRM"}`
  until the person confirms ("Pastikan tidak ada kendaraan di bawah palang"), sent as
  `confirm_no_loop`. The automatic close on such a lane is unchanged.

## Rule 2: Palang Darurat (gate keeper)

- Where: the gate page (/gate-langsung, and /gate while the live gate is off; also Gate Keluar Saja,
  which is Developer only), a red button "Palang Darurat" always visible in the page header,
  whatever state the lanes are in.
- What: a dialog per portal (a shared IN-1/OUT-1 portal is one row, "Gate 1 (masuk & keluar)", as
  Perangkat names it): six buttons, Naik | Turun side by side in a row per barrier: Palang 1 Naik |
  Palang 1 Turun, Palang 2 Naik | Palang 2 Turun, Palang 1 & 2 Naik | Palang 1 & 2 Turun. With one
  shared lowering relay (`close_coils: [3, 3]`): Palang 1 Naik, Palang 2 Naik, then Palang 1 & 2
  Naik | Turun. A one-barrier portal shows Naik | Turun only. A Turun without its lowering relay is
  greyed out, as on Perangkat. A portal that cannot be held (`holdable` false) says so in the dialog:
  "Palang ini menutup sendiri, mode darurat tidak bisa menahannya."
- No reason (revision 2026-12-22, Abel): the first version asked for one (Evakuasi / kebakaran,
  Kendaraan darurat, Sistem / alat error, Lainnya typed) before any button worked; in an emergency
  that was one step too many. The press is still tied to the named gate keeper (`X-Staff-Id`).
- One confirmation, then the pulse. Turun answers the refusals of Rule 1 as a warning in the dialog.
  Whenever any lane of the portal has no loop (withoutLoop in `apps/web/src/lib/emergency.ts`, also
  on Perangkat), the web asks the second confirmation before a Turun and sends `confirm_no_loop`;
  the edge's 409 `NO_LOOP_CONFIRM` is the backstop.
- Emergency hold: a Palang Darurat Naik puts the portal on hold. While held, the orchestrator's
  automatic close (`LEFT`) is skipped (logged), so an evacuation keeps the barrier up after a truck
  passes. The skip is judged in close(auto=True) under the portal lock, which the emergency raise
  takes too. Only a lane with lowering relays (`close_coils`) can be held: without them the barrier
  drops by itself once the loop clears, so an emergency Naik there raises (204) and sets no hold.
  The hold ends with a Palang Darurat Turun that succeeds and lowers every barrier of the portal
  (`both`, a one-barrier lane, or one shared `[3, 3]` relay; Turun of Palang 1 alone on a
  two-barrier portal keeps it), or "Selesai darurat" (ends the hold without moving anything). The
  gate page shows "Mode darurat aktif" on that portal while held. The hold is in memory only: an
  edge restart ends it, but a raised barrier then stays up until a Turun (the orchestrator closes
  only after a pass).
- Who: a new action `barrier_emergency` on the gate feature in `apps/web/src/lib/features.ts`,
  given to GATE_KEEPER by migration 0031 (`edge/migrations/versions/0031_barrier_emergency.py`); Developer holds every action already. The web proxy sets
  `X-Staff-Id` as for overrides.
- Record: every press (done or refused) writes a `gate_events` row, type `BARRIER`, `attempt_id`
  and `visit_id` NULL (or the lane's current visit if any), payload
  `{"source": "EMERGENCY" | "PERANGKAT", "action": "open" | "close" | "end_hold", "which",
"result": "done" | <refusal code>, "staff_id"}`, and a `log.warning` line. The logbook lists it in
  its own table "Tombol palang manual" (GET /api/logbook → `presses`), e.g. "Palang Darurat: naik
  oleh Budi"; a row saved before the revision still shows its `reason`.

## Rule 3: the barrier goes back up when a loop fills while lowering (revision 2026-12-22, Abel)

- For `timeouts.barrier_reverse_s` (default 6 s) after a successful lowering pulse through
  LaneIo.close (automatic `LEFT`, Perangkat's Turun, Palang Darurat's Turun), every loop of the
  portal is read raw every 20 ms (`REVERSE_POLL_S`), with no debounce. The first occupied read
  pulses the just-lowered barriers up at once (LaneIo.open `claim=False`, no loop check), once per
  lowering, raises the critical alert `BARRIER_REVERSED` and writes a `gate_events` BARRIER row
  `{action: open, basis: REVERSE, which, loop_lane, result}` (no `source`, so the logbook's
  "Tombol palang manual" table leaves it out).
- An unreadable loop does not raise. A new lowering or any other open ends the previous window.
  A lane without a loop has nothing to read: no reverse there.
- On the ESP32 the speed follows the loop push to the hotspot door; without push it can take up to
  the 5 s cache refresh.
- Hard rule 3 is unchanged: this only adds a safety net after a lowering that the loop allowed.
  Loop detectors still see metal only, not people.
- Web proxy: the proxy and the /api forwarder judge one decoded path
  (`apps/web/src/server/edge-path.ts`); a segment that moves the path (`.`, `..`, or holding `/`, `\`
  or NUL once decoded, or badly encoded) answers 404, so a lanes path can never reach the emergency
  route or another edge path.

## Edge API

- `POST /io/barriers/{lane_id}/emergency` body `{"action": "open" | "close" | "end_hold",
"which": "left" | "right" | "both", "confirm_no_loop": bool = false}` → 204, or 409
  with the refusal reason (`NO_LOOP_CONFIRM` included), 422 for no `X-Staff-Id` (`NO_STAFF`) or a
  bad body, 404 `NO_LANE`, 502 `RELAY_FAILED`. No `reason` since the 2026-12-22 revision.
- `GET /io/barriers` adds `emergency: {"held": bool, "since": datetime | null}` and `holdable: bool`
  (true only with `close_coils`) per lane, so the gate page and Perangkat both show the hold.
- Perangkat's `open`/`close` keep their paths; `close` now answers the same 409s and takes the query
  `confirm_no_loop` (default false).

## Not in this change (follow-ups)

- Sending barrier events to the cloud (bpt's `palang` jenis, Event Palang SPBE): today
  `gate_events` BARRIER rows stay on the PC. Separate task across spbe-gate and bpt.
- A barrier already going down cannot be stopped mid-stroke by software; Rule 3 only raises it again
  once a loop reads a vehicle. People need the barrier controller's own photocell or auto-reverse
  (check the UJBS unit). Loop detectors see metal only, not people.

## Tests

- Edge: LaneIo.close refusal codes (occupied, unreadable, portal busy, no loop input); Perangkat's
  close refused on an occupied loop (it pulsed before); emergency open/close/end_hold, hold skips
  the orchestrator's `LEFT` close and ends on Turun / end_hold / restart; a `gate_events` row per
  press; the reverse on a loop filling within `barrier_reverse_s` (`edge/tests/test_io.py`).
  `make test-edge`.
- Web: access (`barrier_emergency` action: gate keeper yes, a role without it no), the proxy route,
  the dialog (six buttons, refusal message shown, greyed buttons); an e2e spec on the gate page
  through `e2e/fake-agent.ts`. `make check`, `make e2e`. Also `apps/web/src/server/edge-path.test.ts`,
  `apps/web/src/app/logbook/_parts/press.test.ts`, `apps/web/src/lib/emergency.test.ts`,
  `apps/web/src/server/access-emergency.test.ts`, `apps/web/src/server/logbook.int.test.ts` and
  `e2e/logbook.spec.ts`.
