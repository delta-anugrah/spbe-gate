# Progress

Newest first. Every entry follows this format:

```markdown
## YYYY-MM-DD · area · title (PR #n / tag)

**1. Result**

- <what changed or now works, one line each>
- Docs: <docs changed, or one sentence why none>

**2. Tests**

| Check             | Result         |
| ----------------- | -------------- |
| `<exact command>` | pass: <counts> |

**3. Needed from you**

- [ ] <concrete action, or "Nothing.">

**4. Next**

- <up to 3 next steps, most important first>

**Decisions** (only when one was made)

- <decision and reason>
```

## 2027-01-02 · edge, web · The barrier never comes down on someone (branch fix/barrier-safety)

**1. Result**

- A pass ends only after the loop was occupied for 3 s (`timeouts.passing_min_s`, the board's 1.5 s clear delay inside it). Shorter: the arms stay up, the pass stays open and Selesai shows.
- The two arms go down one after the other. The loop is watched from before the first and read again before the second: occupied or unreadable stops the lowering and raises both.
- Naik by hand cuts a lowering short. A cut lowering is followed by a second raise 3 s later, as the ESP32 may still get the cut command late.
- "Tertutup" shows only once the lowering was answered. Otherwise a red line with Turun. Reset lets go of the portal, so that Turun is accepted.
- The other lane of the gate shows the arms at once, not at its next tick (found by CI: its screen was 0.5 s late in one run).
- No PC update while an arm moves or is still watched, or Palang Darurat holds it.
- From BPT Auto: an empty consent date never overwrites the gate's own; plates and codes that swap within one page are saved at once; a truck of a PT Nonaktif is held at the IN lane with a dialog, and may leave.
- Docs: SPEC-EDGE 3.4, SPEC-SYNC-BPT, FLOW-GATE, STATUS, TODO (T-148), the PC README, two skills.

**2. Tests**

| Check                                              | Result                                                                                                                      |
| -------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| `make test-edge`                                   | 1,806 pass, 7 skipped, 3 failed: `edge/tests/test_evidence_gate_unchanged.py`, the worker got no turn in 20 s on a busy Mac |
| `edge/tests/test_evidence_gate_unchanged.py` alone | pass: 29 on the third run (load 10); 1 failed on the second (load 25), another case each time                               |
| `make test` (Node 26)                              | pass                                                                                                                        |
| `make test-web-db`                                 | pass: 190                                                                                                                   |
| `make e2e`                                         | pass: 114                                                                                                                   |
| The real arms, loop and ESP32                      | not tested (T-148)                                                                                                          |

**3. Needed from you**

- [ ] OK to merge and release; then T-148 at the site, with nobody under the arms.

**4. Next**

- T-148. Left from the audit: a lowering that timed out may run late on the ESP32 (A5-F6, bench test), and the OUT lane is silent for a truck with no open visit (A5-F11).

**Decisions**

- 3 s on the loop counts as a truck (Abel). Consent has no withdrawal feature (Abel).

## 2027-01-01 · edge · A person on the loop is not a truck (branch feat/no-vehicle)

**1. Result**

- A passage only the loop saw is written `NO` with `checking` and settled once by `spbe-rekam`. Empty road: `NO_VEHICLE`. The checker says unclear: YOLOX-tiny looks at up to 4 whole pictures and stops at the first vehicle. A vehicle stays `NO`, a person alone is `NO_VEHICLE`, a motorcycle alone is `MOTORCYCLE`, anything unsure is `NOT_SEEN`.
- The model runs on one thread, is loaded only for such a passage and freed after it. No Claude call. The loop's sensitivity, the barrier's safety and the gate process are untouched.
- Docs: SPEC-EDGE 3.8, STATUS, DEVELOPMENT, TODO (T-129).

**2. Tests**

| Check                                                                       | Result                                                                                                                       |
| --------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| edge pytest, all but the next three files                                   | pass: 1,533, 7 skipped                                                                                                       |
| `edge/tests/test_event_evidence.py`                                         | pass: 206 (the time-out fix after it: its 11 tests rerun, pass)                                                              |
| `edge/tests/test_evidence_gate_unchanged.py`                                | pass: 29, in two halves (23 failed first on a Mac at load 90+: the worker got no turn; dev and the branch then did the same) |
| `edge/tests/test_pasang.py`                                                 | pass: 5                                                                                                                      |
| `edge/tests/test_road_users.py`, `edge/tests/test_events_gate_unchanged.py` | pass: 45, rerun on their own                                                                                                 |
| `ruff check`, `mypy`                                                        | pass                                                                                                                         |
| Real daytime recordings, the code itself, dry                               | 21 runs with a truck: all kept as a vehicle, within 3 pictures; 4 without: 2 person, 2 unsure                                |
| pc-spbe-01, night, rain, a real motorcycle                                  | not tested (T-129)                                                                                                           |

**3. Needed from you**

- [ ] OK to merge and release, bpt v0.0.165 first: the older cloud shows the raw reason.

**4. Next**

- T-129 at the site after a release.

## 2026-12-31 · edge, web · The gate with a dead loop, and each AMT's Face ID status to the cloud (branch feat/gate-tablet-fixes)

**1. Result**

- Loop unreadable (ESP32 off): the IN lane shows Selesai too, after a confirm. It stays when the loop comes back after the truck has gone. The system still refuses to lower the barrier while the loop is unreadable, and then no longer says or logs it closed.
- A tag refused because its truck has just passed is shown on the lane with its plate and a countdown (60 s). "Proses sekarang" skips the rest after a confirm.
- Migration 0040 sends each AMT's Face ID status (`face_registered`, `face_at`) to BPT Auto, never the face. It queues every live AMT once.
- Registering a face: once taken, the camera makes way for one green line and the AMT's name comes into view. The practice mission follows.
- End of Daftar Baru: "Kembali ke Gate" beside "Daftar lagi".
- A Gate Keeper could already delete companies, vehicles and AMTs; a test now holds that.
- Docs: STATUS, FLOW-GATE, SPEC-EDGE, SPEC-DATA, SPEC-SYNC-BPT, DEVELOPMENT, TODO (T-128), skill setup-pc-spbe.

**2. Tests**

| Check                            | Result                                |
| -------------------------------- | ------------------------------------- |
| `uv run --frozen pytest` (edge)  | pass: 1739, 24 skipped                |
| `pnpm exec vitest run` (Node 26) | pass: 702                             |
| `pnpm exec playwright test`      | pass: 111                             |
| `make test-web-db`               | pass: 190                             |
| a real truck with the ESP32 off  | not tested: needs the release (T-128) |

**3. Needed from you**

- [ ] Put bpt v0.0.166 live before a PC gets migration 0040: an older cloud refuses the new keys (`field-asing`) for good.
- [ ] At the site: T-128.

**4. Next**

- Release together with the face fix (T-127) once the cloud is live.

## 2026-12-31 · edge, web · A face is no longer taken for a lookalike (branch fix/face-mixup)

**1. Result**

- The gate compares a face with every active registered crew, not only the crews of the truck's company: before, a crew of another company was read as whoever looked most like them. A match outside the truck's company never counts as that truck's AMT: `CREW_SUBSTITUTE` with `crew_check` on, else `FACE_MISMATCH` without a name (in warn mode a flag, as before).
- `match_threshold` 0.363 → 0.45. The installer raises the old default on a PC too; a value set by hand stays.
- The AMT page (both tabs) lists what to do and what not to do while a face is taken; the Gate page says it in two short lines above the camera until the AMT is matched.
- Docs: SPEC-EDGE, FLOW-GATE, STATUS, DEVELOPMENT, ARCHITECTURE, OPEN_QUESTIONS (22), TODO (T-127), README, deploy/pc-spbe.

**2. Tests**

| Check                                   | Result                                                                                         |
| --------------------------------------- | ---------------------------------------------------------------------------------------------- |
| edge pytest, four parts                 | pass: 1,746, 7 skipped; 2 in `edge/tests/test_pasang.py` failed without `uv run`, pass with it |
| `ruff check`, `mypy`                    | pass                                                                                           |
| `playwright test` (E2E_DB=1, all specs) | pass: 108                                                                                      |
| `make test-web-db`                      | pass: 190                                                                                      |
| LFW simulation, 217 people, 30 crews    | unregistered read as a crew: 1.0-12.3% at 0.363, 0.1-0.6% at 0.45; genuine refused 0.7% → 1.3% |
| pc-spbe-01, real faces at the gate      | not tested (T-127)                                                                             |

**3. Needed from you**

- [ ] Before the install: settle the two crews whose stored faces look like one person. With everyone compared, that person can match the other company's record and be held or flagged at their own truck.
- [ ] Register the faces of the crews without one (30 of 41).

**4. Next**

- T-127 at the site after a release.

**Decisions**

- No margin rule between the best and the second match: in the simulation it hardly helped at 0.40 and above.

## 2026-12-31 · web · Who uses the tablet, sent to BPT Auto (branch feat/staff-events)

**1. Result**

- With `event_log` on, the web app stores sign-in (right or wrong PIN), sign-out, Mulai scan, Reset and every change of a company, vehicle, crew, tag or document in `site_events` (`SIGN_IN`, `SIGN_OUT`, `STAFF_ACTION`), with the staff member's code, name and role. BPT Auto's Pantau SPBE shows them. With the switch off nothing is stored.
- Never stored: a PIN, a typed user name nobody has, an IP or a tag number. Not recorded: a session that ran out, tries refused by the rate limit, cancelling a scan, reading tags from the cloud.
- Docs: SPEC-EDGE, SPEC-DATA, SPEC-SYNC-BPT, STATUS, DEVELOPMENT, TODO (T-126).

**2. Tests**

| Check                                                  | Result                                                                       |
| ------------------------------------------------------ | ---------------------------------------------------------------------------- |
| `make e2e`                                             | 106 pass; `swipe.spec.ts:40` failed once (flaky, on `dev` too), passes alone |
| `make test-web-db`                                     | pass: 190                                                                    |
| `pnpm exec vitest run apps/web`                        | pass: 518                                                                    |
| `typecheck`, `lint`                                    | pass                                                                         |
| The rows through agen-lokasi's checks into Pantau SPBE | pass, on this Mac                                                            |
| pc-spbe-01 and a real tablet                           | not tested (T-126)                                                           |

**3. Needed from you**

- [ ] Tell the staff in writing before this release is installed: where the switch is on, recording starts with the install (T-126).
- [ ] BPT Auto v0.0.162 goes up before this release.

**4. Next**

- Check one shift at the site against Pantau SPBE.

## 2026-12-31 · edge · Failed face scans go to BPT Auto with their photo (branch feat/failed-face-scans)

**1. Result**

- The handover API lists the kept pictures of failed scans, gives one as WebP and takes the acks; agen-lokasi 1.8.0 sends them to BPT Auto, which keeps them 30 days.
- The PC keeps its own copy for 7 days as before, sent or not.
- The app's texts do not mention the sending (Abel, 2026-12-31: internal use); the Developer list no longer says the pictures stay on the PC only.
- Docs: SPEC-EDGE, SPEC-SYNC-BPT, SPEC-DATA, STATUS, DEVELOPMENT, TODO (T-125), ADR 0002, deploy/pc-spbe, CLAUDE.md.

**2. Tests**

| Check                                          | Result                                                                                |
| ---------------------------------------------- | ------------------------------------------------------------------------------------- |
| `uv run pytest` (edge)                         | pass: 1,720, 24 skipped                                                               |
| `uv run ruff check .`, `uv run mypy .`         | pass                                                                                  |
| `pnpm lint`, `pnpm typecheck`                  | pass                                                                                  |
| `pnpm exec vitest run`                         | 680 pass, 1 fail: `packages/core/src/http/ssrf.test.ts`, the same without this change |
| gate, agen-lokasi, nginx and BPT Auto on a Mac | pass: 2 scans stored in the cloud and marked sent                                     |
| on site                                        | not tested (T-125)                                                                    |

**3. Needed from you**

- [ ] The DPIA names these photos: the consent text does not.

**4. Next**

- Release after BPT Auto v0.0.161 is live, then the on-site check T-125.

**Decisions**

- With the photo, 30 days, seen only by the roles a System Manager switches on (Abel, 2026-12-30).

## 2026-12-30 · web · What to do before a face scan is on the screen (branch fix/face-retake)

**1. Result**

- Both AMT tabs show "Supaya wajah cepat terbaca": hold the tablet still, look straight without mask or dark glasses, one person, a bright spot.
- Gate says it in its one line over the face camera; the capture's own line adds "jangan bergerak".
- Docs: STATUS, DEVELOPMENT, TODO (T-124).

**2. Tests**

| Check                                       | Result                                                                                       |
| ------------------------------------------- | -------------------------------------------------------------------------------------------- |
| `pnpm exec playwright test`                 | pass, both projects                                                                          |
| `pnpm exec vitest run`                      | 680 pass, 1 fails on this Mac without this change too: `packages/core/src/http/ssrf.test.ts` |
| `eslint apps/web/src`, `typecheck`, `build` | pass                                                                                         |
| A real tablet                               | not tested (T-124)                                                                           |

**3. Needed from you**

- [ ] T-124 on site after the release.

**4. Next**

- Nothing.

## 2026-12-30 · edge, web · A shaken or odd photo is taken again, not the whole registration (branch fix/face-retake)

**1. Result**

- One photo unlike the others is dropped and taken again within the 30 s; before, it refused the registration with `NOT_SAME_FACE`.
- The photos are compared with the one most like all of them, not with the first: a bad first photo no longer refuses four good ones.
- Registration refuses a shaken photo as `BLUR` ("tahan diam sebentar"); the gate's own check is unchanged.
- Another person taking over after two or more photos is still refused: two dropped photos that are alike end it. After only one photo, that photo is dropped and the second person is registered.
- Docs: SPEC-EDGE 6.2 and 6.4, STATUS, TODO (T-124).

**2. Tests**

| Check                                        | Result                |
| -------------------------------------------- | --------------------- |
| `uv run pytest` (edge, in 4 parts)           | pass: 1733, 9 skipped |
| `uv run ruff check .`, `uv run mypy .`       | pass                  |
| `pnpm run lint`, `format:check`, `typecheck` | pass                  |
| `pnpm exec vitest run apps/web`              | pass: 499             |
| pc-spbe-01 and a real tablet                 | not tested (T-124)    |

**3. Needed from you**

- [ ] T-124 on site after the release.

**4. Next**

- Tune `MIN_STEADY` from the pictures on tab Wajah Gagal.

**Decisions**

- `match_threshold` stays 0.363: lower would let another person in more easily.
- `MIN_STEADY` 0.18 comes from public portraits with a made-up shake, not from tablet photos.

## 2026-12-30 · edge, web · No word about the plate camera while the tag gives the plate (branch fix/no-camera-text-with-tag)

**1. Result**

- With "Plat dari RFID" on, the Gate page no longer shows "Kamera plat", "Membaca plat, silakan tunggu…", "Tidak terbaca" or "Lihat kamera" from the first read of a registered tag. Before, they showed for the ~2.5 s the tag settles, and "Kamera plat: Tidak terbaca" stayed while several trucks were read.
- New snapshot field `plate_by_tag`; the page's `platePass` goes by it. The `TAG_CHOICE` text no longer mentions the plate; its camera picture and "Baca plat lagi" stay, the gate keeper needs them to pick.
- Docs: SPEC-EDGE, STATUS, FLOW-GATE, DEVELOPMENT, TODO (T-123).

**2. Tests**

| Check                                                     | Result                                                                                      |
| --------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| `pnpm run lint`, `format:check`, `typecheck`              | pass                                                                                        |
| `pnpm run test`                                           | 680 pass, 1 fail: `packages/core/src/http/ssrf.test.ts`, fails the same without this change |
| `playwright test` (tablet, pilih-truk, belajar; a subset) | pass: 17                                                                                    |
| `uv run pytest` (edge)                                    | pass: 1204, 11 skipped                                                                      |
| pc-spbe-01                                                | not tested (T-123)                                                                          |

**3. Needed from you**

- [ ] T-123 on site after the release.

**4. Next**

- Release with the next version.

## 2026-12-30 · edge · The evidence worker beside the gate: load, the unchanged gate, plates (branch feat/event-evidence)

**1. Result**

- The worker of 2026-12-29 (plate and photo of each passing from the recording) no longer slows a pass's plate reads: it looks at the gate every 0.05 s and starts nothing new once a pass is open, `ffmpeg` stands still, and its models use one thread. What it has begun still runs on: one model step (130 to 260 ms) or one try at a photo's WebP (a whole WebP took 0.7 to 2 s). Before, the first read of a pass took 72 % longer.
- 2 CPU container, worker always busy between passes, the site's own recordings (2560x1440, key frame each second), Mac in low power mode: a pass's reads 126.3 to 127.2 ms median (+0.7 %), 132.5 to 136.3 ms mean (+2.9 %). The first read alone: +8.0 % median, +12.3 % mean, so its mean is still over the 10 % limit.
- A rush of 11 trucks in 17 minutes of footage, on the same 2 CPUs: ten rows were written 19 minutes after the first file began. The eleventh truck was still in view when the footage ended. The N4500 is slower and not measured.
- 25 full-size recordings of 2026-12-28 (daylight): nine of nine passings with the right way and a photo of the truck, 8 of 9 plates exact, the ninth W read as H.
- A camera without a recording yet no longer stops the worker, and a camera passing without a plate that names the pass is `UNKNOWN`, not `YES`.
- One pass gives at most one `YES`, also when the camera misreads its plate, when two cameras read different plates, and when later vehicles were judged first.
- A "without process" verdict stands: the worker used to forget after two hours that it had seen the vehicle, and changed the row to "turned back". It now says "nobody came" only of footage it has looked at and still remembers.
- A PC clock that is set back no longer hides the vehicles that come after it.
- The worker no longer hangs for good when a scan is broken off in the middle of ffmpeg's output (the database goes away, or the service stops).
- `journalctl -u spbe-rekam` tells of each vehicle (no plate), of a blind camera, of work more than 30 minutes behind, and of the switch being on in a recording mode that has no worker.
- A photo without a plate is taken while the vehicle was there. Two trucks whose recording ended (12:50, 15:03) had a photo of the road before they came, one with two people in it.
- The gate does the same with the worker working, failing, or holding its row locks: `edge/tests/test_evidence_gate_unchanged.py`, 29 scenarios, the worker in the way before every step.
- Docs: SPEC-EDGE 3.8, STATUS, DEVELOPMENT, TODO T-120 and T-121.

**2. Tests**

| Check                                   | Result                                          |
| --------------------------------------- | ----------------------------------------------- |
| edge `pytest`                           | pass: 1717; the 7 tests on real clips run apart |
| `ruff check`, `mypy`                    | pass                                            |
| night, rain, the N4500, the real camera | not tested: needs pc-spbe-01                    |

**3. Needed from you**

- [ ] T-120 on pc-spbe-01 before the switch goes on.

**4. Next**

- T-121, one day against one night.

## 2026-12-30 · edge · The barrier rises again for a truck even when the relay's answer was lost (branch fix/barrier-watch-on-lost-answer)

**1. Result**

- A lowering whose answer never came back (`FAULT`) now also starts the watch that raises the barriers when a loop goes occupied within `timeouts.barrier_reverse_s`. Before, the barriers could come down with no watch. Found in the code, not seen happening.
- Docs: SPEC-EDGE, STATUS, FLOW-GATE, TODO (T-119), `deploy/pc-spbe/README.md`.

**2. Tests**

| Check                            | Result                                         |
| -------------------------------- | ---------------------------------------------- |
| `uv run pytest tests/test_io.py` | pass: 47 (the 2 new ones fail on the old code) |
| `uv run pytest` (edge)           | pass: 1213                                     |
| pc-spbe-01                       | not tested (T-119)                             |

**3. Needed from you**

- [ ] T-119 on site after the release.

**4. Next**

- Release together with the face registration change.

**Decisions**

- `close` still answers `FAULT` and is still never tried again by itself. A relay that cannot be reached at all cannot raise the barriers either: only the barrier controller's own photocell covers that.

## 2026-12-30 · edge, web · Failed face scans: why, with a picture, and no head turn (branch feat/face-refusal-log)

**1. Result**

- A face registration only needs the crew to look straight at the camera: the left and right turns are gone. Someone behind the crew delays the photos instead of failing them at the end.
- The edge log says how each registration ended: the reason, frames per reason, best liveness and sharpness. Never a name or a picture.
- Every failed face scan (registration, gate, Face Check) leaves one picture on the PC for 7 days, shown to a Developer in Perangkat, tab Wajah Gagal.
- Docs: CLAUDE.md rule 2, SPEC-EDGE, STATUS, DEVELOPMENT, TODO, ADR 0002, local-app-qa.

**2. Tests**

| Check                                                          | Result                                                                                  |
| -------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| `uv run pytest` (edge)                                         | pass: 1211                                                                              |
| `make test-web-db`                                             | pass: 184                                                                               |
| `pnpm exec vitest run`                                         | 679 pass, 1 fail on the dev Mac: `packages/core` ssrf.test.ts, not touched here         |
| `pnpm lint`, `pnpm typecheck`, `uv run mypy`, `make dup-check` | pass                                                                                    |
| Playwright, every spec                                         | 97 pass, 5 fail on an overloaded Mac; the 5 pass when repeated (swipe on the third run) |
| pc-spbe-01 and a real tablet                                   | not tested (T-118)                                                                      |

**3. Needed from you**

- [ ] Include the pictures of failed scans in the DPIA (they may show a person who gave no consent).

**4. Next**

- Try T-118 on pc-spbe-01, then tune the thresholds from the pictures.

**Decisions**

- 7 days, on the PC only, Developer only: enough to find the cause, the least personal data kept.

## 2026-12-29 · edge, web · Gate events and passing vehicles (branch feat/site-events)

**1. Result**

- New switch "Catat semua kejadian gate" (`event_log`, off by default): tags, plates, faces, the loop, the barrier, HOLDs and device outages are recorded beside the lanes and handed to agen-lokasi.
- Every vehicle that leaves the loop is judged: through the process, not, or unsure with the reason. A doubt is never an accusation.
- A vehicle no pass knows gets one CCTV photo, in `foto-kejadian` beside the visit photos. No new setting, so a rollback still starts.
- The plate and a photo of each passing come from the plate camera's recording afterwards (`edge/spbe_edge/event_evidence.py`, in `spbe-rekam`, mode `terus`), and a vehicle the loop missed gets a row. The camera never turns "tanpa proses" into "lewat proses", and a misread of the known plate changes nothing. On 42 minutes of full-size footage (2026-12-22, daylight, 4 passings) all four were found with their way and a plate, three exact and one H for W; night, rain and the site PC are not checked.
- The gate does the same with it as without it: `edge/tests/test_events_gate_unchanged.py` plays every scenario both ways.
- Docs: SPEC-EDGE 3.8 and 8, SPEC-DATA, SPEC-SYNC-BPT, ARCHITECTURE, FLOW-GATE, STATUS, DEVELOPMENT, both READMEs.

**2. Tests**

| Check                               | Result                                                   |
| ----------------------------------- | -------------------------------------------------------- |
| edge `pytest`, six shards           | pass: 1435, 1 skipped (the plate evidence, built later)  |
| `ruff check`, `mypy`                | pass                                                     |
| gate, agent and a local bpt cloud   | pass: 61 events on both sides, a 136 s network cut in it |
| the real CCTV, relay and tag reader | not tested: needs pc-spbe-01                             |

**3. Needed from you**

- [ ] Before the switch goes on at a site: measure on its CCTV how long opening takes, and whether it allows a second viewer.

**4. Next**

- The load of the recording's evidence (2026-12-30).

## 2026-12-29 · edge, web · Connection notice, raise retry, in or out (branch feat/connection-notice)

**1. Result**

- The tablet says when its WiFi to the PC is weak (answer over 3 s) or cut off (10 s), and when the barrier's relay is; the sign-in gives up after 20 s instead of spinning.
- A raise that fails is tried again every second, no new try after 10 s; a lowering never, and nothing is raised later by itself. The lane shows "Palang tidak merespons".
- "Masuk atau keluar?" also appears when the exit antenna read the truck's other tag first.
- Docs: SPEC-EDGE, FLOW-GATE, STATUS, DEVELOPMENT, TODO, two skills.

**2. Tests**

| Check                                 | Result                                                                                                                                 |
| ------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| edge `pytest`, four shards            | pass: 1213                                                                                                                             |
| `make test-web-db`                    | pass: 184                                                                                                                              |
| `make test`                           | 678 pass, 1 fail on this Mac: `packages/core/src/http/ssrf.test.ts` "rebinds to loopback", also without this branch; green in dev's CI |
| `playwright test`, desktop and mobile | pass: 102                                                                                                                              |

**3. Needed from you**

- [ ] After the next release: T-117 on pc-spbe-01 and the gate tablet.

**4. Next**

- The gate's WiFi itself: an outdoor 2.4 GHz access point.

## 2026-12-28 · web · Pasang Tag says which vehicle has a tag (branch feat/tag-picker)

**1. Result**

- The vehicle list on Kendaraan, tab Pasang Tag, ends each row with "Belum ada tag RFID" or "Sudah 1 tag", puts those without one first and has a search box (plate or company, spaces ignored).
- New `apps/web/src/components/search-select.tsx`, used there only; every other dropdown is unchanged.
- Docs: DEVELOPMENT.md, STATUS.md.

**2. Tests**

| Check                                                        | Result    |
| ------------------------------------------------------------ | --------- |
| `make check` targets (fmt-check to ai-lint, web build)       | pass: 672 |
| `playwright test --project=desktop kendaraan tablet belajar` | pass: 19  |

**3. Needed from you**

- [ ] After the next release: open the list on the gate tablet.

**4. Next**

- Move the other long dropdowns to it if the tablet test is good.

## 2026-12-28 · web · AMT: the company beside the name (branch feat/enroll-company-name)

**1. Result**

- Registering a face, deleting it, giving or revoking consent and deleting an AMT name the AMT's company too: the agents' list has five names used at two companies each.
- A face taken from the AMT list keeps that line in view; the page scrolled it away under the header before.
- Docs: STATUS, DEVELOPMENT, CLAUDE.md (the new e2e spec).

**2. Tests**

| Check                            | Result  |
| -------------------------------- | ------- |
| `playwright test` (daftar-wajah) | pass: 1 |

**3. Needed from you**

- [ ] Take one AMT's face on the tablet after the release.

**4. Next**

- Release to pc-spbe-01.

## 2026-12-28 · web · Gate: "Lihat kamera" gone once the plate is known (branch fix/tombol-kamera-gate)

**1. Result**

- "Lihat kamera" / "Tutup kamera" is offered only while the pass still waits for a plate, the camera's or the tag's; an opened camera closes once the plate is in.
- An exit that checks the tag alone never offers it. A truck held on its identity still shows the camera by itself, in both directions.
- Docs: STATUS, DEVELOPMENT, TODO (T-111).

**2. Tests**

| Check                                                    | Result   |
| -------------------------------------------------------- | -------- |
| `pnpm exec vitest run apps/web/src/app/gate`             | pass     |
| `playwright test` (`pilih-truk`, `gate-mode`, `belajar`) | pass: 15 |

**3. Needed from you**

- [ ] Look at the Gate page on the tablet after the release.

**4. Next**

- Release to pc-spbe-01; record the manual video's gate parts again.

## 2026-12-27 · edge, web · Rekaman screen: the running mode and decimal GB (branch fix/recording-screen)

**1. Result**

- Perangkat, tab Rekaman names the mode the PC really runs and its file length (`piece_s` in GET /recording); it always described clip mode, also on pc-spbe-01, which records nonstop.
- Sizes count decimal GB, as the recorder's limit does: a full folder read "93,09 GB dari maks 100 GB".
- The text says the oldest recordings go by themselves, so the disk does not fill up.
- Docs: SPEC-EDGE, STATUS, DEVELOPMENT.

**2. Tests**

| Check                                                                          | Result    |
| ------------------------------------------------------------------------------ | --------- |
| `cd edge && uv run pytest tests/test_api_recording.py tests/test_recording.py` | pass: 12  |
| `pnpm exec vitest run apps/web/src`                                            | pass: 484 |

**3. Needed from you**

- Nothing.

**4. Next**

- Release to pc-spbe-01.

## 2026-12-27 · edge, web · One face one AMT, Daftar Baru kept, created dates, voice clips for gate keepers (branch fix/register-duplicate-face)

**1. Result**

- A face already registered is refused with its owner's name, code and company (`FACE_TAKEN`), while capturing, saving and enrolling again.
- Daftar Baru keeps what was filled in when another page is opened or the page reloads; Mulai dari awal empties it after a confirm.
- Column Dibuat (WIB) on Kendaraan, AMT, Perusahaan and Petugas, and in a document's detail.
- Voice clips (`apps/web/public/suara/`) answer the clip for every role and are fetched once per release; each of the 51 was redirected to the whole Gate page for a Gate Keeper, which held up page changes.
- Docs: SPEC-EDGE §6.4, STATUS, DEVELOPMENT, OPEN_QUESTIONS #12, TODO T-6.

**2. Tests**

| Check                                        | Result                                                                                                                 |
| -------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `cd edge && uv run pytest`                   | pass: 1190, 11 skipped                                                                                                 |
| `make test-web-db`                           | pass: 184                                                                                                              |
| `pnpm exec vitest run apps/web/src`          | pass: 483                                                                                                              |
| `pnpm exec playwright test`                  | 96 of 97 pass, `e2e/kendaraan.spec.ts` after its fixture was fixed; `e2e/swipe.spec.ts` fails on and off, on `dev` too |
| `pnpm exec vitest run packages/core`         | 86 of 87 pass; `packages/core/src/http/ssrf.test.ts` (rebind to loopback) fails on `dev` too, on this Mac              |
| The flow as a Gate Keeper in a real Chromium | pass, one-off script; the edge's answers faked                                                                         |
| Two real faces on the site's camera          | not tested: needs somebody at the gate                                                                                 |

**3. Needed from you**

- [ ] After the release: register a face twice at the gate and see the refusal; delete one of any AMT already registered twice.

**4. Next**

- Release to pc-spbe-01.

**Decisions**

- A duplicate face is refused with no override: a warning would let the 1:N check pick the wrong crew. A lookalike above `match_threshold` is refused too.

## 2026-12-27 · web · The Panduan mission "Truk tertahan" plays the warn mode (branch fix/latihan-mode-peringatan)

**1. Result**

- The mission taught the block mode's buttons (Izinkan masuk, then a reason), which no site shows: sites run `enforcement: warn`. It now practises what the gate keeper really sees: a failed face or tag is red, a note is required, then Buka palang and Ya, buka palang.
- The practice backend answers like the edge in warn mode, and the third example (an unregistered truck) still ends in Tolak.
- Docs: STATUS, DEVELOPMENT.

**2. Tests**

| Check                                                                   | Result   |
| ----------------------------------------------------------------------- | -------- |
| `pnpm exec vitest run apps/web/src/lib/learn apps/web/src/lib/practice` | pass: 32 |
| `E2E_DB=1 pnpm exec playwright test e2e/belajar.spec.ts`                | pass: 11 |
| `tsc`, `eslint`, `prettier`, web production build                       | pass     |

**3. Needed from you**

- [ ] Nothing.

**4. Next**

- Try the mission on the real Tab A11 (T-62).

## 2026-12-26 · gate · A truck leaving through lane IN can be moved to lane OUT (branch feat/wrong-direction)

**1. Result**

- A truck that never got recorded coming in was taken by lane IN when it left (7 "wrong side" reads on pc-spbe-01, 24 to 26 Dec, at the very times of the photos from behind). When lane OUT's antenna read it first, the tablet now asks "masuk atau keluar?"; a button moves any known truck to lane OUT (`POST /lanes/{lane}/to-exit`), which still asks for a reason.
- The question never holds the pass or opens the barrier. Not yet tried with a truck.
- Docs: SPEC-EDGE §3.3 and §7, STATUS, DEVELOPMENT.

**2. Tests**

| Check                                     | Result                       |
| ----------------------------------------- | ---------------------------- |
| `pytest tests/test_to_exit.py` and 3 more | pass: 68                     |
| `e2e/pilih-truk.spec.ts`                  | pass (see the PR for counts) |

**3. Needed from you**

- [ ] On site: one truck out without an entry record, and one normal truck in (no question expected).

**4. Next**

- Tune `OUT_FIRST` (30 s) on the site's log if the question comes for trucks coming in.

## 2026-12-26 · web · Photos open large (branch feat/photo-zoom)

- A press on a plate or face photo (Riwayat, Gate, Perangkat) opens it in a dialog with Perbesar / Perkecil up to 5x; a press on
  the photo zooms 3x on that spot and back. No library: a scrolling box in `apps/web/src/components/photo-zoom.tsx`.
- Test: `e2e/logbook.spec.ts` opens a photo, zooms, and closes it with the steps dialog still open.
- Loading: a turning ring around the mark with "Memuat…" (Palang Darurat showed its own title, which read as finished); a live
  camera says "Menunggu gambar kamera…" until its first picture instead of a broken image.
- Tabs are one bar of equal buttons, the open one filled; AMT's read Daftarkan Wajah and Cek Wajah (were Daftar Wajah, Uji Wajah).
- The header keeps the page's whole name up to 760 px wide (the down alert keeps its dot): GATE KELUAR read "GAT…" at 633 px.
- Nomor Plat lists only the lanes with a camera on the Kamera ANPR page: OUT-1 has none at UJBS (`edge/spbe_edge/api/anpr.py`).
- Docs: STATUS, DEVELOPMENT.

## 2026-12-26 · web · Every tablet API call answered 500 over HTTPS (branch fix/api-v1-over-https)

- Cause: `apps/web/src/proxy.ts` rewrote /api/v1/x to /api/x. Next names the server 127.0.0.1 in one place and localhost in the
  other, so it took the rewrite for another server and called itself, with TLS when `spbe-tls` says the request was
  HTTPS: `EPROTO`, 500. On pc-spbe-01 this broke login and every button on the tablet in v0.1.43 to v0.1.46.
- Fix: the rewrite is in `apps/web/next.config.ts` (internal), as `afterFiles` with `caseSensitiveRoutes`. As `beforeFiles`,
  which ignores that switch, /API/v1/x with a prefetch header reached an API without the sign-in check (found in review,
  never released); the same spec now tries seven other spellings.
- Test: `e2e/security.spec.ts` sends `x-forwarded-proto: https`; it answered 500 on the old code and 422 on the new.
  The e2e suite only used plain HTTP before, and the update's own check asks the edge, not the web app over HTTPS.

## 2026-12-25 · web, edge · Abel's 27 corrections on the tablet's screens (branch feat/menu-ringkas)

**1. Result**

- Gate: the barrier's state sits right of the lane's title; Otomatis and Manual are the same width, each explained under them; a vehicle nobody registered has a button that opens its registration with the plate filled in.
- Palang Darurat draws where Palang 1 (level with the reader and the plate camera) and Palang 2 are, on a lane with two barriers.
- Daftar Baru: numbered circles for the steps, AMT renamed by what they drive (Skid Tank, Truk Agen), the tag is fitted without leaving the page, read by any reader in use (IN, OUT or desk).
- The tag's side is no longer asked: the first is stored SOPIR, the second KENEK (PC and cloud keep one active tag per side).
- Documents: LO (Truk Agen) first, LO (Skid Tank), SPA (Skid Tank); LPG 3 kg first; the note is optional, blank is stored as "Dibuat manual di tablet". The gate takes a skid tank's LO when it names that skid tank (`_doc_problem`).
- Lists: Dokumen filters by state and shows the vehicle's type beside the plate; Kendaraan filters by having a tag. Pasang Tag's vehicle picker no longer waits for a reader.
- Vehicle type Truk BPT (the existing `OWNER`): at gate IN it takes the usual steps (RFID, plate, face, APD) and skips only the document number; the KIR is still checked. The gate keeper may register one too (Abel 2026-12-26). Every registration is audited (`VEHICLE_CREATED`).
- Found in review and fixed: Daftar Baru's "Ganti tag" only added a tag (the old one kept opening the gate), so it now says a second tag and stops at two; its vehicle type can no longer move the truck to another company; a skid tank's LO for cylinders is refused (`DOC_WRONG_TYPE`), or its count would be booked as kg received; tapping the other gate no longer bounces back to a truck already waiting; the practice survives an edge restart. Old words (teknisi, Anda, truk for any vehicle) replaced in the gate keeper's texts.
- Docs: STATUS, SPEC-EDGE, SPEC-DATA, FLOW-GATE, DEVELOPMENT, TODO T-102.

**2. Tests**

| Check                                               | Result                                                                                                                                        |
| --------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| tsc (web, e2e), eslint, prettier, `check-doc-links` | pass                                                                                                                                          |
| `pnpm exec vitest run`                              | 658 pass, 1 fail: `packages/core/src/http/ssrf.test.ts` (rebind), known on this Mac                                                           |
| `make test-web-db`                                  | pass; 4 PIN tests hit the 5 s limit on the busy Mac, 30 pass when run alone                                                                   |
| edge ruff, mypy                                     | pass                                                                                                                                          |
| `cd edge && pytest`                                 | 1182 pass on the final code (2026-12-26), with the edge's own Python first on PATH                                                            |
| Playwright desktop (51)                             | 43 pass at first; the other 8 (Mac asleep, and the mode hint bug, fixed) pass on the rerun                                                    |
| Playwright, desktop and phone size (77)             | 70 pass, 7 fail on time limits with the dev Mac at load 250; the five Belajar missions pass on the final build, CI's run decides for the rest |
| Screens at 533x837 and 893x477, light and dark      | looked at: gate, Palang Darurat, unknown vehicle, Kendaraan, Pasang Tag, Dokumen, Daftar Baru, Panduan                                        |
| A real Galaxy Tab A11, a real tag and barrier       | not tested: no device here                                                                                                                    |

**3. Needed from you**

- [ ] Register a face for each Truk BPT's driver, under that truck's company: without one the gate holds the truck (or flags it in warn mode).

**4. Next**

- Merge after PR #191, then try it on the Tab A11 (T-112).

## 2026-12-25 · web · Nine menus for the gate keeper, checked on the Tab A11's screen sizes (branch feat/menu-ringkas)

**1. Result**

- The gate keeper's menu is nine pages in three groups, all in view upright without scrolling: Gate, Dokumen, Riwayat Kendaraan; Daftar Baru, Kendaraan, AMT, Perusahaan; Petugas, Belajar.
- Skid tank, Truk agen and Plat are switched off by migration 0038; a Developer still sees them, marked Nonaktif, and can switch them on again on Setelan Gate, tab Halaman.
- The demo gate is closed to every role but the Developer while the real one is on: a tag simulated there reaches the real lane and barrier.
- Merged pages: Daftar RFID is Kendaraan's tab Pasang Tag, Face ID is AMT, Gate Keluar Saja and the demo gate are Developer > Uji Gate, Halaman moved to Setelan Gate. Old addresses redirect.
- The device lights are one line while all are up. The tablet's header has no theme button any more (it is on Akun), so "Gate masuk" is no longer cut.
- On its side: the checklist sits above the details, "Face ID cocok" is one line instead of a full column, and the backdrop truck no longer sits behind text. Daftar Baru's search box has its icon again.
- `E2E_AGEN_PORT` lets two sessions run `make e2e` at once.
- Docs: STATUS, DEVELOPMENT, SPEC-DATA, SPEC-EDGE, FLOW-GATE, TODO T-112, the new-worktree skill, the PC README.

**2. Tests**

| Check                                                                                                     | Result                                                                                                          |
| --------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| `playwright test` (E2E_DB=1, all specs, longer time limits: the Mac was at load 25-50)                    | 69 pass, 2 fail: `swipe.spec.ts:40` on both projects, flaky under load on `dev` too; 7 of 8 when repeated alone |
| `pnpm exec vitest run`                                                                                    | 647 pass, 1 fail: `packages/core/src/http/ssrf.test.ts` rebind, known on this Mac                               |
| `make test-web-db`                                                                                        | pass: 180                                                                                                       |
| `uv run ruff check .`, `uv run mypy .`                                                                    | pass                                                                                                            |
| `uv run pytest tests/test_migration_0038.py tests/test_migration_0012.py tests/test_migrasi_hak_akses.py` | pass: 4; the rest of the edge suite not run, no other edge code changed                                         |
| Every page, the gate's states, dialogs and dark mode photographed at 533x837 and 893x477                  | pass: no sideways scroll, no cut button or title                                                                |
| Tab A11 itself                                                                                            | not tested: no tablet here (TODO T-112)                                                                         |

**3. Needed from you**

- [ ] Check it on the Tab A11 after the release (TODO T-112).

**4. Next**

- Make the manual book on this menu.

**Decisions**

- Pages keep their feature codes, so no role loses a right. A role with only the demo gate has no gate page once the real one is on: give it Gate on Hak Akses.
- Plat is switched off, not deleted: it can play a recorded gate video, which Perangkat cannot.

## 2026-12-25 · web · Belajar: guided practice for the gate keeper (branch feat/belajar)

**1. Result**

- After the owner's review (2026-12-25): the page is called Panduan and says it is a tutorial; the words are kendaraan, dokumen, diproses and Gate Keeper; the lesson waits for its screen to load before it draws anything; the browser test now plays Kendaraan keluar too.
- New page Belajar: five missions on the real screens (the screen itself, truck in, truck out, a held truck, Daftar Baru), one lit part and one card per step; Keluar latihan at any time, repeatable from the menu.
- The practice answers itself in the browser; nothing it does reaches the lanes, the barrier or the database. A real truck closes it and opens the gate.
- A Gate Keeper's first sign-in on a tablet opens it once.
- The words follow the screens' own (AMT, Riwayat Kendaraan, BPT Auto), and the first mission explains the new Otomatis / Manual switch.
- With the on-screen keyboard up, or with little room, the card shrinks to a low strip so the field stays readable.
- Docs: STATUS.md, DEVELOPMENT.md, TODO.md (T-62), CLAUDE.md (e2e list).

**2. Tests**

| Check                                                                                          | Result                                                                                                                                   |
| ---------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `vitest run` (after merging `dev`)                                                             | 655 pass, 1 fail: `packages/core/src/http/ssrf.test.ts` rebind, known on this Mac                                                        |
| `playwright test e2e/belajar.spec.ts` (E2E_DB=1)                                               | 8 pass: four missions to their end, and Daftar baru with a keyboard up at the Tab A11's two sizes (field and card both in sight)         |
| `playwright test` (E2E_DB=1, the other 15 specs)                                               | all pass but `swipe.spec.ts:40`, which fails now and then: 3 of 16 runs here, 6 of 32 on plain `dev`                                     |
| every mission played frame by frame at 533x837 and 893x477, before the merge                   | pass: no jump of the light or the card, only `GET /api/v1/lanes*` left the browser; also dark, reduced motion, 1440x900 and a slowed CPU |
| Android 15 emulator, 800x1340 at 240 dpi, real Chrome and on-screen keyboard, before the merge | pass: all five missions played by real taps; upright was not played again after the last fix (a press step now puts the keyboard away)   |
| Tab A11 itself                                                                                 | not tested: no tablet here                                                                                                               |

**3. Needed from you**

- [ ] Check the words of the lessons (`learn.*` in `apps/web/messages/id.json`).
- [ ] Play one mission on the Tab A11 and say whether it is smooth.

**4. Next**

- PR to `dev`, then a release for pc-spbe-01.

**Decisions**

- Practice data lives in the browser, not on the demo gate: the demo Gate page uses the same lanes API as the real one.

## 2026-12-25 · edge, web · Device outage history for the Developer (branch feat/riwayat-alat)

**1. Result**

- Perangkat has a tab Riwayat Putus (Developer only): each time an RFID reader, plate camera, relay board or CCTV camera went down, since when, until when and for how long, with a type and date filter, search, sort and pages.
- The edge checks its devices every 10 s and writes one row to `device_heartbeats` when a state has held for 30 s, stamped with when it began. Shorter dips are not recorded, and nothing is while the PC or the edge is off. A simulated reader is left out.
- Rows are kept 90 days; an outage that is still open is kept however old it is.
- The health answer reads the same device states as before, from one shared function.
- Docs: SPEC-EDGE §3.7 and §7, SPEC-DATA, STATUS, DEVELOPMENT, TODO T-114.

**2. Tests**

| Check                                                                                                | Result                                      |
| ---------------------------------------------------------------------------------------------------- | ------------------------------------------- |
| `uv run pytest` in three parts, load average above 90                                                | 1151 passed, 11 skipped, 3 failed on timing |
| `uv run pytest` on the three files of those failures plus `edge/tests/test_device_history.py`, alone | pass: 98                                    |
| `uv run mypy .` and `uv run ruff check .`                                                            | pass: 248 files                             |
| `pnpm exec vitest run apps/web/src`                                                                  | pass: 436                                   |
| `make test-web-db`                                                                                   | pass: 181                                   |
| `playwright test tablet --project=desktop`                                                           | pass: 3                                     |
| On pc-spbe-01                                                                                        | not tested: needs a release                 |

**3. Needed from you**

- [ ] Go-ahead to push and open the PR to `dev`.
- [ ] After the release: unplug a device on site for a minute and read the tab (T-114).

**4. Next**

- Send the devices that are down with agen-lokasi's routine report, so BPT Auto can show them (T-114).

**Decisions**

- `device_heartbeats` holds one row per change instead of one per check, and is kept 90 days instead of 7: a week is too short to see a device that fails now and then, and the rows are few.

## 2026-12-25 · edge · A local plate read that is not the tag's is checked by Claude (branch feat/anpr-compare-claude)

**1. Result**

- The tag's own plate still wins at once, whoever read it. Any other local read goes to Claude first, as a close-up of that plate; when they differ, Claude's plate is used.
- Claude's own first answer, when it is not the tag's plate, waits for a live local read of the tag's plate. Without a tag it is used at once.
- Offline, slow or no answer: the plate already read is used, at most 4 s later and always 1 s before `identify_s` ends.
- Claude's own tries still send whole frames. The log says `lane IN-1: local read <plate>, claude <plate | the same | no answer>`.
- Docs: SPEC-EDGE §4 and §5, STATUS M6, TODO T-113, OPEN_QUESTIONS #28, deploy/pc-spbe/README, config.example.yaml.

**2. Tests**

| Check                                                   | Result                                                                                                         |
| ------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `pytest` (edge, in three parts)                         | 1,155 pass, 11 skipped, 4 fail on an overloaded Mac                                                            |
| `pytest tests/test_anpr_service.py` alone (2 of the 4)  | pass: 36, four runs of four; both rely on short fixed waits                                                    |
| `pytest tests/test_pasang.py` (2 of the 4)              | 2 fail, on unchanged `dev` on this Mac too; not touched here                                                   |
| `ruff check`, `mypy .`                                  | pass                                                                                                           |
| 64 labelled plate crops from UJBS, read blind by Claude | 64 right; the local reader 44. Read by a newer Sonnet in a chat session, not by the gate's `claude-sonnet-5-5` |
| A real truck at the gate                                | not tested: needs a release on pc-spbe-01 (TODO T-113)                                                         |

**3. Needed from you**

- [ ] The truck test on pc-spbe-01 after the release (TODO T-113).

**4. Next**

- Compare the match rate on the Cek Kamera Plat tab before and after the release, and watch the API cost.

**Decisions**

- Close-ups only for a plate the local reader found: cut from the tallest text lines, 3 of 6 UJBS frames showed the truck's lettering instead of its plate.
- Straightening tilted plates is left out: no gain at the camera's new exposure (39 of 63 right either way).

## 2026-12-25 · edge, web · The RFID tag always wins, camera misreads for the Developer only, exit photo with the truck, faster menus (branch feat/plat-rfid-kamera)

**1. Result**

- "Plat dari RFID" is on by default, also on installed PCs (migration 0036); a Developer can still switch it off.
- Several trucks' tags and a camera plate of yet another truck: the gate keeper picks (`TAG_CHOICE`). Only a plate they typed is a `PLATE_RFID_MISMATCH` (`RFID_MISSING` with `tag_check` off).
- The gate screen shows no camera plate while the tag decides or while the gate keeper picks. The camera's result per truck is on Perangkat, tab Cek Kamera Plat (Developer only), never in the Logbook; the read goes on through the document check and stops at the face check.
- The same tab lists every plate read try (picture, model, raw text, result beside the tag) with a summary per model; pictures are kept 14 days.
- The gate-out CCTV photo waits for the truck: at the loop, at the latest 6 s after the barrier opens or when the pass ends. Gate-in is unchanged.
- The Gate page's plate camera is live only while the truck is held on its identity, or by "Lihat kamera"; the picture is 480 px at 2 fps (was 1280 px at 5 fps, 1.5 MB/s).
- Menus: a pressed link closes the live pictures and is marked while it opens, and a poll never overlaps the one before.
- Docs: SPEC-EDGE §3.3, §4.1, §4.3, §4.4, §5, §7, SPEC-DATA, SPEC-SYNC-BPT, FLOW-GATE, STATUS, DEVELOPMENT, TODO T-111.

**2. Tests**

| Check                                                 | Result                                                                    |
| ----------------------------------------------------- | ------------------------------------------------------------------------- |
| `uv run pytest` (edge, in three parts)                | pass: 1,134, 11 skipped                                                   |
| `uv run ruff check .`, `uv run mypy .`                | pass                                                                      |
| `vitest run --config vitest.int.config.ts`            | pass: 180                                                                 |
| `vitest run --coverage`                               | 606 pass, 1 fail: `packages/core/src/http/ssrf.test.ts`, not touched here |
| `playwright test pilih-truk tablet logbook` (desktop) | pass                                                                      |
| A real truck at the gate                              | not tested: needs the release on pc-spbe-01 (TODO T-111)                  |

**3. Needed from you**

- [ ] The truck test on pc-spbe-01 after the release (TODO T-111).

**4. Next**

- Tune `PHOTO_WAIT` on the site's photos, and judge the plate camera from the Cek Kamera Plat tab.

**Decisions**

- RFID always wins over the camera, and the gate keeper is never told of a misread (Abel 2026-12-25). Accepted risk: a tag moved to another truck shows only on the Developer's tab.

## 2026-12-24 · web · A Developer deletes test documents and logbook records (branch feat/hapus-data)

**1. Result**

- Hapus on Dokumen (gate-made or cloud) and on Logbook (a finished or cancelled visit, a pass without a visit), for a Developer only; soft delete, sent to the cloud by the outbox, audited.
- Refused while a truck is inside (`VISIT_INSIDE`, `DOCUMENT_IN_USE`) or a lane still works on the pass (`PASS_RUNNING`). `COMPANY_IN_USE` now says how many vehicles, crews and documents are left.
- Docs: STATUS.md (Logbook, Perusahaan, Dokumen), SPEC-EDGE.md (endpoints).

**2. Tests**

| Check                                                                                | Result                                                                                                           |
| ------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------- |
| `make test-web-db`                                                                   | pass: 179                                                                                                        |
| `make test`                                                                          | 599 pass, 1 fail: ssrf rebind, known on this Mac                                                                 |
| `pytest tests/test_inbox_dokumen.py tests/test_inbox_master.py tests/test_outbox.py` | pass: 103, after `test_locked_row_follows_only_the_conflict_flag` lost its fixed date (it expired on 2026-12-24) |

**3. Needed from you**

- [ ] Nothing.

**4. Next**

- Try it on a site tablet after the next release.

## 2026-12-23 · edge, web · Several trucks at the gate: registered tags only, the gate keeper picks (branch feat/antrean-rfid)

**1. Result**

- Only a registered truck's tag starts or changes a pass; an unregistered one is shown on an idle lane for 30 s (`unknown_tag`).
- Several registered trucks read and no plate: HOLD `TAG_CHOICE`; the gate keeper picks and confirms on the tablet (`POST /lanes/{lane}/pick-vehicle`), a Logbook step with their name and the tags read. A plate that fits none of the tags is `PLATE_RFID_MISMATCH`, as strict as with one tag.
- A tag-only decision waits `timeouts.tag_settle_s` (2.5 s), so gate OUT and "Plat dari RFID" answer that much later.
- A pass whose truck left without the loop ends by itself after 5 minutes (`TAG_GONE`), never once the barrier was told to open.
- `TAILGATE`: a warning (2 min on the tablet, a Logbook line) when another truck's tag stays strong while the loop stays occupied. A guess, to tune at the gate.
- "Update sekarang" from the cloud empties the lanes at once (`kosongkan` on `POST /api/v1/maintenance-hold`, 2026-12-24): passes whose barrier has not opened end with the reason `UPDATE`, one opening or passing still finishes. Needs agen-lokasi 1.6.0.
- API names (Abel 2026-12-24): every address of the web app and the edge is under /api/v1, and Indonesian or verb names became English nouns: `GET /api/v1/updates` and `POST /api/v1/updates/checks` (were pembaruan, pembaruan/cek), `POST /api/v1/maintenance-hold` (pemeliharaan), `POST /api/v1/lanes/{id}/ppe` (apd), `POST /api/v1/sop/visits/{id}/goods-issue` (gi) and `handover` (bast), `PATCH /api/v1/documents/{id}` (was a POST to edit). agen-lokasi's counter: `POST /v1/agent/documents/lookup`, `POST /v1/agent/documents/sync`, `POST /v1/agent/rfid-tags`, the old name tried on a 404. The addresses without v1 still answer, and an older updater's hold under its old name.
- Docs: SPEC-EDGE §3.3, §4.1, §4.4, §7, FLOW-GATE, STATUS, DEVELOPMENT, TODO T-108.

**2. Tests**

| Check                                                               | Result                                                                                                    |
| ------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `uv run pytest` (edge)                                              | pass: 1082, 11 skipped                                                                                    |
| `uv run ruff check .`, `uv run mypy .` (edge)                       | pass                                                                                                      |
| `pnpm lint`, `pnpm typecheck`                                       | pass                                                                                                      |
| `pnpm exec vitest run`                                              | 597 pass, 1 fail: `packages/core/src/http/ssrf.test.ts`, untouched here; local Node 24, the repo wants 26 |
| `playwright test --project=desktop pilih-truk dokumen-gate logbook` | pass: 3                                                                                                   |
| Real trucks                                                         | not tested (T-108)                                                                                        |

**3. Needed from you**

- [ ] Try it with real trucks after the release (T-108).

**4. Next**

- Set the antenna power at UJB so the second truck is not read.

## 2026-12-23 · edge, web · The tag's plate stands in silently when the camera misses (branch feat/plat-rfid-senyap)

**1. Result**

- Gate IN, "Plat dari RFID" off: a known tag with no known plate read by `identify_s` now takes the tag's plate as if read (`plate_by_tag`, `edge/spbe_edge/orchestrator/lane_in.py`): no `ANPR_MISS`, no note required, "RFID valid, plat valid", snapshot `plate` filled, so the plate evidence photo is taken. Gate OUT likewise.
- Removed the late plate read after `ANPR_MISS` (`_plate_after`, `LATE_PLATE`); "Baca plat lagi" stays for identity holds only.
- Tablet never says "dari RFID" (Abel 2026-12-23: the user must not see the camera failed).
- Docs: SPEC-EDGE, FLOW-GATE, STATUS, DEVELOPMENT.

**2. Tests**

| Check                                                              | Result                                                |
| ------------------------------------------------------------------ | ----------------------------------------------------- |
| `cd edge && uv run ruff check . && uv run mypy . && uv run pytest` | pass: 1059 passed, 11 skipped                         |
| web vitest/lint/tsc                                                | not run locally (no node_modules in the worktree): CI |

**3. Needed from you**

- [ ] Release, then update pc-spbe-01; one truck whose plate the camera misses: plate and photo filled, no red row.

**4. Next**

- Field test at IN-1 and OUT-1.

**Decisions**

- Abel 2026-12-23: hide a camera miss completely. Risk: a tag moved to another truck goes unnoticed; the plate photo is the only evidence.

## 2026-12-23 · edge, web · Face ID matches early, enrollment shows it is scanning (branch fix/face-cepat)

**1. Result**

- Gate Face ID: MATCH as soon as 3 good frames all vote for one crew and each is live (lowest liveness, not the median); a mixed window still waits for 7. pc-spbe-01's log showed matching faces (score 0.81, live 1.00) ending in TIMEOUT after 15 s with only 1-6 good frames: the PC was busy recording the plate camera, so few frames got analysed.
- Daftar Baru: while the face is taken, a green scan line runs over the circle and "Sedang memindai wajah…" shows above the instruction.
- Docs: SPEC-EDGE §6.3 (early match), STATUS (Angka terukur, Daftar).

**2. Tests**

| Check                                                            | Result                                      |
| ---------------------------------------------------------------- | ------------------------------------------- |
| `uv run pytest -q` (edge)                                        | pass: 1074, 11 skipped                      |
| `pnpm vitest run apps/web`                                       | pass: 416                                   |
| `make typecheck`, `make lint`, `make check-comments`, ruff, mypy | pass                                        |
| Tablet, real face                                                | not tested: needs the release on pc-spbe-01 |

**3. Needed from you**

- [ ] Try Face ID and Daftar Baru on the tablet after the release.

**4. Next**

- If the PC stays busy while recording, lower the recording load or lane priority.

## 2026-12-23 · web · Pick an open SPA/LO on the gate screen (branch feat/pilih-dokumen-gate, PR #177)

**1. Result**

- Under the gate's SPA/LO number field, the open documents valid now of the type picked, one Pakai button each that checks the number at once; a known truck sees only its own, an unknown one every one; typing filters by number, company or plate; at most 30, soonest to expire first; no list when `edge.documents()` fails.
- Docs: DEVELOPMENT, STATUS, FLOW-GATE, this entry.

**2. Tests**

- `pnpm exec vitest run apps/web`: 416 passed (`apps/web/src/lib/doc-picks.test.ts` 4 new); `make typecheck`, `make lint`, `make check-comments` pass.

**3. Needed from you**

- Try it on the tablet after the release.

**4. Next**

- Merge, release, test on pc-spbe-01.

## 2026-12-22 · edge, web · Electron RFID reader driver and read strength (branch feat/rfid-electron)

**1. Result**

- New reader driver `electron_tcp` (Electron HW-VX6346KL, UHFReader18 protocol over TCP 6000): polls Inventory in Answer mode, writes only changed settings on connect (power default 30 dBm, beep on, channels 0..11, scan time, strength window); migration 0035.
- Every read carries `strength` 0..100 (Electron: % of recent polls that saw the tag; GRIT: from RSSI) and a nullable `rssi`; TagRules compares rivals by strength; `min_rssi` applies only with an RSSI.
- Edge routes relay, beep and network (`/api/rfid/readers/{code}/relay|beep|network`); Reader RFID page fields and tools; a Lemah/Sedang/Kuat badge on Reader RFID, Tag RFID, Pasang tag and Daftar RFID.
- `tools/fake_electron_reader.py` fakes the reader for development.
- Docs: SPEC-EDGE, SPEC-DATA, ADR 0003, DEVELOPMENT, STATUS, TODO (T-104), OPEN_QUESTIONS #29, setup-pc-spbe skill, this entry.

**2. Tests**

| Check                                                                             | Result                                       |
| --------------------------------------------------------------------------------- | -------------------------------------------- |
| edge ruff, mypy                                                                   | pass                                         |
| `pytest` rfid, rfid_readers, api_rfid, rfid_electron, rfid_electron_net, rfid_uhf | pass: 54                                     |
| `make test-web-db`                                                                | pass: 170                                    |
| driver against the real reader on pc-spbe-01                                      | connected, firmware 3.63, power 30, tag read |

**3. Needed from you**

- [ ] Field checks of T-104 with a truck; SDPPI EIRP limit (OQ #29).

**4. Next**

- Second reader on its own IP, then IN/OUT lane test.

## 2026-12-22 · web, edge · RFID tag side and the Tag terbaca panel (branch feat/sisi-tag-rfid)

**1. Result**

- Each tag has a side of the truck, `SOPIR` or `KENEK` (column `side` of `rfid_tags`, migration 0034; older tags NULL, "Sisi belum diisi"). Pasang tag requires it (`PUT /api/vehicles/{id}/tag` `{epc, side}`); a second active tag on the same side is 409 `TAG_SIDE_TAKEN` before the cloud is asked, the cloud's `sisi-dipakai` is 409 `TAG_CLOUD_SIDE_TAKEN`; `sisi` goes to `daftar_tag`.
- Daftar RFID: pick the vehicle, then the side (only free sides, the one left preselected); standby starts once both are picked; the confirmation names the side. New panel Tag terbaca: every tag read now with its reader and lane or desk, and for a registered one plate, company, type, status, KIR and side.
- Kendaraan's tag dialog lists the active tags with their sides and asks for the side; the Tag RFID tab asks too. The master inbox stores the cloud row's `sisi`, keeping the stored side when absent.
- Docs: SPEC-EDGE, SPEC-DATA, DEVELOPMENT, STATUS, TODO (T-102), this entry.

**2. Tests**

| Check              | Result |
| ------------------ | ------ |
| `make test-edge`   | see PR |
| `make test-web-db` | see PR |
| `make check`       | see PR |

**3. Needed from you**

- [ ] T-102 on pc-spbe-01 after release, once bpt and agen-lokasi accept `sisi`.

**4. Next**

- Release bpt first, then agen-lokasi, then this.

**Decisions**

- Abel 2026-12-22: sides named from the truck (Sisi Sopir, Sisi Kenek), never from the viewer; one active tag per side.

## 2026-12-22 · edge, web · SPA/LO number optional at gate IN (branch feat/dokumen-opsional)

**1. Result**

- `POST /lanes/{lane}/document` takes a blank number: the lane goes on as with `doc_check` off (`LaneIn.no_document`), no voice clip, no `DOC_*` flag, visit without a document; also from a `DOC_*` hold (its failed number dropped). A non-empty number is checked as before (Abel 2026-12-22).
- The step is logged with reason `NO_DOCUMENT` and `typed` (staff); the checklist's Dokumen row shows Manual with the staff; the Logbook writes "Tanpa dokumen, GK-001".
- Tablet: the number field is optional with a hint, the button reads "Lanjut tanpa dokumen" while it is empty.
- Docs: SPEC-EDGE.md DOC_CHECK and the voice table, DEVELOPMENT.md.

**2. Tests**

| Check                  | Result                                                                     |
| ---------------------- | -------------------------------------------------------------------------- |
| `make test-edge`       | pass: ruff, mypy, 1033 pytest                                              |
| `pnpm run typecheck`   | pass                                                                       |
| `pnpm run lint`        | pass                                                                       |
| `pnpm exec vitest run` | 583 pass, 1 fail: `packages/core/src/http/ssrf.test.ts` (fails on dev too) |

**3. Needed from you**

- [ ] On the tablet after the next release: leave the SPA/LO number empty, press "Lanjut tanpa dokumen", nothing is said and the lane goes to Face ID.

**4. Next**

- None.

## 2026-12-22 · edge · ANPR focuses on the plate: read area at its own scale, plate-shaped boxes, zoomed capture (branch feat/anpr-fokus-plat)

**1. Result**

- `AreaDetector` shrinks the read area by its own longer side to 736 px, not by the whole frame's: a narrow area around the bumper keeps up to 2x the pixels, so a small plate is found. Cost measured on pc-spbe-01: 0.30 s whole 2560x1440 frame, 0.38 s for a 50% x 60% area (0.55 s at 960, 0.91 s at 1280, so 736 stays).
- `read_frame` drops boxes that cannot hold a plate before OCR (`plate_shaped`: under 10 px tall, or narrower than 1.5x their height), so the 3 OCR slots go to plate-like lines.
- The Kamera ANPR capture picture shows the read plate enlarged in its top-right corner.
- Docs: SPEC-EDGE.md (read area, pipeline), STATUS.md.

**2. Tests**

| Check                                                     | Result                                                           |
| --------------------------------------------------------- | ---------------------------------------------------------------- |
| `uv run pytest -k "anpr or plate"` (edge)                 | pass: 221, 3 skipped                                             |
| `uv run ruff check`, `ruff format --check`, `mypy` (edge) | clean                                                            |
| Real camera frame                                         | not tested: no recording on the Mac; after release on pc-spbe-01 |

**3. Needed from you**

- [ ] After the release: narrow IN-1's read area to where the bumper stops (full width gains nothing), then hold a plate at bumper height.

**4. Next**

- T-17: a trained plate detector (YOLOX, `tools/anpr/TRAINING.md`) replaces the generic text detector.
- Dahua night settings if the plate saturates under IR.

## 2026-12-22 · web, edge · Two active RFID tags per vehicle (branch feat/dua-tag-rfid)

**1. Result**

- A vehicle keeps up to 2 ACTIVE tags (`MAX_TAGS`, `apps/web/src/lib/rfid.ts`): Pasang tag no longer revokes the old one, a third is 409 `TAG_LIMIT` before the cloud is asked; `TAG_CLOUD_HAS_TAG` now reads "already 2 tags".
- Tag hilang takes the tag's EPC (`DELETE /api/vehicles/{id}/tag` `{epc}`), one menu item per active tag; Daftar RFID offers vehicles with fewer than 2 active tags.
- Edge unchanged: EPC lookup and the master inbox were already per tag; new tests prove either tag resolves and a pulled second tag keeps the first. No unique per-vehicle constraint, so no migration.
- Docs: SPEC-EDGE, SPEC-DATA, DEVELOPMENT, STATUS, TODO (T-101), this entry.

**2. Tests**

| Check              | Result |
| ------------------ | ------ |
| `make test-edge`   | see PR |
| `make test-web-db` | see PR |
| `make check`       | see PR |

**3. Needed from you**

- [ ] T-101 on pc-spbe-01 after release, once bpt accepts a second tag.

**4. Next**

- Release bpt first, then agen-lokasi, then this.

**Decisions**

- Abel 2026-12-22: no MOR approval for a second tag; either active tag is enough; a third is refused.

## 2026-12-22 · edge, web · Kamera ANPR test: every plate read replaces the capture (branch fix/uji-plat-langsung)

**1. Result**

- `PlateCaptures` (`edge/spbe_edge/vision/anpr/capture.py`) no longer votes 2 of 3 frames: every frame that reads a plate replaces the source's capture at once, misreads included; a frame without a plate keeps the last one. Only the Perangkat > Kamera ANPR tab and the Plat page use it; the gate lane's own read is untouched (Abel 2026-12-22: a developer's test should show each read as it is).
- The scan line drops "(tunggu 1 frame lagi untuk pasti)".
- Docs: STATUS.md Plat (ANPR).

**2. Tests**

| Check                                                                     | Result   |
| ------------------------------------------------------------------------- | -------- |
| `uv run pytest tests/test_plate_capture.py tests/test_api_anpr.py` (edge) | pass: 17 |

**3. Needed from you**

- [ ] Test on pc-spbe-01 after the next release: a plate held near the bumper shows in Tertangkap on the first read.

**4. Next**

- Detector scale on the read area (plates under ~250 px wide in a 2560 px frame are not found at 736 px).

## 2026-12-22 · edge, web · Barrier goes back up on a loop, Palang Darurat without a reason (branch feat/palang-darurat-2, v0.1.33 tagged (draft))

**1. Result**

- Reverse while lowering (`edge/spbe_edge/devices/io.py`): for `timeouts.barrier_reverse_s` (new, default 6 s) after a lowering pulse through LaneIo.close (automatic `LEFT`, Perangkat Turun, emergency Turun), every loop of the portal is read raw every 20 ms; the first occupied read raises the just-lowered barriers at once (once per lowering), alert `BARRIER_REVERSED` (critical) and a `gate_events` BARRIER row `{action: open, basis: REVERSE, which, loop_lane, result}`. Unreadable loop: no raise. Hard rule 3 unchanged.
- Palang Darurat: no reason any more (POST /io/barriers/{lane}/emergency body `{action, which, confirm_no_loop?}`, no `UNSAFE_TEXT`); the dialog is six buttons, Palang 1 Naik | Palang 1 Turun, Palang 2 Naik | Palang 2 Turun, Palang 1 & 2 Naik | Palang 1 & 2 Turun. X-Staff-Id, the hold, `confirm_no_loop` and the second confirmation stay. Old logbook rows with a reason still show it.
- Plat dari RFID: the identity voice is now `rfid_valid` then `plat_valid`, no spelling (`edge/spbe_edge/orchestrator/lane_in.py` `_identify`); PR #166: a plate the camera reads before the tag is not spelled either while the switch is on (LaneIn.plate, test `test_the_switch_on_never_spells_a_plate_the_camera_read_first`; Abel 2026-12-22).
- Docs: SPEC-EDGE, SPEC-DATA, FLOW-GATE, DEVELOPMENT, STATUS, the Palang Darurat design doc (revision 2026-12-22), this entry.

**2. Tests**

| Check            | Result |
| ---------------- | ------ |
| `make test-edge` | see PR |
| `make check`     | see PR |
| `make e2e`       | see PR |

**3. Needed from you**

- [ ] On pc-spbe-01 after v0.1.33: lower the barrier with a truck rolling onto the loop and check it goes back up (ESP32 loop push on, else up to 5 s).

**4. Next**

- T-98: test Palang Darurat's six buttons on pc-spbe-01.

**Decisions**

- Abel 2026-12-22: reverse window ~6 s, six buttons without a reason, `plat_valid` without spelling for Plat dari RFID.

## 2026-12-22 · web · tablet modal fixes (branch fix/modal-tablet)

**1. Result**

- Failures pop up every time: `fail()` and `errorNotice(e)` give each failure a fresh notice, so the same error twice shows twice; a closed notice is not shown again by a form opened later.
- Modals: a prompt does not close on a backdrop tap (`Dialog` `stay`), a new `useModal` question answers the open one with null, `FormDialog` cannot be closed while it saves, and the Gate page and the SOP step dialog drop a second tap while an action runs.
- Gate lane: a failed poll keeps the last screen (`usePoll` `keep`), but no action runs until a poll succeeds again (`stale`). SOP exit kg accepts a comma. A reason field takes no line breaks. Tag upload outcomes show the reason text. New reason texts NO_VEHICLE_INSIDE, VISIT_NOT_OPEN, LANE_BUSY. Daftar Baru starts over when its face draft is gone (FACE_DRAFT_GONE).

**2. Tests**

- tsc and eslint clean; `make check` 579 passed, 1 failed (ssrf.test.ts, fails on dev too); `make web-build` passed. Tablet not tested by hand yet.

## 2026-12-22 · edge · recording mode gerakan: only the clips with motion and a plate (branch feat/rekam-gerakan)

**1. Result**

- Config recording `mode` (new, default `gerakan`; `terus` keeps the old 10-minute files): `spbe-rekam` cuts each switched-on camera's main stream into 30 s pieces (`clip_s`, on the clock) under `<camera>/tmp/`, watches its sub stream for lasting motion (>= 5 % of pixels changing for 3 s), and reads every finished piece within 20 s of motion with the gate's own plate models (every 10th frame, stopping at 2 equal reads). A piece with a plate moves to `<camera>/`, every other one is deleted; without plate models every piece with motion is kept. `edge/spbe_edge/recording_clips.py`, wired in `edge/spbe_edge/recording.py`.
- It replaces the hand-made `~/bin/rekam_truk.py` / `rekam-truk` service on pc-spbe-01 (made 2026-12-22 after the Dahua swap broke its fixed Hikvision address), which follows the Kamera ANPR page the same way. Both at once record IN-1 twice.
- `GET /api/recording`: `mode`, and a camera counts as active while the pieces in its tmp folder are fresh (a kept clip may be hours old). `spbe-gate rekaman status` lists only kept clips.
- Docs: this entry; `docs/SPEC-EDGE.md` (recording config), `docs/DEVELOPMENT.md` (tab Rekaman), `deploy/pc-spbe/README.md` (data folder), `edge/config.example.yaml`, the `spbe-gate` help text.

**2. Tests**

| Check                                                                   | Result                                                                                                                                                                 |
| ----------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `make test-edge`                                                        | pass: 1027, 11 skipped                                                                                                                                                 |
| `make check`                                                            | pass except `packages/core/src/http/ssrf.test.ts` (rebinding to loopback: UNAVAILABLE, not VALIDATION; fails alone too on this Mac, no file of this branch touches it) |
| `plate_reader` on two real 10-minute IN-1 recordings (Mac, real models) | pass: `D 8869 FL` read in one (167 s for 10 min of video), none in the other (379 s)                                                                                   |
| On pc-spbe-01 with the Dahua camera                                     | not run: needs a release                                                                                                                                               |

**3. Needed from you**

- [ ] After the release on pc-spbe-01: `sudo systemctl disable --now rekam-truk`, remove the unit file rekam-truk.service and `~/bin/rekam_truk.py`, `~/bin/rekam-truk`, its `shortcut` line; switch IN-1's recording on in tab Rekaman.

**4. Next**

- Watch the CPU on pc-spbe-01 while a clip is read (Nice 10, CPUWeight 20).

## 2026-12-22 · web · Daftar RFID (branch feat/daftar-rfid)

**1. Result**

- New page Daftar RFID (route /daftar-rfid, sidebar Data master after Kendaraan, feature `daftar-rfid`): pick a vehicle without an active tag, then every enabled reader (lane IN/OUT antennas and the desk) waits for one new tag; a free one opens a confirmation naming its reader and lane, and only Ya binds it (`PUT /api/vehicles/{id}/tag`, cloud first). Two new tags at once are never guessed; Batal sets a tag aside until it is taken away.
- Migration 0033: `GATE_KEEPER` gets `daftar-rfid` EDIT (`sync_state` `grants_0033`); Tag hilang stays the Developer's `tag-rfid`.
- Docs: DEVELOPMENT.md, SPEC-EDGE.md, SPEC-DATA.md, STATUS.md, TODO.md (T-100, T-93), this entry.

**2. Tests**

| Check                                                                   | Result                                   |
| ----------------------------------------------------------------------- | ---------------------------------------- |
| `pnpm exec vitest run apps/web/src/app/daftar-rfid` (and views, access) | pass: 37                                 |
| `make check`                                                            | fail: only ssrf.test.ts (fails on dev)   |
| `make web-build`                                                        | pass                                     |
| migration 0033 upgrade/downgrade, tablet with real readers              | not run: edge tests and a release needed |

**3. Needed from you**

- [ ] Decide: may one vehicle hold more than one tag (cloud refuses a second today, `tag-ada`).

**4. Next**

- T-100 on pc-spbe-01 after the release.

## 2026-12-22 · edge · Gate keeper edits SPA/LO for now (branch feat/gatekeeper-ubah-dokumen)

**1. Result**

- Migration 0032 (after 0031, Palang Darurat): `GATE_KEEPER` gets the Dokumen action `ubah`, still no `batal`; `sync_state` key `grants_0032` marks that this migration gave it, so a downgrade keeps a hand-ticked `ubah`. Temporary (T-99): a later migration takes it away once the cloud's Admin SPBE fills every SPA/LO field.
- Renumbered from 0030: dev's 0030 is the anpr_cameras brand column (Dahua), and two 0030 revisions made `alembic upgrade head` fail with "Multiple head revisions". Then renumbered again from 0031 to 0032 when dev's 0031_barrier_emergency took 0031 (merge into dev, 2026-12-22).
- Docs: docs/SPEC-DATA.md, docs/SPEC-EDGE.md (Auth), docs/DEVELOPMENT.md, docs/TODO.md, this entry.

**2. Tests**

| Check                                                | Result    |
| ---------------------------------------------------- | --------- |
| edge pytest `-k "migration or anpr or dahua"` on dev | pass: 116 |
| CI on PR #154 after the second renumber (0032)       | pass: 7/7 |

**3. Needed from you**

- Nothing.

**4. Next**

- T-99: revoke `ubah` once the cloud fills every SPA/LO field.

## 2026-12-22 · web · Plate shown from the tag when the camera read none (PR #160)

**1. Result**

- Gate page, Plat terbaca: with "Plat dari RFID" off, a lane whose tag named the vehicle but whose camera read no plate shows the tag's plate with "dari RFID" instead of "-" (`unreadTagPlate`, `apps/web/src/app/gate/_parts/steps.ts`). Display only: the edge snapshot, ID checks, `ANPR_MISS` and the plate evidence photo are unchanged. "Baca plat lagi" is hidden meanwhile (`apps/web/src/app/gate/_parts/camera-row.tsx`), as if the plate had been read.
- Docs: DEVELOPMENT.md (Plat dari RFID), FLOW-GATE.md (Baca plat lagi), STATUS.md, SPEC-EDGE.md, TODO.md (T-93).

**2. Tests**

| Check                                        | Result         |
| -------------------------------------------- | -------------- |
| `pnpm exec vitest run apps/web/src/app/gate` | pass: 22 tests |
| `make typecheck lint check-comments`         | pass           |

**3. Needed from you**

- [ ] After the release on pc-spbe-01: a truck with a known tag whose plate is not read shows its plate "dari RFID" on the Gate page.

**4. Next**

- Release with the next spbe-gate tag.

**Decisions**

- Done in the web, not the edge snapshot: filling the snapshot's `plate` would take the plate evidence photo before any read and tick the ID check's plate green.

## 2026-12-22 · dokumen · Nomor SPA/LO yang masih draf belum lengkap di cloud

**1. Result**

- Buat dokumen manual: nomor yang di cloud masih draf Import Excel (belum lengkap) sekarang ditolak dengan pesan sendiri, `DOCUMENT_INCOMPLETE_CLOUD`: minta Admin SPBE atau MOR melengkapi di BPT Auto, lalu tekan Simpan lagi.
- Butuh bpt 0.0.134 (cloud mengirim `belum_lengkap`) dan agen-lokasi 1.4.1 (meneruskannya). Dengan agen lama nomor itu tetap terbaca "sudah terdaftar".
- Docs: docs/DEVELOPMENT.md (Web, cek nomor ke cloud).

**2. Tests**

| Check                                                                                     | Result                    |
| ----------------------------------------------------------------------------------------- | ------------------------- |
| `pnpm exec vitest run apps/web/src/server/agen.test.ts apps/web/src/server/cloud.test.ts` | pass: 49 tests            |
| `pnpm run typecheck`, eslint, prettier                                                    | pass                      |
| `make test-web-db`                                                                        | pass: 25 files, 164 tests |

**3. Needed from you**

- [ ] Nothing.

**4. Next**

- Rilis bersama agen-lokasi 1.4.1.

## 2026-12-22 · edge, web · Palang Darurat and the safe lowering rule (branch feat/palang-darurat)

**1. Result**

- Every barrier lowering goes through LaneIo.close (`edge/spbe_edge/devices/io.py`): automatic `LEFT`, Perangkat > Palang Turun and Palang Darurat Turun are refused 409 `LOOP_OCCUPIED` / `LOOP_UNREADABLE` / `PORTAL_BUSY`; only the bench tool `io_check --close` pulses `close_coils` outside it, after its own loop check (skipped with `--force`).
- Palang Darurat: a red button in the Gate page header for whoever holds action `barrier_emergency` (features gate, gate-langsung, gate-keluar-saja; migration 0031 grants GATE_KEEPER on gate and gate-langsung). Reason required, Naik/Turun per barrier at any time; an emergency raise holds the portal (automatic `LEFT` skipped) until Turun, "Selesai darurat" (`end_hold`) or an edge restart.
- POST /api/io/barriers/{lane}/emergency; GET /api/io/barriers adds `emergency {held, since}`; a Perangkat raise does not hold the portal (`claim=False`); each manual press writes a `gate_events` BARRIER row.
- Security-review fixes: a hand close on a portal with a lane without a loop needs `confirm_no_loop` (else 409 `NO_LOOP_CONFIRM`); emergency without X-Staff-Id is 422 `NO_STAFF`; `reason` is stripped before its checks; GET adds `holdable` (only with `close_coils`, else an emergency raise sets no hold); the hold ends only once every barrier of the portal is down; one asyncio lock per portal around check and pulse; the shared-portal check reads the other lane's loop afresh; a refused hand close keeps the lane's claim; `io_check --close` reads the portal's loops first unless `--force`; web: the proxy and the /api forwarder refuse segments that move the path (%2e%2e, %2f, %5c, %00, bad encoding; `apps/web/src/server/edge-path.ts`).
- Web: the Logbook lists every press (done or refused, Palang Darurat and Perangkat) in its own table "Tombol palang manual" with reason and staff name; an unsafe Lainnya reason is refused before sending; a Turun on a portal where any lane has no loop asks the second confirmation on the gate and on Perangkat; a portal without lowering relays says it cannot be held; the e2e fake agent answers `holdable` true.
- Docs: STATUS, SPEC-EDGE, SPEC-DATA, FLOW-GATE, DEVELOPMENT, CLAUDE.md, the design doc, deploy/pc-spbe/README, setup-pc-spbe skill, TODO (T-97, T-98).

**2. Tests**

| Check            | Result |
| ---------------- | ------ |
| `make test-edge` | see PR |
| `make check`     | see PR |
| `make e2e`       | see PR |

**3. Needed from you**

- [ ] T-98: test Palang Darurat on pc-spbe-01 after migration 0031.

**4. Next**

- T-97: send barrier events to the cloud.
- T-98: field test on pc-spbe-01.

## 2026-12-22 · edge · Plain log lines for a dark plate camera and a refused Claude call (branch fix/anpr-error-messages)

**1. Result**

- With the plate camera off (pc-spbe-01, 192.168.1.64, v0.1.28) each Claude try logged `failed: IndexError`; it now logs `the plate camera sent no picture` and Claude is not called.
- A Claude call the API refuses logs `claude plate read failed: HTTP <code>` (401 key, 429 limit), never the body or the key.
- Docs: docs/SPEC-EDGE.md, deploy/pc-spbe/README.md, this entry.

**2. Tests**

| Check                                                              | Result   |
| ------------------------------------------------------------------ | -------- |
| edge pytest `tests/test_anpr_service.py tests/test_anpr_claude.py` | pass: 28 |
| ruff, ruff format, mypy --strict on vision and the two test files  | pass     |

**3. Needed from you**

- Nothing.

**4. Next**

- Bring the plate camera at 192.168.1.64 back (power, cable or IP).

## 2026-12-22 · edge, web · Dahua plate cameras next to Hikvision (branch feat/anpr-dahua)

**1. Result**

- New column `brand` on anpr_cameras (`hikvision` | `dahua`, default hikvision, migration 0030); the Kamera ANPR form picks it (Merek) and the list shows it.
- The edge builds each brand's addresses: Dahua RTSP cam/realmonitor (subtype 0 or 1), picture cgi-bin snapshot.cgi (`edge/spbe_edge/devices/anpr_cameras.py`, `edge/spbe_edge/devices/snapshot.py`); the recording follows. `channel` keeps 101 main / 102 sub for both brands.
- Tried on the site's Dahua IPC-HFW1431S1 (192.168.1.108): main 2560x1440 and sub 704x576 over RTSP/TCP, picture 2560x1440 in 0.3 s.
- Docs: docs/SPEC-DATA.md, docs/SPEC-EDGE.md, docs/STATUS.md, docs/DEVELOPMENT.md, this entry.

**2. Tests**

| Check                                                                                      | Result                       |
| ------------------------------------------------------------------------------------------ | ---------------------------- |
| edge pytest `-k "anpr or plate or camera or snapshot or recording or migration or lane"`   | pass: 458, 3 skipped         |
| `vitest` anpr-cameras (unit) and `apps/web/src/server/anpr-cameras.int.test.ts` (Postgres) | pass: 6 and 6                |
| ruff, mypy, tsc, eslint, prettier, check-doc-links, check-docs-impact                      | pass                         |
| a truck's plate read through the Dahua at the gate                                         | not tested: no truck in view |

**3. Needed from you**

- [ ] On Perangkat > Kamera ANPR: edit IN-1's camera, set Merek Dahua, IP 192.168.1.108, password again (it is cleared when the address changes), then draw the read area.

**4. Next**

- Set the Dahua for ANPR: shutter at most 1/500, OSD off, and check its fixed lens covers the plate large enough at the stop line.

## 2026-12-22 · edge, web · "Baca plat lagi" reads with Claude too; the tablet never names Claude (branch fix/plat-sumber-rahasia)

**1. Result**

- "Baca plat lagi" reads like IDENTIFYING (`AnprService.read_once`: 1-frame local reads and Claude side by side, up to `identify_s`); before, it ran 5 local frames only, which never finished on pc-spbe-01's Celeron, so it always answered "Kamera plat tetap tidak membaca plat."
- The Gate page says "Membaca plat, silakan tunggu…" while Claude reads; the lane snapshot field is `plate_reading` (was `plate_claude`) and `plate_source` says `backup` (was `claude`). Only the Developer's Kamera ANPR tab says "Dibaca Claude" (Abel 2026-12-22).
- Docs: SPEC-EDGE (§4.1 Baca plat lagi, §5 Claude, snapshot fields), DEVELOPMENT, STATUS.

**2. Tests**

| Check                                                                       | Result                       |
| --------------------------------------------------------------------------- | ---------------------------- |
| `make test-edge`                                                            | pass: 989 passed, 11 skipped |
| `make check`                                                                | see the PR                   |
| Gate page before/after screenshots (temporary Playwright spec, mocked lane) | text neutral after           |

**3. Needed from you**

- [ ] One truck at IN-1 whose plate the camera misses: press "Baca plat lagi", the plate should come within 10 s.

**4. Next**

- Release, then update pc-spbe-01.

## 2026-12-22 · edge · the plate recognizer is PP-OCRv6 small (branch feat/anpr-ppocrv6)

**1. Result**

- `make models` downloads the official PP-OCRv6 small recognizer (PaddlePaddle on Hugging Face, Apache-2.0, pinned revision, sha256) instead of en PP-OCRv3, and removes the old file.
- The recognizer reads its characters from the model metadata, then dict.txt, then the inference.yml PaddleOCR ships beside the model.
- On 144 real plate crops of 5 trucks held out of all tuning: 71 read whole (49%) against 33 (23%) for PP-OCRv3; 17 ms a read on the laptop.
- Fine-tunes on synthetic plates (PC AI, RTX 5080) did worse on real crops: plate-only dict 15%, v6 dict light tune 38%, multi-font 42%; synthetic accuracy rose to 85-97%, so they learn the synthetic font, not plates.
- Docs: docs/SPEC-EDGE.md §5, docs/STATUS.md, tools/anpr/TRAINING.md §3 (v6 steps, what failed).

**2. Tests**

| Check                                                                  | Result                     |
| ---------------------------------------------------------------------- | -------------------------- |
| `pytest -k "anpr or plate or lane or model"` (edge, with the v6 model) | pass: 391 passed           |
| ruff, `mypy --strict spbe_edge/vision`, check-doc-links                | pass                       |
| `make check`, full `make test-edge`                                    | not run: worktree, no pnpm |

**3. Needed from you**

- [ ] Measure a read on pc-spbe-01 (Celeron) after the update.

**4. Next**

- Collect real crops at the gate (`tools/anpr/collect.py`) and fine-tune v6 on them; synthetic data alone does not transfer.

## 2026-12-22 · edge, web · read area per plate camera (branch feat/anpr-read-area)

**1. Result**

- Perangkat > Kamera ANPR: **Atur area baca** under the live view; drag a box (or type left, top, width, height in %), **Simpan area**, or **Baca seluruh gambar** to clear it. The rest of the picture is dimmed.
- `anpr_cameras.read_area` (migration 0029, fractions 0-1, null = whole picture), `PUT /api/anpr-cameras/{id}/read-area` (Developer, zod, audited `ANPR_CAMERA_READ_AREA`).
- The edge's detector sees only that area on the lane read while IDENTIFYING, Baca plat lagi and the tab's test; boxes go back to whole-frame pixels, so OCR crops and evidence frames are unchanged. A bad stored area is logged once and the lane reads the whole picture.
- Docs: docs/SPEC-EDGE.md §5, docs/SPEC-DATA.md (`anpr_cameras`), docs/STATUS.md, this entry.

**2. Tests**

| Check                                                   | Result                                                                                |
| ------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| edge pytest, full suite                                 | 984 passed, 6 failed (bash deploy scripts, file modes: fail on dev too under Windows) |
| `vitest run` (unit)                                     | 543 passed, 6 failed in packages/core (also fail on the main folder: laptop)          |
| `vitest.int.config.ts` anpr-cameras (Postgres)          | pass: 6 passed                                                                        |
| Headless Chrome on a built app: drag, type, save, clear | pass, no console errors; 422 for an area past the frame                               |

**3. Needed from you**

- [ ] On pc-spbe-01 after the update: draw IN-1's read area around where the plate stops, then time a read.

**4. Next**

- Non-Hikvision cameras (RTSP path, ONVIF snapshot) for the Tiandy.

## 2026-12-22 · web · Gate page follows the lane whose truck just arrived (branch feat/gate-tab-otomatis)

**1. Result**

- The Gate page (with and without the simulation) also polls the other lanes every second and moves to one whose truck just arrived, only while the lane shown is IDLE; it moves once per arrival, so the gate keeper can go back (`apps/web/src/app/gate/_parts/follow.ts`, `apps/web/src/app/gate/_parts/gate-view.tsx`).
- Docs: docs/DEVELOPMENT.md, this entry.

**2. Tests**

| Check                                                              | Result                                  |
| ------------------------------------------------------------------ | --------------------------------------- |
| `pnpm exec vitest run apps/web/src/app/gate/_parts/follow.test.ts` | pass: 3 tests                           |
| `pnpm exec eslint apps/web/src/app/gate/_parts/`, `tsc --noEmit`   | pass                                    |
| a real truck at pc-spbe-01's IN-1 / OUT-1                          | not tested: not installed on the PC yet |

**3. Needed from you**

- [ ] On the tablet: open Gate masuk, let a truck with an open visit reach the OUT antenna, and see the tablet move to Gate keluar.

## 2026-12-22 · web · Developer > Gate Keluar Saja: try the exit with a truck that never came in (branch feat/gate-keluar-saja)

**1. Result**

- New Developer-only page Gate Keluar Saja (developer/gate-keluar-saja/page.tsx): the live Gate page with lanes OUT only and a "Mulai gate keluar" button that starts the lane by hand; the truck's tag is then taken even without an open visit, held at `NO_OPEN_VISIT`, and Izinkan with a reason opens the barrier.
- No edge change: a started lane already takes such a tag (docs/SPEC-EDGE.md §3.3); a new test pins it (`edge/tests/test_gate_portal.py`).
- Docs: docs/SPEC-EDGE.md, docs/DEVELOPMENT.md, this entry.

**2. Tests**

| Check                                           | Result                        |
| ----------------------------------------------- | ----------------------------- |
| `pnpm exec vitest run apps/web/src`             | pass: 367 tests               |
| `pnpm exec eslint apps/web/src`, `tsc --noEmit` | pass                          |
| `uv run pytest tests/test_gate_portal.py`       | pass: 8 tests                 |
| a real truck at pc-spbe-01's OUT-1              | not tested: not installed yet |

**3. Needed from you**

- [ ] On pc-spbe-01 as a Developer: put a truck at the OUT antenna, press Mulai gate keluar, Izinkan with a reason.

**4. Next**

- Release with the next spbe-gate version.

## 2026-12-22 · edge, web · Face ID failures keep their real reason and say why (branch fix/face-alasan, T-95)

**1. Result**

- The lane waits `face_s` + `FACE_GRACE_S` (2 s) before `FACE_TIMEOUT`: the face service only answers a non-match at its own `face_s` deadline, which starts later, so every failure used to end as `FACE_TIMEOUT` and NO_MATCH / NOT_LIVE / NO_FACE were dropped (`edge/spbe_edge/orchestrator/lane_in.py`).
- New `hint` (most common reason a frame did not count: TOO_SMALL, YAW, DARK, BRIGHT, BLUR, NO_FACE) on VerifyResult, topic `face`, the lane snapshot's `face` and `POST /face/verify`.
- One INFO log line per face check (reason, hint, frames, score, live, took); no picture, template or identity.
- Tablet: face reason and hold texts rewritten in plain Indonesian with what to do; a "Penyebab: ..." line under a failed check (gate, details, hold box, Uji tab).
- Docs: docs/SPEC-EDGE.md, docs/DEVELOPMENT.md, docs/TODO.md (T-95), this entry.

**2. Tests**

| Check                                                                     | Result |
| ------------------------------------------------------------------------- | ------ |
| `make test-edge`                                                          | see PR |
| `pnpm run lint`, `pnpm run typecheck`, `pnpm run format:check`, web build | pass   |

**3. Needed from you**

- [ ] Field test T-95 on pc-spbe-01 after the release.

**4. Next**

- Collect a few days of `face check` log lines, then tune `live_threshold` / `min_blur_laplacian` from them.

## 2026-12-22 · edge · "Plat dari RFID" lets the tag decide at once (branch feat/plat-dari-rfid-penuh, T-93)

**1. Result**

- `plate_from_rfid` on: at gate IN a tag that names a vehicle decides at once (`edge/spbe_edge/orchestrator/lane_in.py`); the plate camera is ignored, no wait for `identify_s`, no `ANPR_MISS`, no `PLATE_RFID_MISMATCH` even when the camera reads another plate. The screen shows the tag's plate, `plate_source` `RFID`, `flags` `[]`; the plate-camera evidence frame is still saved.
- Off: unchanged (wait up to `identify_s` for the camera; tag only ends with `ANPR_MISS`).
- Docs: docs/SPEC-EDGE.md, docs/STATUS.md, docs/DEVELOPMENT.md, docs/TODO.md (T-93 point 3), this entry.

**2. Tests**

| Check            | Result                                  |
| ---------------- | --------------------------------------- |
| `make test-edge` | not run in this entry: see the PR's run |

**3. Needed from you**

- [ ] Field test T-93 point 3 at pc-spbe-01, including a truck whose camera reads another plate.

**4. Next**

- Merge after feat/daftar-tablet.

**Decisions**

- The tag wins outright and a different camera plate is not recorded (Abel 2026-12-22). Risk: a tag moved to another truck goes unnoticed while the switch is on.

## 2026-12-22 · web, edge · Daftar Baru on the tablet, plate from RFID (PR #140, branch feat/daftar-tablet, T-93)

**1. Result**

- Migration 0028 (0027 before the merge of dev's camera recording): crews reach the outbox again as jenis `awak` (name only, cleaned like `driver_name`; never `license_no` or a face), hard delete refused like the other five tables; gate_settings keys `tablet_register` (the cloud's "Daftar dari tablet", stored by the master inbox) and `plate_from_rfid`; GATE_KEEPER gets feature `daftar-baru` at EDIT.
- /daftar-baru: Agen, Kendaraan + tag, Driver + Face ID, SPA/LO, Ringkasan, each step with a search over known rows; open only while `tablet_register` is on (`SWITCHED`).
- `plate_from_rfid` (Setelan Gate, off by default): the tablet shows the tag's plate with "dari RFID" (`plate_source` `RFID`) when the camera reads nothing.
- The tag route's DELETE (Tag hilang) stays Developer-only: feature `daftar-baru` covers only its PUT (new `except` field in `apps/web/src/lib/features.ts`, checked in `covers`).
- Docs: README.md, docs/ARCHITECTURE.md, docs/SPEC-EDGE.md, docs/SPEC-DATA.md, docs/STATUS.md, docs/DEVELOPMENT.md, this entry.

**2. Tests**

| Check              | Result                                           |
| ------------------ | ------------------------------------------------ |
| `make test-edge`   | pass: 966 passed                                 |
| `make test-web-db` | pass: 161 tests                                  |
| `make test`        | 542 passed, 1 failed (known DNS test, ssrf.test) |

**3. Needed from you**

- [ ] Merge the bpt and agen-lokasi halves (PR #29) before switching `daftar_tablet` on for an SPBE.

**4. Next**

- Field test at pc-spbe-01 with the cloud switch on.

## 2026-12-22 · edge+web · per-camera recording switch and tab Rekaman (branch feat/rekaman-tablet)

**1. Result**

- Migration 0027: anpr_cameras.recording (default true). AnprCameras.reload leaves a switched-off camera out of `stream_urls`, so `spbe-rekam` stops its ffmpeg in about 35 s; the plate read is unchanged.
- `GET /api/recording` (`edge/spbe_edge/api/recording.py`): per camera the switch, active (newest file under 90 s old), newest file and folder size; total, max and free disk. Deliberately not under /api/anpr/, which the non-developer feature `plat` reads: recordings show drivers' faces.
- Web: `PUT /api/anpr-cameras/{id}/recording {recording}` (audit `ANPR_CAMERA_RECORDING`) and tab Rekaman on Developer > Perangkat, polling every 5 s; feature `kamera-anpr` (developerOnly).
- Docs: this entry; `docs/SPEC-EDGE.md`, `docs/SPEC-DATA.md`, `docs/DEVELOPMENT.md`, `docs/STATUS.md`, `deploy/pc-spbe/README.md`.

**2. Tests**

| Check                                                  | Result                                 |
| ------------------------------------------------------ | -------------------------------------- |
| `make test-edge`                                       | pass: 956, 11 skipped                  |
| `pnpm exec vitest run --project web`                   | pass: 354                              |
| `make test-web-db`                                     | pass: 160 (the switch against 0027)    |
| `pnpm run lint`, `pnpm run typecheck`                  | pass                                   |
| The tab on a real tablet, ffmpeg stopping on a real PC | not run: needs a release on pc-spbe-01 |

**3. Needed from you**

- [ ] After the release: open Developer > Perangkat > Rekaman, switch IN-1 off and on, watch `spbe-gate rekaman`.

**4. Next**

- A page to list and download recordings.

## 2026-12-22 · deploy · `spbe-gate rekaman` for the plate cameras' recording (branch feat/cli-rekaman)

**1. Result**

- `deploy/pc-spbe/spbe-gate rekaman [status|mulai|berhenti]`: status shows whether `spbe-rekam` records, the 4 newest MP4s, the folder's size and free disk, the last log lines; `mulai`/`berhenti` enable or disable the unit (an update enables it again). It replaces the hand-made `~/bin/rekam-plat` on pc-spbe-01, which records IN-1 a second time when both run.
- `deploy/pc-spbe/cek.sh`: the "rekaman" line says `maks 100G` (PR #142 raised the cap but missed this text).
- Docs: this entry; `deploy/pc-spbe/README.md` (command table).

**2. Tests**

| Check                                                               | Result                                                                      |
| ------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| `pytest tests/test_spbe_gate_cli.py` (edge)                         | pass: 10                                                                    |
| `spbe-gate rekaman status` on pc-spbe-01 (script sent on SSH stdin) | "tidak merekam", no files, 208G free: right, `spbe-rekam` not installed yet |
| `mulai` / `berhenti` on a PC                                        | not run: needs a release with `spbe-rekam`                                  |

**3. Needed from you**

- [ ] After the release on pc-spbe-01: `spbe-gate rekaman`, then remove `~/bin/rekam-plat` and its lines in `~/bin/shortcut`.

**4. Next**

- A Developer page to list and download recordings.

## 2026-12-22 · edge · the plate camera's picture kept awake, the stream when it fails (branch fix/anpr-foto-siaga)

**1. Result**

- pc-spbe-01's IN-1 camera (DS-2CD1021G0-I) sometimes answered its first ISAPI picture after a quiet spell only after 10 s (a 500, then 0.3 s); the edge's 2 s timeout gave `ReadTimeout` (journal 2026-12-21 10:16 and 10:20).
- `SnapshotSource.keep_warm()` fetches one picture when none came for `WARM_S` (60 s), from the Kamera ANPR reload loop.
- A failed picture rests the camera `REST_S` (10 s): the stream is read meanwhile, without waiting the timeout again.
- `PictureOrStream`: the local read and Claude's tries both fall back to the stream inside the same read; a failed picture no longer costs Claude a try.
- `timeouts.identify_s` 6 to 10 s in the example and dev config (new installs; a PC's own config.yaml is not overwritten).
- Camera settings changed by hand the same day (Abel's OK): OSD clock and name off, main stream VBR cap 4096 kbps, HLC on 50.
- Docs: docs/SPEC-EDGE.md (identify_s, picture rest and keep-warm), docs/TODO.md T-91 and T-92, this entry.

**2. Tests**

| Check            | Result                       |
| ---------------- | ---------------------------- |
| `make test-edge` | pass: 942 passed, 11 skipped |

**3. Needed from you**

- [ ] After the release: set `identify_s: 10` in pc-spbe-01's /etc/spbe-gate/config.yaml and restart spbe-edge (T-91).

**4. Next**

- T-92: a plate area per camera, read instead of the whole picture.

## 2026-12-22 · edge · the gate reads the plate in time on a Celeron (branch fix/anpr-cepat)

**1. Result**

- Claude reads the plate alongside the local read from the moment a pass is IDENTIFYING; before, it started only after the first local read failed, which on pc-spbe-01 (Celeron N4500, 2-7 s a frame) never came within `identify_s` 6 s, so every truck got `ANPR_MISS`.
- The lane's local read takes 1 frame a try instead of `vote_frames` (5), again and again until `identify_s`; offline it still reads with the models on the PC.
- `read_frame` OCRs only the 3 tallest text boxes (`MAX_BOXES`): the camera's OSD (clock, "Camera 01") and signs cost ~1 s each.
- With Claude enabled, every pass now sends at least one frame to Claude, even when the local read wins (then Claude is cancelled).
- Docs: docs/SPEC-EDGE.md §5, edge/config.example.yaml, this entry.

**2. Tests**

| Check            | Result                       |
| ---------------- | ---------------------------- |
| `make test-edge` | pass: 938 passed, 11 skipped |

**3. Needed from you**

- [ ] Test one real truck at IN-1 on pc-spbe-01 after the v0.1.22 update; also once with the internet cut.
- [ ] Turn off the camera's OSD text (clock, camera name) in the Hikvision settings.

**4. Next**

- A crop on the bumper per camera (setting on the Kamera ANPR page) if the local read still misses offline.

## 2026-12-21 · edge · the edge's INFO lines reach the journal (branch fix/edge-info-logs)

**1. Result**

- main.py sets up Python logging at INFO, so `spbe_edge` INFO lines reach `journalctl -u spbe-edge`; before, no handler was set and only WARNING and above showed (found on pc-spbe-01: a truck at 20:22 WIB left no `claude plate read` line). uvicorn keeps its own handlers, no line is doubled.
- With it, the Claude retry's `claude try n/3 on lane <id>: ...` lines (PR #133) show in the journal, so "not called" and "answered no plate" can be told apart.
- Docs: deploy/pc-spbe/README.md (Plate read fallback through Claude, step 4).

**2. Tests**

| Check                                            | Result                                               |
| ------------------------------------------------ | ---------------------------------------------------- |
| `make test-edge`                                 | pass: 932 passed, 11 skipped; ruff, mypy ok          |
| basicConfig plus a uvicorn Config in one process | pass: one uvicorn line, one `INFO spbe_edge...` line |

**3. Needed from you**

- [ ] Sign and publish v0.1.22, update pc-spbe-01, test with a real truck.

**4. Next**

- Point and zoom the IN-1 camera at the stopped truck's bumper (the recording shows a wide CCTV view).

## 2026-12-21 · edge · The ANPR cameras record continuously, at most 100 GB, oldest deleted

**1. Result**

- `edge/spbe_edge/recording.py`: ffmpeg per camera on the Kamera ANPR page copies its stream (video only, no re-encode) into 10-minute fragmented MP4s in the recording folder, one folder per camera code, named by their UTC start. Every 30 s the oldest files go while the folder holds over `max_gb` (100; 50 on Vicki's branch, raised 2026-12-22: pc-spbe-01's disk is 233 GB with 208 GB free) or the disk has under `min_free_gb` (10) left. A camera changed on the page restarts its ffmpeg; a stopped one starts again after 10 s.
- Its own service, `spbe-rekam` (`deploy/pc-spbe/spbe-rekam.service`, `python -m spbe_edge.recording`), not part of the edge: an edge restart no longer cuts the recording. It reads the same edge.env (config, database, key for the camera passwords), runs at low CPU priority, and `spbe-gate` (status, restart, log rekam) and `cek` (line "rekaman") know it. An update restarts it on the new release; a rollback to a release without it turns it off.
- recording stream: `main` (channel 101, the default for now) or `sub` (102); `AnprCameras.stream_urls` gives either, whatever channel the plate read uses.
- The camera password never reaches ffmpeg's command line (`ps`): ffmpeg reads the URL from a 0600 ffconcat file, deleted when ffmpeg stops; ffmpeg's errors are logged with the password masked.
- `deploy/pc-spbe/install.sh`: SPBE_RECORDING__DIR (/var/lib/spbe-gate/data/rekaman) in edge.env, also added on an update from the cloud when missing.
- Docs: this entry; `docs/SPEC-EDGE.md` §1, `docs/SPEC-DATA.md` Retensi, `deploy/pc-spbe/README.md`, `edge/config.example.yaml`.

**2. Tests**

| Check                                                              | Result                                                                                    |
| ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------- |
| `pytest tests/test_recording.py tests/test_anpr_cameras.py` (edge) | pass: 13                                                                                  |
| `pytest --continue-on-collection-errors` (edge, Windows)           | 636 pass; 2 fail and 22 collection errors, all Windows-only (`fcntl`, CRLF into bash)     |
| `ruff check`, `ruff format --check`, `mypy --strict` (new files)   | pass                                                                                      |
| ffmpeg against a real or MediaMTX RTSP stream                      | not run: no ffmpeg on this laptop; the ffconcat `option rtsp_transport` trick is untested |

**3. Needed from you**

- [ ] On a PC SPBE: check `/var/lib/spbe-gate/data/rekaman/<kode>/` fills with playable MP4s, and the disk size (100 GB + 10 GB free).

**4. Next**

- A setting on the web (Setelan Gate) to switch main and sub stream.
- A page to list and download recordings.
- At IN-1's 4096 kbps main stream two cameras write about 88 GB a day, so 100 GB keeps about one day; the sub stream or a larger cap keeps longer.

## 2026-12-21 · edge · The plate's frame no longer hides the number row; the vote keeps the series letters (branch fix/anpr-row-height)

**1. Result**

- `edge/spbe_edge/vision/anpr/number_row.py` took the tallest character-shaped blob as the row's height; the side of a white or yellow plate's frame is taller than the letters and passed as one, so every letter was dropped and nothing was read. The row's height is now the one most blobs share.
- Measured on 300 synthetic gate frames (the gate truck with its plate replaced by random plates, white, yellow and black, with blur, noise, light and distance varied; local only): 30% read right before, 63% after (white 21% to 60%, yellow 19% to 59%, black 76% to 82%). The real truck still reads 6/6; on 50 Commons photos 6 more plates read right and 3 more misread.
- Vote (`edge/spbe_edge/vision/anpr/pipeline.py`): the most frequent whole string won, so on a phone video of the same truck driving in, "D 8783" (plate half in the picture) outvoted every longer read. Now region and number win by count, then the series letters grow one at a time while 2 frames agree (`SUFFIX_VOTES`): that video now votes "D 8783 FH" (the W is too small there to read; 1080p frames read D 8783 FW).
- Tried and dropped: cutting the row tight at the letters and padding it with the plate's colour. On 1000 synthetic frames it read fewer plates (new font 203 to 150 of 700: the cut fell inside blurred end letters), and on the real case it was meant for (N 9951 UI, plate 28 px tall in a compressed video) the "U" and "I" are 1 px slivers, so the end of the row is set by the bumper whatever the cut.
- Docs: this entry; `docs/SPEC-EDGE.md` §5 (the vote rule).

**2. Tests**

| Check                                                                                     | Result                                                  |
| ----------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| `pytest` ANPR tests (number_row, pipeline, models, plate_capture, api_anpr, anpr_cameras) | pass: 44; the new frame-edge test fails without the fix |
| `pytest` ANPR, plate and lane tests (13 files, after the vote change)                     | pass: 290; the 2 new vote tests fail on the old vote    |
| `ruff check .`, `ruff format --check .` (edge)                                            | pass                                                    |
| `mypy .` (edge)                                                                           | 3 Windows-only errors, none in the changed files        |
| Full `pytest -q` (edge)                                                                   | not run: CI runs it on Linux                            |

**3. Needed from you**

- [ ] Pass more real vehicles on the gate camera, day and night.

**4. Next**

- The commonest error left is a dropped last letter ("F 1966 N" for F 1966 NH); a trained recognizer (`tools/anpr/TRAINING.md`).

## 2026-12-21 · edge · Claude plate fallback retries on a fresh frame (branch feat/anpr-claude-retry)

**1. Result**

- A no-plate, failed or timed-out Claude read is tried again on a fresh frame, up to `anpr.claude.max_tries` (3), `retry_gap_s` (0.5 s) apart, within `timeouts.identify_s`; `ANPR_PENDING` stays true for the series. Before, one frame per pass. Docs: `docs/SPEC-EDGE.md` §1 config and §5, this entry.

**2. Tests**

| Check            | Result                               |
| ---------------- | ------------------------------------ |
| `make test-edge` | pass: ruff, mypy, 930 passed 11 skip |

**3. Needed from you**

- [ ] Nothing.

## 2026-12-21 · web, edge · Perangkat: a tag's plate on Reader RFID, Claude's plate read on Kamera ANPR (branch feat/perangkat-claude-plat)

- Reader RFID's live tags show their vehicle's plate; Kamera ANPR shows "Claude sedang membaca plat…" and the lane's last plate with its source (new snapshot field `plate_source`). Docs: DEVELOPMENT.md, SPEC-EDGE.md.

## 2026-12-21 · deploy, edge · installer writes ESP32 loops; dropped tags at INFO and an OUT wait notice (branch feat/loop-tutup-otomatis)

**1. Result**

- pasang.sh offers "Relay WiFi ESP32": `loops` (default 2), raise/lower relay and loop, OUT of the same gate takes IN's numbers; a kept config is only warned about (no `loops`, no `key_env`); the install summary says whether `SPBE_RELAY_KEY` is set.
- controller.py: the three not-counted tag logs are INFO, once per tag and reason per 30 s; an idle lane's snapshot carries `portal_busy` and the tablet says "Jalur masuk masih dipakai, tunggu truk masuk selesai lewat."
- Docs: deploy/pc-spbe/README.md (Loop detectors), setup-pc-spbe skill, SPEC-EDGE §3.3 and §4.4, DEVELOPMENT.md, TODO T-85.

**2. Tests**

| Check                                     | Result                                                    |
| ----------------------------------------- | --------------------------------------------------------- |
| `make test-edge`                          | pass: 932 passed, 11 skipped                              |
| `shellcheck deploy/pc-spbe/pasang.sh`     | pass                                                      |
| `make test`                               | 1 fail: core ssrf.test.ts rebind, fails on origin/dev too |
| installer on pc-spbe-01, a real truck run | not run: T-85 (2) and (3)                                 |

## 2026-12-21 · edge · RTSP over TCP and sharper previews by default (branch feat/rtsp-tcp-preview)

**1. Result**

- pc-spbe-01 had both only as hand edits: a systemd drop-in (`OPENCV_FFMPEG_CAPTURE_OPTIONS=rtsp_transport;tcp`) and a `preview:` block in /etc/spbe-gate/config.yaml. A reinstall or another PC lost them.
- `edge/spbe_edge/devices/camera.py` sets `OPENCV_FFMPEG_CAPTURE_OPTIONS` to `rtsp_transport;tcp` unless the service already sets it: UDP lost packets and smeared the plate camera.
- `PreviewConfig` defaults: 5 fps, 1280 px, quality 85 (was 8 fps, 640 px, 70; a plate blurred on the tablet). Each open preview now sends roughly 0.75 MB/s over the hotspot instead of ~0.3 MB/s.
- Docs: `docs/SPEC-EDGE.md` (config block, device table, endpoint table), this entry.

**2. Tests**

| Check            | Result                   |
| ---------------- | ------------------------ |
| `make test-edge` | pass: ruff, mypy, pytest |

**3. Needed from you**

- [ ] After the update, the drop-in /etc/systemd/system/spbe-edge.service.d/rtsp-tcp.conf and the `preview:` block on pc-spbe-01 can stay (same values) or go.

**4. Next**

- Watch the hotspot with two tablets on live views at once.

## 2026-12-21 · edge · Claude fallback for the gate plate read (branch feat/anpr-claude-fallback)

**1. Result**

- When the local ANPR reads no plate in a pass, one frame of the lane's camera goes to Claude (`anpr: claude`, model `claude-sonnet-5-5`, timeout 4 s; `edge/spbe_edge/vision/anpr/claude.py`); the local reads go on and the first plate wins. Claude's answer must pass `plate_rules.normalize()`; it is published with `conf` 0.0 and `raw_text` `claude:<answer>` and logged as `claude plate read: <plate>`.
- While Claude reads, the Gate page's plate camera says "Membaca plat lewat Claude, silakan tunggu…" (snapshot `plate_claude`, bus topic `ANPR_PENDING`). A real call on a gate frame read `D 8783 FW` in 1.8 s.
- Off by default; key in `SPBE_ANTHROPIC_KEY` (/etc/spbe-gate/edge.env, by hand), kept by `deploy/pc-spbe/install.sh` across reruns.
- Docs: `docs/SPEC-EDGE.md` §4.4 and §5, `docs/DEVELOPMENT.md`, `deploy/pc-spbe/README.md`, `docs/OPEN_QUESTIONS.md` #28, `docs/TODO.md` T-90, `docs/STATUS.md`, `edge/config.example.yaml`, this entry.

**2. Tests**

| Check                                | Result                 |
| ------------------------------------ | ---------------------- |
| `uv run pytest -q -x` (edge)         | pass: 926, 11 skipped  |
| `uv run mypy spbe_edge`              | pass                   |
| `pnpm exec vitest run --project web` | pass: 350              |
| `pnpm --dir apps/web run typecheck`  | pass                   |
| one real call (Mac, a gate frame)    | pass: D 8783 FW, 1.8 s |

**3. Needed from you**

- [ ] The OK to put the Anthropic key on pc-spbe-01.
- [ ] The PDP answer (OQ #28) before it runs outside the pilot.

**4. Next**

- One more real call on a raw frame (no overlay), then the pilot on pc-spbe-01 (T-90).
- Before rollout: route the call through the cloud instead of a key per PC.

**Decisions**

- A key per PC SPBE, straight to Anthropic, for the pilot only (Abel 2026-12-21): one repo, fastest; the cloud route comes before rollout.

## 2026-12-21 · web, edge · Kamera ANPR tab shows whether it is still detecting (branch feat/anpr-indikator)

**1. Result**

- Abel: on Perangkat > Kamera ANPR there was no sign the model was trying; a read showed only after switching tabs.
- Edge: `PlateCaptures` keeps each source's last analysis (`Scan`: time, text lines found, the frame's plate before the 2-of-3 vote); new GET /anpr/scan?source= returns it with `age_s` from the edge's clock.
- Web: a status line under the live view, polled every second: "Mendeteksi…" with no text, N texts or the frame's plate, or "Tidak mendeteksi" once the last analysis is over 5 s old (preview stopped). Feature `kamera-anpr` reads /api/anpr/scan.
- Docs: `docs/SPEC-EDGE.md` (§5, endpoint table), `docs/DEVELOPMENT.md` (Perangkat), this entry.

**2. Tests**

| Check                                                         | Result                          |
| ------------------------------------------------------------- | ------------------------------- |
| `make fmt typecheck lint check-docs check-comments dup-check` | pass                            |
| `make test-edge`                                              | pass: ruff, mypy, pytest        |
| Tablet on pc-spbe-01                                          | not run: needs the next release |

**3. Needed from you**

- [ ] After the update: open Perangkat > Kamera ANPR, check the status line moves and a plate shows without switching tabs.

**4. Next**

- Other text read as a plate: the general text detector also boxes stickers and signs; a trained plate detector (`tools/anpr/TRAINING.md`) is the fix.

## 2026-12-21 · web, edge · Live camera views reconnect when the stream ends (branch fix/anpr-tab-live)

**1. Result**

- Root cause of "tab Kamera ANPR shows a plate read only after switching tabs": an `<img>` pointed at an MJPEG stream fires no event when the stream ends or is cut (checked in Chrome: one `load` at the first frame, nothing at the end), so `Picture` never reconnected; the view froze on its last frame, and since the edge reads plates only while a preview stream is open, no new capture came until a tab switch remounted or re-showed the view.
- `apps/web/src/lib/mjpeg.ts` (new): `play` reads the stream with `fetch`, shows each frame as a blob in the `<img>`, and connects again 2 s after the stream ends, fails or sends nothing for 10 s; a still picture (capture.jpg) is shown once. `Picture` (`apps/web/src/components/viewer.tsx`) uses it for every camera view (Gate, Plat, Daftar wajah, Kamera ANPR).
- `edge/spbe_edge/api/stream.py`: each MJPEG part carries `Content-Length`, which the web app cuts frames by.
- Docs: `docs/DEVELOPMENT.md` (Picture), `docs/SPEC-EDGE.md` (MJPEG part), this entry.

**2. Tests**

| Check                                                                                                       | Result                                                                                                                                                        |
| ----------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `pnpm --dir apps/web exec vitest run src/lib/mjpeg.test.ts`                                                 | pass: 6                                                                                                                                                       |
| `make test-edge`                                                                                            | pass: ruff, mypy, 908 pytest                                                                                                                                  |
| `make check`                                                                                                | fail only at `packages/core/src/http/ssrf.test.ts` "rebinds to loopback" (UNAVAILABLE, not VALIDATION; untouched code, fails alone too); all other steps pass |
| `make e2e`                                                                                                  | 61 pass, 1 fail `e2e/swipe.spec.ts` desktop (known flaky; alone 4/4)                                                                                          |
| Local stack, RTSP camera (MediaMTX + recorded video) behind `apps/web/tools/tls-proxy.ts`, proxy killed 4 s | before: view frozen, capture stuck on one plate 30 s; after: stream back within ~4 s, plates keep changing                                                    |
| Real Hikvision camera and tablet on pc-spbe-01                                                              | not run: no access from this session                                                                                                                          |

**3. Needed from you**

- [ ] On pc-spbe-01 after the next update: open Perangkat > Kamera ANPR, drive a plate past, check the read shows without switching tabs.

**4. Next**

- Find what ends the stream on the PC (edge log at the time: an exception in the preview, an edge restart, or Wi-Fi); the view now recovers either way.

## 2026-12-21 · edge · ANPR reads the plate's number row (branch fix/anpr-number-row)

**1. Result**

- On the Hikvision gate camera (1080p) the generic PaddleOCR text detector boxed the plate together with the bumper and a fog lamp, and a tilted two-row plate misread ("DOUTH"): 0 of 6 frames of a truck read. `edge/spbe_edge/vision/anpr/number_row.py` finds the number row inside each box (the tallest character blobs on one fitted, possibly tilted line, letters run together included), rotates it level and cuts it out; `read_frame` reads that row first and the whole box when the row misreads. The same 6 frames now read D 8783 FW (conf 0.87-0.94, about 100 ms a frame on a laptop CPU).
- A stopgap until a trained plate detector and recognizer exist (`tools/anpr/TRAINING.md`).
- Docs: `docs/SPEC-EDGE.md` §5, this entry.

**2. Tests**

| Check                                                                                   | Result                                                                                                                            |
| --------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `pytest tests/test_anpr_*.py tests/test_plate_capture.py tests/test_api_anpr.py` (edge) | pass: 35, synthetic plates only (SEC-9)                                                                                           |
| `pytest -q` (edge, Windows with an fcntl shim)                                          | 908 pass, 6 fail: the known Windows-only ones (pembaruan, pasang, serah, spbe_gate_cli) and test_esp32_bridge, which passes alone |
| `ruff check .`, `ruff format --check .` (edge)                                          | pass                                                                                                                              |
| `mypy .` (edge)                                                                         | pass apart from 3 Windows-only errors (fcntl ioctl, os O_NOFOLLOW, os geteuid)                                                    |
| 6 real frames of one truck through `read_frame`                                         | 6/6 D 8783 FW; one vehicle, daylight, rain; not night (IR) or other plates                                                        |

**3. Needed from you**

- [ ] Pass more vehicles (day, night, a black plate) and check the plate read on tab Kamera ANPR.

**4. Next**

- Train the plate detector and recognizer (`tools/anpr/TRAINING.md`); label only the number row.

## 2026-12-21 · edge · Plate read on the camera's ISAPI picture (branch feat/anpr-snapshot)

**1. Result**

- The plate read takes full-resolution JPEGs from the Hikvision camera (`http://<host>:80/ISAPI/Streaming/channels/101/picture?videoResolutionWidth=1920&videoResolutionHeight=1080`, HTTP digest with the Kamera ANPR login; without the size it answered 640x360) instead of RTSP frames, for every table camera with a password (`edge/spbe_edge/devices/snapshot.py`, `AnprCameras.snapshot_for`). The stream on pc-spbe-01 looked smeared next to the vendor software.
- A failed picture falls back to the stream in the same read; the live view and evidence frames stay on the stream.
- Docs: SPEC-EDGE (Kamera ANPR, Pipeline), STATUS, ADR 0004, TODO T-88, skill setup-pc-spbe.

**2. Tests**

| Check                                             | Result                  |
| ------------------------------------------------- | ----------------------- |
| `cd edge && uv run ruff check . && uv run mypy .` | pass                    |
| `cd edge && uv run pytest -q`                     | pass: 904, 11 skipped   |
| A real Hikvision camera's ISAPI picture           | not run: no camera here |

**3. Needed from you**

- [ ] On pc-spbe-01, confirm the camera answers the ISAPI picture URL with the page login (T-88).

**4. Next**

- Compare the current OCR with fast-alpr on pictures from pc-spbe-01.

**Decisions**

- HTTP port fixed at 80 (shortcut): add an `http_port` column when a camera uses another.

## 2026-12-21 · edge, deploy · Gate CCTV photo per pass (PR #125, branch feat/foto-gate)

**1. Result**

- When the barrier opens at gate-in (`masuk`) and gate-out (`keluar`), the edge takes one CCTV frame in the background after commit (`edge/spbe_edge/foto_gate.py`, OpenCV in process so the camera code never reaches a command line): WebP q70, at most 960 px wide, never enlarged. A slow or missing camera is logged and never holds the barrier.
- Migration 0026: table `gate_photos` (photo_id, visit_id = visits.id, jenis, sha256, path, size, created_at, sent_at). At most 5000 photos or 500 MB wait unsent; the start sweep removes files without a row and gives up rows without a file; a photo unsent for 7 days is given up.
- Serah photo routes for agen-lokasi: `GET /v1/outbox/photos`, `GET /v1/outbox/photos/{photo_id}` (WebP), `POST /v1/outbox/photo-acks` (deletes the file).
- Config cctv.url, `cctv.timeout_s` (4), `cctv.foto_dir`. `deploy/pc-spbe/cctv-env.sh` writes `SPBE_CCTV__URL` (MediaMTX's camera URL, cctv.sh's `KAMERA_PATH`) and `SPBE_CCTV__FOTO_DIR` into edge.env, from both a full `deploy/pc-spbe/install.sh` and `--perbarui-pasang`.
- Docs: `docs/SPEC-EDGE.md`, `docs/SPEC-SYNC-BPT.md`, `docs/SPEC-DATA.md`, `docs/STATUS.md`, `deploy/pc-spbe/README.md`, this entry.

**2. Tests**

| Check                                                             | Result                            |
| ----------------------------------------------------------------- | --------------------------------- |
| `uv run --directory edge pytest -q`                               | pass: 889, 11 skipped             |
| `ruff check .`, `ruff format --check .`, `mypy .` (edge)          | pass                              |
| `shellcheck deploy/pc-spbe/install.sh deploy/pc-spbe/cctv-env.sh` | pass                              |
| A real CCTV grab, `install.sh --perbarui-pasang` on a PC          | not run: no camera, no PC touched |

**3. Needed from you**

- [ ] On pc-spbe-01 after the next release: pass a truck and check a `gate_photos` row and its WebP.

**4. Next**

- agen-lokasi posts the photos to bpt `spbe.unggah_foto`.

## 2026-12-21 · web · "Bacakan" for each plate read on tab Kamera ANPR (branch feat/bacakan-plat)

**1. Result**

- Developer > Perangkat > tab Kamera ANPR: each plate in the reads list has a "Bacakan" button that spells the plate on the tablet's speaker only (never the gate speaker), with the existing `eja_a..eja_z`, `eja_0..eja_9`, `eja_jeda` clips, at Setelan Gate's `voice_speed` (85 until it loads). One plate at a time: pressing it again stops it, pressing another plate stops the first. The Plat page's list stays without the button.
- `apps/web/src/lib/plate-speech.ts`: `spellPlate` (the edge's `_spelled` grouping rule) and `PlateSpeaker`; `GAP_MS` exported from `apps/web/src/lib/voice-player.ts` so both players leave the same silence between clips.
- `edge/tests/fixtures/eja-plat.json`: plate -> clips cases read by both `edge/tests/test_voice.py` and `apps/web/src/lib/plate-speech.test.ts`, so the tablet and the gate cannot spell a plate differently.
- No new clip, migration or feature code.
- Docs: `docs/STATUS.md` (Kamera ANPR), `docs/DEVELOPMENT.md` (Perangkat), this entry.

**2. Tests**

| Check                                                            | Result                                                                                                   |
| ---------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| `make fmt-check lint typecheck`                                  | pass                                                                                                     |
| `make test`                                                      | 525 pass, 1 fail: `packages/core/src/http/ssrf.test.ts` on Node 24 here (known, CI on Node 26 passes it) |
| `make check-docs`                                                | pass                                                                                                     |
| `uv run pytest tests/test_voice.py tests/test_lane_in.py` (edge) | pass: 167                                                                                                |
| The button on a tablet with a live RTSP camera                   | not run: no RTSP camera here                                                                             |

**3. Needed from you**

- [ ] On pc-spbe-01 after the next release: tab Kamera ANPR, show a plate, press "Bacakan" on the tablet.

**4. Next**

- Release as v0.1.14 after merge.

## 2026-12-21 · web, edge · Perangkat: live tests for the ANPR camera and the loop detectors (branch feat/uji-perangkat)

**1. Result**

- Perangkat, tab Kamera ANPR: under the picked camera's live view, the last plate read (picture, plate, conf, registered or not) and every plate read since the tab opened, like the RFID tab's live tags (`usePlateReads` moved to `apps/web/src/app/plat/_parts/use-plate-reads.ts`, shared with the Plat page; feature `kamera-anpr` reads GET /api/anpr/capture and its picture).
- Perangkat, new tab Loop: each lane's loop detector (module and input, Ada kendaraan / Kosong / Tidak terbaca / Tanpa loop, since when), polled every 500 ms, and its latest changes; read only, feature `palang` (no new feature code). Edge `GET /io/loops` from `LaneIo.loop_view()`.
- A loop or a plate tried there still feeds the gate as usual: the tab says to test with the lane empty.
- Tab Loop's change list dates a loop change by the edge's `since` and a read failure or recovery by when the tab saw it (`apps/web/src/lib/loops.ts`, tested).
- Fixed: tab Palang showed "turun" for a module that does not answer. `messages/*.json` held the key "down" twice under "barriers" (status and the lower-relay label), so the label won; the status is now its own key "offline" ("Tidak tersambung").
- Docs: `docs/SPEC-EDGE.md` (GET /io/loops), `docs/DEVELOPMENT.md` (Perangkat), this entry.

**2. Tests**

| Check                                                                                                                                         | Result                                                                                                                                                                                                                                                                                                                                                  |
| --------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `make test-edge`                                                                                                                              | pass: 865, 11 skipped                                                                                                                                                                                                                                                                                                                                   |
| `make fmt-check lint typecheck`                                                                                                               | pass                                                                                                                                                                                                                                                                                                                                                    |
| `make test`                                                                                                                                   | 514 pass, 1 fail: `packages/core/src/http/ssrf.test.ts` (rebind to loopback) on Node 24.22 here, the repo wants 26.12.1; CI (Node 26) passes it                                                                                                                                                                                                         |
| Browser on a test stack (edge with the repo's fake ESP32 board (edge/spbe_edge/sim/esp32.py), web `next start`, a Developer, headless Chrome) | pass: Palang "Tersambung", then "Tidak tersambung" with the board silent; Loop "Ada kendaraan" 2-6 s after loop 1 was stepped on (no push on a Mac, the 5 s `GET /loop`), "Tidak terbaca" and back; Plat read N 8096 BJ (conf 0.88) from the gate video; Kamera ANPR tab renders the reads area for a saved camera; no console error, no failed request |
| Kamera ANPR tab reading a plate from an RTSP camera                                                                                           | not run: no RTSP camera here (a local RTSP server was not allowed to run)                                                                                                                                                                                                                                                                               |

**3. Needed from you**

- [ ] On a PC with a camera and a loop: open Perangkat, tab Kamera ANPR and tab Loop, show a plate, step on the loop.

**4. Next**

- Install on pc-spbe-01 with the next release.

## 2026-12-21 · deploy · Gate CCTV for the cloud relay (branch feat/cctv-relay)

**1. Result**

- `deploy/pc-spbe/cctv.sh` (run by `deploy/pc-spbe/install.sh` after the services): MediaMTX v1.22.1 (pinned SHA-256, `deploy/pc-spbe/cctv/mediamtx.versi`, bundled by `deploy/pc-spbe/bundle.sh` from a build-machine cache), user `mediamtx`, /etc/spbe-cctv (config from bpt's bpt deploy/live/pc.yml.j2, copied byte-identical), service `spbe-cctv` on the tailnet address only, relay secret printed once and kept as an argon2id hash; hidden prompts, "Kamera CCTV dilewati" when the code or relay address is empty.
- `deploy/pc-spbe/install.sh` adds `ffmpeg`, `python3-jinja2`, `python3-argon2`; `deploy/pc-spbe/cek.sh` adds the "CCTV relay" line.
- Docs: `deploy/pc-spbe/README.md` ("Gate CCTV (cloud relay)", checklist D6, reinstall, cek, what it sets up), the `setup-pc-spbe` skill, this entry.
- Review fixes (round 2: `--perbarui-kembali` reruns `deploy/pc-spbe/cctv.sh` too; no new secret unless /dev/tty opens; `sudo` in cek's hint). Round 1: the secret goes to /dev/tty and waits for Enter, and is never made without a terminal; argon2id t=3 m=64 MiB p=4 (as bpt's `bpt: tools/cctv_lokal.sh`); restart backoff to 5 min with no VPN; `CPUWeight=20`, `Nice=10`; `cek` flags a stale listen address; `--perbarui-pasang` reruns `deploy/pc-spbe/cctv.sh` without a prompt where CCTV is set up (never fatal); README: restore /etc/spbe-cctv without old owners, packages always installed, tailscale's `ts-input` vs ufw, the cert-vs-tailnet `cek` ticket.

**2. Tests**

| Check                                                                          | Result                                                                                                     |
| ------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------- |
| shellcheck cctv.sh, cctv/mulai.sh, install.sh, cek.sh, bundle.sh               | pass                                                                                                       |
| Multipass VM (arm64 bundle, fake HEVC camera, `tailscale0` as a veth stand-in) | pass: H.264 768x432 from the relay IP, wrong password / other IP / no user refused, reinstall keeps secret |

**3. Needed from you**

- [ ] Abel: on pc-spbe-01, the camera code and the relay's tailnet IP at the next install; the printed secret into the cloud's vault.

**4. Next**

- bpt Task 8: real camera, relay role, Headscale policy, then this installer on pc-spbe-01.

**Decisions**

- Rendered with Ubuntu's `python3-jinja2` (same Environment as `bpt: tools/cctv_lokal.sh`); `listen_ip` is put in at each start from `tailscale0`'s 100.64.0.0/10 address, so no tailscale CLI or jinja2 runs in the service.

## 2026-12-21 · web, deploy · Start through the app symlink (PR #119, tag v0.1.9)

**1. Result**

- The VM test of the cloud update (v0.1.7 to v0.1.8, VM `pc-spbe-pembaruan`) ended `gagal kembali-db`: after the first swap `spbe-tls` exited at once, because the entry check of `apps/web/tools/tls-proxy.ts` compared the `app` symlink path with the real path. Fixed with `realpathSync` there, in `apps/web/tools/developer-pertama.mjs` and in `apps/web/scripts/move-source-maps.mjs`.
- The rollback's database restore failed too (agen-lokasi PR #25, v1.1.1: the dump goes to `pg_restore` on stdin).
- v0.1.7 and v0.1.8 are not update targets. v0.1.9 (agen-lokasi 1.1.1) is signed and published in perta-pas-rilis.
- Docs: `docs/DEVELOPMENT.md`, `deploy/pc-spbe/README.md`, `docs/TODO.md`, this entry.

**2. Tests**

| Check                                                                                     | Result                                           |
| ----------------------------------------------------------------------------------------- | ------------------------------------------------ |
| `pnpm exec vitest run --config vitest.int.config.ts apps/web/tools/tls-proxy.int.test.ts` | pass: 3 (the symlink test fails on the old code) |
| prettier, eslint, tsc on apps/web                                                         | pass                                             |
| The patched file in the VM's release 0.1.8                                                | pass: spbe-tls active, CA page 200, https 307    |
| Signed update v0.1.9 to a newer release on a VM                                           | not tested yet                                   |

**3. Needed from you**

- Nothing.

**4. Next**

- VM on v0.1.9 by hand, then a signed v0.1.10 pushed from the cloud.
- Then pc-spbe-01: the v0.1.9 bundle once by hand over its current install (no wipe).

## 2026-12-20 · edge, web, deploy · Site PC updates from the cloud (branch feat/pembaruan-pc)

**1. Result**

- Edge: lane hold `POST /api/pemeliharaan` (serah-token, kept across a restart), `GET /api/pembaruan` and `POST /api/pembaruan/cek` (Developer only, audited), health adds `pemeliharaan` and `versi`.
- Web: Pembaruan aplikasi card with Cek pembaruan on Aktivasi PC, maintenance banner, reload on a new version.
- `install.sh --perbarui-bangun <v>` / `--perbarui-pasang <v>` / `--perbarui-kembali` (releases in /opt/spbe-gate/rilis), `cek.sh --mesin`, manifest.json from a tagged `deploy/pc-spbe/bundle.sh`, `tools/tanda.py`, workflow `rilis` (draft release).
- Docs: `deploy/pc-spbe/README.md`, `docs/SPEC-EDGE.md`, `docs/DEVELOPMENT.md`, `docs/STATUS.md`, `docs/TODO.md`, `CLAUDE.md`, the `setup-pc-spbe` skill, this entry.

**2. Tests**

| Check                                             | Result                                                                                         |
| ------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| edge ruff, ruff format, mypy                      | pass                                                                                           |
| edge pytest, affected files                       | pass: 130 (the full suite under a loaded host: 817 pass, 9 timing failures that pass on rerun) |
| web typecheck, eslint, next build                 | pass                                                                                           |
| Playwright `e2e/aktivasi-pc.spec.ts`              | pass: 6                                                                                        |
| shellcheck install.sh, cek.sh, bundle.sh          | pass                                                                                           |
| manifest + signature round trip on a dummy bundle | pass                                                                                           |
| install.sh swap and rollback in a VM              | not tested: the Multipass VM did not start on the loaded host                                  |

**3. Needed from you**

- [x] Abel: release key (password-encrypted PEM, pinned 2026-12-20), secret `AGEN_LOKASI_TOKEN`, and the cloud downloads from the private release repo delta-anugrah/perta-pas-rilis (this repo's releases stay drafts).

**4. Next**

- VM end to end with agen-lokasi's updater.

## 2026-12-20 · edge, deploy · ESP32 loop at the shared gate, RFID one truck per gate (branch feat/esp32-loop-gate)

**1. Result**

- Vicki's ESP32 loop branch (feat/esp32-loop) on top of PR #112, with: the loop belongs to the gate (IN-1 and OUT-1 may share a `loop_input` on one portal; a shared loop starts no pass, the tag names the lane, its clear still ends the pass).
- Loop pushes go to a door on the hotspot, `http://10.42.0.1:8039/api/devices/loop` (`edge/spbe_edge/devices/esp32_loop.py`, kunci.sh opens 8039 to the hotspot only), not the web app on 127.0.0.1:8010; the web's unauthenticated path is gone. Each push shows on Lalu lintas ESP32.
- A barrier close reads `GET /loop` afresh (`read_input_now`); polls back off while the ESP32 is down (5, 10, 20 ... 60 s), two lanes on one loop ask once per 5 s.
- RFID at a shared gate: direction from the visit (as before), one truck per portal, and a 60 s rest per vehicle after it passed (`TAG_REST`; cancel-visit lifts it).
- Fake ESP32 for local runs: `python -m spbe_edge.sim.esp32` (POST /cmd, GET /loop, pushes, down/up), and a bench test of the real door on a laptop for Vicki: `python -u -m spbe_edge.devices.esp32_loop --esp32 <ip>` (port 8039).
- Docs: SPEC-EDGE §3.3, §3.4, §7, deploy/pc-spbe/README (ESP32), OPEN_QUESTIONS #27, TODO T-85.

**2. Tests**

| Check                               | Result                                             |
| ----------------------------------- | -------------------------------------------------- |
| `uv run pytest` (edge)              | pass: 851, 11 skipped                              |
| `ruff check`, `ruff format`, `mypy` | pass                                               |
| prettier, check-comments, doc links | pass                                               |
| fake ESP32 CLI with curl            | pass: GET /loop, POST /cmd, 401 without the key    |
| real ESP32, radar and readers       | not run: needs Vicki's board and pc-spbe-01 (T-85) |

**3. Needed from you**

- [ ] Vicki: firmware event URL to port 8039, test at home (T-85), then restore the gate settings.
- [ ] Confirm radar loop 1 is under the shared gate (OQ #27).

**4. Next**

- Merge PR #112, then this branch; install on pc-spbe-01 with `loops` and `loop_input: 1` on both lanes.

## 2026-12-19 · web + edge · ESP32 traffic on the Palang tab (branch feat/palang-pulse-setelan)

**1. Result**

- Tab Palang, Lalu lintas ESP32: the last 50 commands the edge sent the ESP32 and its answers (a status poll only when it changed), refreshed every 3 s.
- Dengarkan 60 menit opens an HTTP inbox on 10.42.0.1:8038 (kunci.sh opens it to the hotspot only); anything sent there is shown raw with its sender and whether its X-Key matched.
- Docs: SPEC-EDGE §7, STATUS, deploy/pc-spbe/README.

**2. Tests**

| Check                     | Result                                             |
| ------------------------- | -------------------------------------------------- |
| `make test-edge`          | see the PR                                         |
| Inbox from the real ESP32 | not run: ESP32 offline, firmware sends nothing yet |

**3. Needed from you**

- [ ] Ask Vicki to send a test message to http://10.42.0.1:8038/ while the inbox listens.

**4. Next**

- Decide with Vicki what the board should report (loop, button) once it can send.

## 2026-12-19 · web + edge · Barrier relay numbers from the Palang tab, one relay lowers both (branch feat/palang-pulse-setelan)

**1. Result**

- Developer > Perangkat > Palang > Nomor relay: raise and lower relay per barrier, saved for the whole portal (IN-1 and OUT-1 together) without SSH.
- Edge PUT /api/io/barriers/{lane}/relays validates them as a whole config, keeps them in `barrier_relays` (migration 0025) over config.yaml, uses them at once and again at every start.
- `close_coils` may repeat one relay (`[3, 3]`): it lowers both barriers, pulsed once; tab Palang then shows Palang 1 naik, Palang 2 naik, Palang 1 & 2 turun. For Vicki's new ESP32 wiring (Abel 2026-12-18): 2 up 1, 3 down both, 4 up 2, 1 unused.
- Docs: SPEC-EDGE (§1 config, §3.4, §7 barriers), deploy/pc-spbe/README, skill setup-pc-spbe, config.example.yaml.

**2. Tests**

| Check                                   | Result                                                                                       |
| --------------------------------------- | -------------------------------------------------------------------------------------------- |
| `make test-edge`                        | pass: 826 passed, 11 skipped (ruff, mypy clean)                                              |
| `make check`                            | fail: only `packages/core` ssrf.test.ts rebind test (fails alone too, no `packages/` change) |
| Palang tab on pc-spbe-01 with the ESP32 | not run: ESP32 offline (10.42.0.37 unreachable)                                              |

**3. Needed from you**

- [ ] After install on pc-spbe-01 (migration 0025): set 2/4 up, 3/3 down on the Palang tab and press the three buttons.

**4. Next**

- Confirm with Vicki the ESP32 firmware pulses relay 3 for both motors.

## 2026-12-19 · web + edge · RFID tags go to the cloud first (branch feat/tag-cloud)

**1. Result**

- Pasang tag and the Tag RFID tab register the EPC on the cloud through agen-lokasi (`daftar_tag`) before storing it; stored only on `baru` (the cloud's id kept as the row id) or `sudah`. Offline, tag taken, truck already tagged, truck not on the cloud, or the daily limit: refused with its own text, nothing changes. No offline fallback.
- `POST /api/vehicles` no longer takes an `epc` (the old bypass).
- Tag writes (`/api/vehicles/{id}/tag`, `POST /api/rfid-tags/cloud`) are Developer only: `tag-rfid` is a Developer feature, `kendaraan` no longer covers a vehicle's tag; Pasang tag and Tag hilang are hidden from other roles.
- Tag RFID tab: "Kirim tag lama ke cloud" sends each unconfirmed active tag once, reports each answer, stops at the limit, offline or a down agent.
- Migration 0024: `rfid_tags.cloud_confirmed_at`; the master pull stamps the tags it brings (TID may be null, the gate still matches by EPC).
- Docs: `docs/SPEC-EDGE.md`, `docs/SPEC-DATA.md`, `docs/STATUS.md`, `docs/DEVELOPMENT.md`, this entry.

**2. Tests**

| Check                                                                                   | Result                                                                                    |
| --------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| `make check` (fmt-check, lint, typecheck, test)                                         | pass except the known `packages/core/src/http/ssrf.test.ts` (500 of 501)                  |
| `make -k dup-check check-docs check-comments check-workflows check-env-example ai-lint` | pass                                                                                      |
| `make test-web-db`                                                                      | pass: 158                                                                                 |
| `make test-edge`                                                                        | pass: 816, 11 skipped                                                                     |
| `pnpm exec playwright test` (fake agent on 3198 for the run: 3199 was taken)            | 60 of 61; the new kendaraan spec's tab locator fixed, then `e2e/kendaraan.spec.ts` 6 of 6 |

**3. Needed from you**

- [ ] Merge only after agen-lokasi PR #22 and bpt v0.0.112 are live; then on pc-spbe-01, as a Developer, press "Kirim tag lama ke cloud" once.

**4. Next**

- The cloud lookup (`POST /v1/agent/master/cari`) on Cek tag; a TID once the reader reports one.

## 2026-12-19 · web · Two-line sidebar lights, version on the splash, "Gate masuk/keluar" lane tabs, capital page titles, theme-aware clock (branch fix/web-tampilan)

**1. Result**

- Sidebar lights are a two-line grid: the dot centred on both lines, name (and last-up time) on line 1, the state small on line 2, tight spacing (`apps/web/src/components/status-row.tsx`, `apps/web/src/app/globals.css`).
- The last-up time ("12 dtk lalu", "belum pernah") shows only on a red light; a green light shows none. A tap still opens the full times.
- The PWA splash shows "Versi <APP_VERSION>" small at the bottom centre (`apps/web/src/components/splash.tsx`, `apps/web/src/app/layout.tsx`, message shell.version).
- Gate lane tabs: "IN-1 · masuk" / "OUT-1 · keluar" became an arrow icon plus "Gate masuk" / "Gate keluar", numbered only when one direction has more than one lane (`apps/web/src/app/gate/_parts/gate-view.tsx`); messages gate.laneChoice and gate.direction removed, gate.laneName added; `e2e/tablet.spec.ts` clicks "Gate keluar".
- The page title in the header (`.topbar h1`) is in capitals on every page.
- The header clock follows the theme: a light card in light mode, the dark plate in dark mode (always dark before).
- Web only: no edge, API or migration change.
- Docs: `docs/STATUS.md`, `docs/DEVELOPMENT.md`, `docs/SPEC-EDGE.md` (§7 /health), this entry.

**2. Tests**

| Check                                                                   | Result                                                                   |
| ----------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| Local stack on a Mac (`make up`, fake agent), checked by Abel in Chrome | pass: lights, splash version, lane tabs, titles, clock in light and dark |
| `make check`                                                            | see the PR                                                               |
| Tablet (portrait)                                                       | not tested: needs the next installer                                     |

**3. Needed from you**

- [ ] Check on the tablet after the next installer.

**4. Next**

- Ship with the next installer (v0.1.5).

**Decisions**

- Abel 2026-12-19: last-up time only on red lights; page titles always in capitals; the header clock follows the theme; lane tabs "Gate masuk" / "Gate keluar" with an arrow, no emoji.

## 2026-12-18 · web · "Tarik data" in the sidebar under the Cloud light (branch feat/tarik-sidebar)

**1. Result**

- The pull-now button moved from the Dokumen page to the sidebar, under the Cloud light, renamed "Tarik data": it pulls SPA/LO and the masters (companies, vehicles, crews, RFID tags) through agen-lokasi (`apps/web/src/components/pull-data.tsx`).
- Same rule as before: shown only to who may open Dokumen; the server check of `POST /api/documents/pull` is unchanged. The success text names the master outcome (`ok`, `unsupported`, `failed`; an older agent: documents only). The lights reload after a pull.
- The Dokumen page keeps only "Data dokumen terakhir diperbarui".
- Docs: `docs/STATUS.md`, `docs/SPEC-EDGE.md`, `docs/ARCHITECTURE.md`, `docs/DEVELOPMENT.md`, this entry.

**2. Tests**

| Check                                                                                   | Result                                                                   |
| --------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| `make check` (fmt-check, lint, typecheck, test)                                         | pass except the known `packages/core/src/http/ssrf.test.ts` (499 of 500) |
| `make -k dup-check check-docs check-comments check-workflows check-env-example ai-lint` | pass                                                                     |
| On the tablet                                                                           | not tested: needs an installer                                           |

**3. Needed from you**

- [ ] Press "Tarik data" on the tablet after the install.

**4. Next**

- Installer, then the tablet check in portrait.

## 2026-12-18 · web + edge · Status lights show when each last synced (branch feat/sync-terakhir)

**1. Result**

- Each sidebar light shows when it was last up ("12 dtk lalu", "belum pernah"), counted from the PC's time of the health answer (`checked_at`), never the tablet's.
- Tapping a light opens a dialog with full WIB times per device; the Cloud light's lists the last report, last SPA/LO pull, last master pull and the unsent count.
- Edge GET /api/health adds `last_ok` (`{db, cameras, io, rfid, anpr}`, in memory, stamped when a check passes, kept when it fails); existing fields unchanged. No migration, no new polling.
- Web health adds `cloud_sync` from agen-lokasi's GET /status; `last_documents_pull_at` and `last_master_pull_at` are optional, so an older agent still parses.
- The Palang & loop light now names the module that is down, like RFID and Kamera plat.
- Docs: SPEC-EDGE (§7 /health), STATUS.

**2. Tests**

| Check            | Result                                                                                                  |
| ---------------- | ------------------------------------------------------------------------------------------------------- |
| `make test-edge` | pass: 815 passed, 11 skipped                                                                            |
| `make check`     | pass except the known `packages/core/src/http/ssrf.test.ts` failure on this Mac (490 of 491 tests pass) |
| `make e2e`       | 58 passed, 1 failed: `e2e/swipe.spec.ts` on /login (no lights there; known flaky)                       |

**3. Needed from you**

- [ ] Check the lights and dialog on the tablet in portrait once deployed.

**4. Next**

- Deploy together with agen-lokasi PR #23 so the pull times show (before it: "belum pernah").

## 2026-12-18 · edge · Master data from the cloud: `POST /v1/inbox/master` (branch feat/tarik-master)

**1. Result**

- New serah route `POST /v1/inbox/master` (`edge/spbe_edge/sync/inbox_master.py`): agen-lokasi posts each `bpt.spbe.tarik_master` page; companies, vehicles, crews and RFID tags are upserted by cloud id in one transaction, with no outbox row, so the tablet and the gate know MOR-made masters.
- Inactive, blocked, lost and deleted rows are stored as such; a bad row refuses the page with 422 `INBOX_ROW`.
- A cloud row whose code, plate or EPC a gate-made row holds takes it over: foreign keys move to the cloud id, the local row is retired (`<key>~<id>`), never swapped back.
- `next_crew_code` moved from `edge/spbe_edge/api/face.py` to `edge/spbe_edge/db/repo.py` (cloud crews get `AMT-003` style codes); `stub_company` shared with the documents inbox. No migration.
- Docs: SPEC-SYNC-BPT, SPEC-EDGE (Downlink), ARCHITECTURE.

**2. Tests**

| Check                                                              | Result                       |
| ------------------------------------------------------------------ | ---------------------------- |
| `cd edge && uv run ruff check . && uv run mypy . && uv run pytest` | pass: 813 passed, 11 skipped |

**3. Needed from you**

- [ ] End-to-end master pull test on a dev PC (agen-lokasi PR #20 merged, 4f1cbd6).

**4. Next**

- The agen-lokasi side is done (PR #20, 4f1cbd6); remaining: the end-to-end pull from the cloud on a dev PC.

**Decisions**

- Take-over by repointing foreign keys and retiring the local row: a hard delete is refused on companies and vehicles (0008) and an id map would have to be read by every query.
- A company's INACTIVE is stored as `deleted_at` (the edge company has no status column; nothing at the gate read one).

## 2026-12-18 · edge, web, deploy · ESP32 access from a tablet or laptop (PR #108)

**1. Result**

- Perangkat > Palang: Developer opens a 60-minute bridge, http://10.42.0.1:8037/ to the ESP32 (hotspot keeps `ap_isolate=1`)
- kunci.sh opens 8037 to the hotspot only; nothing listens while closed
- Docs: SPEC-EDGE, STATUS, DEVELOPMENT, deploy/pc-spbe/README.md, skill setup-pc-spbe, .claude/README.md

**2. Tests**

| Check            | Result                                                        |
| ---------------- | ------------------------------------------------------------- |
| `make test-edge` | pass: 784, 11 skipped (new `edge/tests/test_esp32_bridge.py`) |
| `make check`     | pass except the known `packages/core/src/http/ssrf.test.ts`   |
| pc-spbe-01       | not run: needs an installer with this commit                  |

**3. Needed from you**

- [ ] Install on pc-spbe-01, open access from the tablet, then switch `ap_isolate` back to 1

**4. Next**

- ESP32 firmware: reconnect to Wi-Fi by itself after the hotspot restarts

## 2026-12-18 · web, deploy · Offline gate: no waiting on the cloud, honest Cloud light (branch fix/offline-cepat)

**1. Result**

- SPA/LO check: with an activated agent's last heartbeat older than 150 s (a down or not-activated agent is still asked: it fails at once), or within a minute of a check that found no cloud, the number is saved as not checked at once instead of after 3.5 s (`apps/web/src/server/cloud.ts`, `quickCek`).
- Cloud light: red "terputus" when agen-lokasi has not reached the cloud in 150 s; it stayed green offline whenever nothing was queued (pc-spbe-01, 2026-12-18). The web answers the health call itself (`apps/web/src/app/api/health/route.ts`) and adds `cloud_online`.
- Hotspot DNS: the tablet gets 10.42.0.1 (systemd-resolved's extra stub) instead of 1.1.1.1 / 8.8.8.8, which left every lookup waiting ~5 s offline; ufw opens 53 to the hotspot only.
- Docs: SPEC-EDGE.md (/health), STATUS.md, DEVELOPMENT.md, deploy/pc-spbe/README.md (firewall, hotspot), setup-pc-spbe skill.

**2. Tests**

| Check                                               | Result                                                                    |
| --------------------------------------------------- | ------------------------------------------------------------------------- |
| `make -k check`                                     | pass but 1 known: `packages/core` ssrf.test.ts (Mac DNS); 482 of 483 pass |
| `make test-web-db`                                  | pass: 147                                                                 |
| `make e2e`                                          | 57 pass, 2 fail: swipe.spec.ts (known flaky on origin/dev, not touched)   |
| hotspot DNS on a real PC or the `mac80211_hwsim` VM | not tested: needs the installer on pc-spbe-01 (sudo)                      |

**3. Needed from you**

- [ ] Install on pc-spbe-01, then on the tablet: unplug the PC's internet, type an SPA/LO (saved at once, "Belum dicek cloud"), Cloud light red within ~2.5 minutes.

**4. Next**

- Plug the plate camera and RFID into a switch with the PC, so an internet outage never takes the devices with it.

## 2026-12-18 · edge, web · Gate: a failed SPA/LO stays visible (branch fix/gate-review-tablet)

**1. Result**

- Edge: the lane snapshot carries `typed_document` `{type, number, code}`, the typed SPA/LO number that failed the check (or the document unbound at the barrier's recheck); display only, never the visit's document or a cargo amount; cleared when a good number is bound and when the pass ends.
- Gate: with no linked document the Dokumen row shows that number with a red tag of its reason ("Dokumen ini sudah dipakai"), and the Dokumen step stays red when the pass went on with a DOC\_\* flag.
- Docs: SPEC-EDGE.md §4.4, STATUS.md (lane screen).

**2. Tests**

| Check                                                   | Result    |
| ------------------------------------------------------- | --------- |
| `cd edge && uv run pytest -q`                           | pass: 790 |
| `pnpm exec vitest run src/app/gate src/i18n src/lib`    | pass: 124 |
| `pnpm exec tsc --noEmit`, eslint, prettier on the files | pass: 27  |

**3. Needed from you**

- [ ] On the tablet: type a used LO, allow it, and check the Dokumen row and step.

**4. Next**

- Nothing.

## 2026-12-18 · edge+web · Loop detector dari ESP32 (branch feat/esp32-loop)

**1. Result**

- Relay ESP32 sekarang juga membaca loop: modul `esp32_http` dengan `loops: n`, lajur memakai nomor loop ESP32 sebagai `loop_input`. Edge membaca `GET /loop` paling lama tiap 5 s; ESP32 tidak menjawab = loop tidak terbaca, palang tidak diturunkan.
- Endpoint `POST /api/devices/loop` `{loop, detected}` untuk kiriman perubahan loop dari ESP32, dibuka tanpa login web, dicek dengan `X-Key` ESP32 itu sendiri; kiriman dobel atau hilang aman.
- Disepakati langsung dengan sesi firmware ESP32: URL event `http://10.42.0.1:8010/api/devices/loop`, 2 loop (GPIO 33, 13), relay 1 naik kiri, 2 turun kiri, 3 naik kanan, 4 turun kanan, pulse 500 ms.
- Docs: SPEC-EDGE §3.4 dan §7, SPEC config, README deploy (bagian ESP32), STATUS, OPEN_QUESTIONS #27.

**2. Tests**

| Check                | Result                                                                                                             |
| -------------------- | ------------------------------------------------------------------------------------------------------------------ |
| edge: ruff, mypy     | pass; mypy ioctl di `edge/spbe_edge/devices/io_usb.py` hanya di Windows                                            |
| edge: pytest         | pass: 787; gagal bawaan Windows `test_spbe_gate_cli` (kutip di nama file), `test_voice` lolos saat diulang sendiri |
| `vitest` access.test | pass: 20                                                                                                           |
| uji di jaringan gate | not run: laptop dev tidak tersambung ke SPBE-GATE-NT                                                               |

**3. Needed from you**

- [ ] Isi lajur untuk loop 1 dan loop 2 (OQ #27), dan pastikan hotspot SPBE-GATE-NT dinyalakan PC SPBE.
- [ ] Uji di PC SPBE: `loops: 2` di config, `SPBE_RELAY_KEY` di edge.env, lalu lewatkan kendaraan di atas loop.

**4. Next**

- Uji end-to-end di jaringan gate bersama sesi firmware ESP32.

## 2026-12-18 · web · UI layout audit fixes (branch fix/ui-layout-audit)

**1. Result**

- Gate: the SPA/LO type select keeps "SPA" whole on tablet and phone (`.doc-row` min width); the step strip wraps to two columns at 480 px and below, so "Identifikasi 1/2" is no longer cut.
- Gate: the simulation panel is solid (no truck scene behind it), the idle lane card is compact on the simulation page, the truck photo picker shows "Pilih foto" / "Belum ada file" instead of the browser's English text, the face camera fills its box (no black bars) and the plate camera shows "Belum ada gambar plat" while it has no frame.
- Face ID: "Cek wajah" stays above the fold on the tablet.
- Header: the red dot gets the label "Perangkat terputus" (dot only at 600 px and below); the phone eyebrow wraps instead of being cut; the desktop sidebar keeps "Versi" visible at its bottom.
- Tables: sort buttons have a 40 px hit area without a taller header row.
- Developer > Perangkat, tab Palang: a lane with its own barrier is named "Palang 1", "Palang 2" by config order, with no lane codes (IN-1 / OUT-1); every raise and lower button shows, greyed out without its relay; the shared portal stays "Gate 1 (masuk & keluar)".
- Activation errors say "Tim Perta Solusi Energi" instead of "tim nexio" (`giveId`, `AGEN_DOWN`; OQ #19, T-49).
- Docs: STATUS.md, DEVELOPMENT.md, TODO.md (T-60) and deploy/pc-spbe/README.md describe the header label.

**2. Tests**

| Check                                             | Result                                                                                                                       |
| ------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `make check`                                      | pass except `packages/core/src/http/ssrf.test.ts` "rebinds to loopback" (1 of 467; this change does not touch packages/core) |
| Playwright audit, 17 pages x desktop/tablet/phone | pass: no new issues; cut header text and 18 px sort buttons gone                                                             |

**3. Needed from you**

- [ ] Check the gate and Face ID on the Tab A11.

**4. Next**

- Look at the ssrf rebind test failure on its own.

## 2026-12-18 · web · PIN, nonaktif dan role akun lain hanya Developer (branch feat/pin-petugas-developer)

**1. Result**

- Celah setelah 0022: Gate Keeper (fitur `petugas` Ubah) bisa me-reset PIN Gate Keeper lain, lalu masuk sebagai dia dan mencatat keputusan SOP atas namanya. Ditutup.
- Proxy: fitur `petugas` kini hanya mencakup `GET`/`POST /api/staff` (lihat dan tambah); ganti PIN, nonaktifkan dan ganti role akun lain tidak dicakup fitur mana pun, jadi hanya Developer.
- Server: `setPin` (akun lain) dan `deactivateStaff` menolak selain Developer dengan 403 `DEVELOPER_ONLY` (`STAFF_ABOVE_YOU` dihapus); `changeRole` sudah hanya Developer. PIN sendiri tetap lewat /akun (`PUT /api/auth/pin`). Edge tidak punya rute PIN petugas. Tanpa migrasi.
- Layar Petugas: menu baris (Ganti PIN, Nonaktifkan, Ganti role) hanya untuk Developer.
- Rapi: label saklar `manager_hold` dihapus dari `messages/*.json` (tidak dipakai lagi), komentar `StaffRole` di `apps/web/src/lib/api.ts`.
- Docs: FLOW-GATE, SPEC-DATA, SPEC-EDGE, STATUS, TODO (T-83).

**2. Tests**

| Check                                                       | Result                                                         |
| ----------------------------------------------------------- | -------------------------------------------------------------- |
| `cd edge && uv run pytest -q`                               | lulus: 774, 11 skipped                                         |
| `make test-web-db` (Postgres baru)                          | lulus: 147                                                     |
| `make check`                                                | lulus kecuali `packages/core` ssrf rebind (gagal juga sebelum) |
| `playwright test hak-akses tablet setelan-gate --workers=1` | lulus: 19                                                      |

**3. Needs from you**

- [ ] Review dan merge PR ini ke `dev`; uji di tablet ikut T-83.

**4. Next**

- Pasang bersama installer gate T-83.

**Decisions**

- Abel 2026-12-18: Gate Keeper hanya lihat dan tambah petugas; reset PIN, nonaktifkan, ganti role akun lain hanya Developer.

## 2026-12-18 · edge, web · Dua peran: Gate Keeper dan Developer, langkah SOP tanpa PIN kedua (branch feat/dua-peran)

**1. Result**

- Migrasi 0022: akun Supervisor (Manager SPBE), Kepala Regu, Petugas Administrasi jadi `GATE_KEEPER` (kode tetap), ketiga role dihapus, `extra_roles` dikosongkan, baris `manager_hold` dihapus; Gate Keeper dapat semua level Supervisor kecuali Dokumen (Lihat + `buat_manual` miliknya). Peran, Hak Akses, Aktivasi PC tetap Developer.
- Web: BAST, verifikasi muatan, fasilitas, GI dicatat atas nama sesi yang masuk (`signedIn`), tanpa kode + PIN; fitur `gate` Ubah untuk semuanya. Dihapus: rute daftar petugas SOP, rute jawab HOLD SOP dan rute peran tambahan, pemilih petugas, peran tambahan di Ganti role, saklar `manager_hold` di Setelan Gate. HOLD dijawab gate keeper lewat override biasa.
- Edge: `_decides` menerima `GATE_KEEPER` dan `DEVELOPER`. Gate keeper pertama `SPV-001` dari `SUPERVISOR_PIN`.
- Docs: FLOW-GATE (Alur SOP), SPEC-EDGE §4.6, SPEC-DATA (0022), STATUS, TODO (T-83).

**2. Tests**

| Check                                                | Result                                                                                       |
| ---------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| `cd edge && uv run pytest -q`                        | lulus: 774, 11 skipped (termasuk `test_migration_0022`)                                      |
| `ruff check`, `mypy --strict spbe_edge/orchestrator` | lulus                                                                                        |
| `make test-web-db`                                   | lulus: 145                                                                                   |
| `make check`                                         | lulus kecuali `packages/core` ssrf rebind (tidak disentuh, gagal juga sebelumnya di Mac ini) |
| `make e2e` (paralel)                                 | flaky karena load Mac 48: tiap putaran beda tes yang timeout                                 |
| `playwright test --workers=1` (e2e DB)               | lulus: 59                                                                                    |
| Tablet A11 dan pc-spbe-01                            | belum dites: menunggu merge dan installer (T-83)                                             |

**3. Needs from you**

- [ ] Review dan merge PR ini ke `dev`, lalu rilis bpt v0.0.105 dan pasang installer gate (T-83).

**4. Next**

- Rilis bpt v0.0.105 + installer gate bersama (bpt dulu).

**Decisions**

- Abel 2026-12-17: di lapangan satu gate keeper menjalankan semuanya; peran Manager bisa kembali kalau SPBE punya.

## 2026-12-17 · edge · awak boleh membawa truk mana pun dari PT-nya sendiri (PR #99)

**1. Result**

- `repo.candidate_crews`: kandidat wajah = awak aktif PT truk itu (AMT untuk skid tank, DRIVER untuk lainnya); `crew_vehicle_links` tidak dipakai lagi (tabel tetap ada). Menggantikan aturan 1 truk = 1 awak.
- Awak PT lain: dengan `crew_check` nyala jadi `CREW_SUBSTITUTE` ("awak PT lain"), gate keeper memutuskan dengan alasan. Sisi cloud: bpt #201.
- Docs: SPEC-EDGE.md, FLOW-GATE.md, SPEC-DATA.md, spec suara gate.

**2. Tests**

| Check                         | Result                                                                  |
| ----------------------------- | ----------------------------------------------------------------------- |
| `cd edge && uv run pytest -q` | pass: 773 passed, 11 skipped                                            |
| `make -k check`               | pass kecuali 1 tes SSRF "rebinds to loopback" (tidak disentuh, DNS Mac) |

**3. Needed from you**

- [ ] Pasang di pc-spbe-01, lalu uji wajah awak PT lain (HOLD) dan awak PT sendiri di truk lain (lolos).

**4. Next**

- T-3: layar pengecualian lintas PT, bila memang dibutuhkan.

## 2026-12-17 · edge, web · Scan ulang Face ID, Baca plat lagi, "Wajah tidak cocok", klip dipangkas (branch feat/rescan-face-plate)

**1. Result**

- Wajah gagal: kamera wajah tidak lagi besar di depan; kamera wajah kecil ("Kamera wajah") di baris kamera di samping Kamera plat dengan tombol "Scan ulang Face ID" (`POST /lanes/{lane}/retry-face` → FACE_CHECK, kamera besar tampil lagi). Edge menerimanya dari HOLD wajah (kini juga `CREW_SUBSTITUTE`) dan dari CHECKLIST dengan flag wajah (mode warn); flag wajah dihapus, OVERRIDE tetap. Tombol "Ulangi cek wajah" di kotak HOLD dihapus. Snapshot `face_rescan`.
- "Baca plat lagi" di bawah Kamera plat (snapshot `plate_reread`): `POST /lanes/{lane}/reread-plate` membaca kamera ANPR lajur paling lama `timeouts.identify_s`, di HOLD identitas atau setelah `ANPR_MISS` (DOC_CHECK, FACE_CHECK, CHECKLIST). Plat truk ini: `ANPR_MISS` hilang, "Plat valid"; plat kendaraan lain: "Plat tidak terbaca" lalu `PLATE_RFID_MISMATCH` (flag di mode warn tanpa `tag_check`, selain itu HOLD yang kembali ke langkahnya); tidak terbaca: "Plat tidak terbaca" lagi, 422 `NO_PLATE_READ`. 409 `NOT_REREADING`, 503 `NO_ANPR_MODELS`.
- Klip baru `wajah_tidak_cocok`: wajah kru terdaftar yang bukan kru truk ini (`crew_check` nyala) berbunyi itu, bukan "Wajah valid", lalu HOLD `CREW_SUBSTITUTE`. Web: `CREW_SUBSTITUTE` menyalakan langkah wajah.
- Suara terlambat: event sudah keluar saat itu juga; penyebabnya hening di klip (~0,25 s depan, ~1 s belakang) karena tablet dan speaker memutar satu klip sekali jalan. 14 klip kata (mp3 + wav) dipangkas ke 0,05 s / 0,15 s, tiap klip ~1 s lebih pendek (`apd_lengkap` 2,0 → 0,95 s); urutan APD, fasilitas, gerbang terbuka sampai ~2 s lebih cepat.
- Docs: FLOW-GATE (Suara gate, Masuk langkah 2), SPEC-EDGE §4.1/§4.4/§4.5/§7, spec suara gate (addendum), STATUS, TODO (T-80).

**2. Tests**

| Check                                                        | Result                                                                                                        |
| ------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------- |
| `cd edge && uv run pytest -q`                                | lulus: 773, 11 skipped                                                                                        |
| `uv run ruff check`, `ruff format --check`, `mypy spbe_edge` | lulus                                                                                                         |
| `pnpm lint`, `pnpm typecheck`                                | lulus                                                                                                         |
| `pnpm test`                                                  | 466 lulus, 1 gagal: `packages/core` ssrf rebind (tidak disentuh branch ini, gagal juga di Mac ini sebelumnya) |
| `make test-web-db`                                           | lulus: 147                                                                                                    |
| Playwright `E2E_DB=1 --workers=1`                            | lulus: 59 (termasuk `e2e/tablet.spec.ts`)                                                                     |
| di tablet A11 / pc-spbe-01                                   | belum dites: T-80, setelah Abel memasang                                                                      |

**3. Needed from you**

- [ ] Pasang di pc-spbe-01 setelah merge, lalu uji T-80.

**4. Next**

- T-80 setelah merge ke `dev`.
- Klip `wajah_tidak_cocok` ikut dibuat ulang lewat Azure sebelum rollout (T-73).

## 2026-12-17 · edge, web · plat dieja di gate masuk (`voice_plate_spell`) dan "Plat tidak terdaftar"

**1. Result**

- Saklar baru Setelan Gate "Bacakan plat nomor (gate masuk)" (migrasi 0021, key `voice_plate_spell`, tanpa baris = mati; downgrade menghapus barisnya).
- Nyala: lajur IN mengeja bacaan plat pertama dari ANPR (juga foto truk) huruf demi huruf, jeda pendek antar kelompok, sebelum klip RFID dan plat; sekali per truk, plat diketik dan gate keluar tidak pernah.
- 37 klip baru `eja_a`..`eja_z`, `eja_0`..`eja_9`, `eja_jeda` (Ardi, dipotong heningnya, 0,3-0,7 s) dan `plat_tidak_terdaftar` (plat terbaca tapi tidak di register; dulu "tidak terbaca"), mp3 di `apps/web/public/suara/`, wav di `edge/spbe_edge/assets/suara/`.
- Antrean tablet dan speaker 8 → 24 klip, snapshot `voice` 20 → 40 klip, supaya ejaan tidak menggeser klip lain.
- Docs: FLOW-GATE, SPEC-EDGE §4.2/§4.5, SPEC-DATA, STATUS, TODO (T-78), DEVELOPMENT, spec suara gate.

**2. Tests**

| Check                                                                         | Result                                                                    |
| ----------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy .` (edge) | pass                                                                      |
| `uv run pytest -q` (edge)                                                     | pass: 730, 11 skipped                                                     |
| `pnpm --dir apps/web run typecheck`, `pnpm run lint`                          | pass                                                                      |
| `pnpm run test`                                                               | 467 pass, 1 fail: `packages/core` ssrf.test.ts (DNS lokal, sudah dikenal) |
| `make check-docs`, `make check-comments`                                      | pass                                                                      |
| `make test-web-db`                                                            | pass: 146                                                                 |
| di tablet A11 / speaker pc-spbe-01                                            | belum dites: T-78                                                         |

**3. Needed from you**

- [ ] Dengarkan ejaan di alat asli (T-78); nomor migrasi jadi 0021 setelah 0019 BAST dan 0020 alasan.

**4. Next**

- T-78 setelah merge ke `dev`.

## 2026-12-17 · edge · kamera plat andal: frame basi ditolak, baca ulang, stream dibuka saat start

**1. Result**

- Frame basi: `CaptureSource` (`edge/spbe_edge/devices/camera.py`) membuang frame terakhir begitu stream putus, dan tidak memberi frame kamera live yang lebih tua dari `FRAME_MAX_AGE_S` (2 s, stream macet). Selama reconnect (backoff sampai 30 s) baca plat tidak dapat frame, jadi tidak ada plat, bukan plat truk sebelumnya. Video uji yang di-pause tetap memegang frame-nya.
- Baca ulang: `AnprService` (`edge/spbe_edge/vision/anpr/service.py`) mengulang baca plat selama attempt masih IDENTIFYING (jeda `RETRY_GAP_S` 0,3 s, paling lama `identify_s`), lalu mengirim plat pertama sekali. Attempt keluar dari IDENTIFYING: baca dibatalkan, tidak ada yang dikirim.
- Stream plat dibuka saat start: tiap lajur membuka kamera platnya begitu baris Kamera ANPR termuat (event `loaded` di `AnprCameras`), tanpa menunggu truk atau tablet, dan kamera yang diganti di halaman dibuka dalam `KEEP_OPEN_S` (5 s). `reload()` kini mengganti daftar kamera sebelum menutup stream lama, supaya stream lama tidak dibuka lagi.
- Health edge (GET /api/health) kamera plat: hidup bila ada frame segar (konstanta `STALE` 5 s dihapus; stream putus langsung merah).
- Docs: SPEC-EDGE.md (§5 ANPR), STATUS.md (M6), TODO.md (T-79 uji lapangan), ADR 0004 (stream dibuka saat start).

**2. Tests**

| Check                          | Result                                                                                                                       |
| ------------------------------ | ---------------------------------------------------------------------------------------------------------------------------- |
| `uv run pytest -q` (edge)      | pass: 730 passed, 11 skipped (6 tes baru: stream macet, stream putus, reconnect, baca ulang, berhenti saat attempt, startup) |
| `uv run ruff check .`          | pass                                                                                                                         |
| `uv run ruff format --check .` | pass                                                                                                                         |
| `uv run mypy .`                | pass: 174 files                                                                                                              |
| `make check-docs`              | pass                                                                                                                         |
| `make check-comments`          | pass: 675 files                                                                                                              |

**3. Needed from you**

- [ ] Uji lapangan T-79 di pc-spbe-01 setelah merge.

**4. Next**

- Uji lapangan T-79 (cabut kamera di tengah shift, truk pertama sesudah restart).
- Baca ulang juga saat HOLD identitas (`VEHICLE_UNKNOWN`), bila lapangan butuh.

## 2026-12-17 · edge, web · saklar Cek plat di gate keluar (`exit_plate_check`), suara SOP lebih awal, urutan Logbook, penolakan kode SOP

**1. Result**

- Saklar baru di Setelan Gate "Cek plat di gate keluar" (migrasi 0018 menambah key `exit_plate_check`, tanpa baris = mati bawaan; downgrade menghapus barisnya).
- Mati (bawaan): lajur OUT mengenali kendaraan dari tag RFID saja, langsung (plat tidak ditunggu, tidak dibandingkan, tanpa `PLATE_RFID_MISMATCH`, tanpa klip plat). Tanpa tag dikenal: HOLD `RFID_MISSING` bila plat (ANPR atau diketik gate keeper) menunjuk kendaraan, juga di mode warn, bisa diizinkan dengan alasan; tidak ada: `VEHICLE_UNKNOWN`. Lalu cek kunjungan terbuka seperti biasa (`NO_OPEN_VISIT`).
- Nyala: perilaku lama (tag dan plat harus cocok). Lajur IN tidak berubah.
- Tablet: snapshot lajur membawa `exit_plate_check`; lajur OUT tanpa cek plat menampilkan baris RFID saja ("Identifikasi 1/1"), tanpa baris plat merah "Tidak terbaca".
- Kolom Alasan (textarea) di Dokumen sekarang bergaris dan berpadding seperti kolom lain: gaya bersama `button, input` di `apps/web/src/app/globals.css` kini juga untuk `textarea` (lebar penuh, tinggi bisa ditarik).
- Logbook: pilihan urutan "Terbaru" (bawaan, seperti sebelumnya) atau "Terlama" di samping tanggal; diurutkan di server (`GET /api/logbook?order=newest|oldest`), jadi halaman tabel tetap benar.
- Suara SOP lebih awal (Abel, uji tablet): "APD lengkap" terdengar begitu kotak APD dicentang (tablet mengirim `POST /lanes/{id}/apd`, edge `LaneIn.apd()`), bukan saat Buka palang; hapus centang tidak bersuara; tablet lama tetap bersuara saat checklist disimpan.
- "Fasilitas bongkar siap" terdengar begitu Manager mengonfirmasi selagi skid tank belum sampai palang (`facility_ready` mati → hidup di `LaneIn.facility()`); lajur tablet itu melihatnya saat itu juga (refresh sesudah simpan), lajur lain paling lambat ~2,5 detik. Fasilitas yang sudah siap sebelum truk datang: tetap saat checklist lolos. Kedua klip tidak terulang saat checklist disimpan (sekali per attempt).
- Kode petugas di form BAST (dan HOLD, Fasilitas, Verifikasi) sudah memakai pemilih nama yang sama; kalau belum ada petugas dengan peran itu, sekarang tertulis "Belum ada petugas dengan peran ..." (dulu pemilihnya hilang tanpa keterangan).
- Kode yang tidak memegang peran aksi SOP: server mengirim `roles` (kode peran yang boleh, tanpa data petugas) bersama 403 `ROLE_NOT_ALLOWED`; tablet menulis "Kode ini tidak berhak melakukan ini. Yang boleh: Manager SPBE. Hubungi Manager SPBE." Teks halaman Petugas tidak berubah.
- Alasan minimal 2 huruf, bukan 10 (Abel 2026-12-17), di semua kolom alasan: HOLD Izinkan/Tolak, Batalkan kunjungan, dokumen manual, edit dan batal dokumen, BAST tanpa foto. Satu konstanta per sisi: `apps/web/src/lib/reason-min.ts` dan `edge/spbe_edge/text.py` `REASON_MIN`; migrasi 0020 melonggarkan `ck_documents_gate_reason` (downgrade: cek 10 dipasang lagi sebagai NOT VALID, baris pendek tetap). Dokumen tetap menolak satu huruf diulang ("aa"); cloud (bpt) ikut 2.
- Foto BAST boleh lebih dari 1 (Abel 2026-12-17): satu foto per halaman, paling banyak 10 (total di bawah 9 MB, batas body proxy 10 MB), tiap foto bisa dihapus sebelum Simpan; `POST /api/sop/visits/{id}/bast` menerima `photos_jpeg` (array, tiap foto dicek JPEG + 2 MB seperti dulu); migrasi 0019 mengganti `visits.bast_photo` jadi `bast_photos text[]` (foto lama ikut pindah; downgrade menyimpan foto pertama). Tanpa foto tetap form manual. Tidak dikirim ke cloud.
- Docs: FLOW-GATE.md, SPEC-EDGE.md (daftar saklar, §4.2, §4.5, daftar API lane), SPEC-DATA.md (`gate_settings`), STATUS.md, ARCHITECTURE.md, TODO.md (T-76, T-73, T-47), README.md, diagram `docs/img/gate-keluar.drawio.svg`; alasan 2 huruf: STATUS.md, SPEC-DATA.md, SPEC-SYNC-BPT.md, OPEN_QUESTIONS.md; foto BAST banyak: FLOW-GATE.md, SPEC-DATA.md (`visits`), DEVELOPMENT.md (`PhotoCapture`).

**2. Tests**

| Check                                                                     | Result                                                                                                                                                   |
| ------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `uv run pytest` (edge)                                                    | pass: 724 passed, 11 skipped (sesudah suara SOP lebih awal)                                                                                              |
| `uv run mypy .` (edge)                                                    | pass                                                                                                                                                     |
| `uv run ruff check .`                                                     | pass                                                                                                                                                     |
| `pnpm run typecheck`, `pnpm run lint`                                     | pass                                                                                                                                                     |
| `make test-web-db`                                                        | pass: 146 (termasuk urutan Terlama di logbook)                                                                                                           |
| `playwright test logbook dokumen-gate --workers=1` (E2E_DB=1)             | pass: 3 (urutan Logbook, garis kolom Alasan sama dengan kolom Nomor)                                                                                     |
| `pnpm exec vitest run`                                                    | 466 pass, 1 fail `packages/core/src/http/ssrf.test.ts` (DNS jaringan lokal; `packages/core` tidak disentuh)                                              |
| `playwright test tablet setelan-gate dokumen-gate --workers=1` (E2E_DB=1) | pass: 8 (termasuk tes baru lajur keluar tanpa plat); paralel: `setelan-gate` kadang gagal karena desktop dan mobile mengubah saklar yang sama di satu DB |
| `playwright test --workers=1` (E2E_DB=1, semua spec, sesudah gabung)      | pass: 59                                                                                                                                                 |

**3. Needed from you**

- [ ] Tes di gate asli: keluar dengan tag saja, dan tanpa tag (plat diketik, izinkan dengan alasan).
- [ ] Tes suara di tablet (alur SOP): centang APD langsung "APD lengkap"; Manager konfirmasi fasilitas langsung "Fasilitas bongkar siap"; Buka palang tidak mengulang keduanya.

**4. Next**

- Pasang di pc-spbe-01 setelah disetujui.

**Decisions**

- Abel 2026-12-17: gate keluar cukup RFID secara bawaan; cek plat di gate keluar jadi saklar, mati bawaan.

## 2026-12-17 · edge+web · Perbaikan alur SOP dari uji tablet (branch fix/sop-tablet-uji)

**1. Result**

- PIN atasan salah dijawab 403 `WRONG_PIN` (dulu 401, yang dibaca tablet sebagai sesi habis lalu logout); batas salah PIN tetap.
- Baris APD dan Fasilitas siap langsung tercentang tiap aksi (edge membaca ulang saklar fasilitas tiap langkah sebelum palang).
- Kode petugas boleh diketik sendiri saat tambah (kosong: otomatis), unik (409 `STAFF_CODE_TAKEN`).
- Isian kode atasan: tombol nama petugas per peran + cari (`GET /api/sop/staff?role=`); tombol Selesai demo bila lajur tanpa sensor loop (`loop_sensor`).
- `Notice`: gagal dan sukses jadi satu modal di tengah, latar blur; gagal sampai ditutup, sukses tertutup sendiri 3 detik. Dialog SOP, BAST dan bon di `FormDialog`/`InfoDialog`; form BAST terbuka sendiri sekali per kunjungan; foto BAST Ulangi / Pakai foto ini (`PhotoCapture`).
- Tombol Sekarang di semua isian tanggal (`DateInput`, `DateTimeInput` baru); panah dropdown berjarak sama dengan kiri; menu samping terbuka mengunci gulir halaman; tidak ada halaman yang bisa digeser ke samping.
- Docs: FLOW-GATE.md, SPEC-EDGE.md, DEVELOPMENT.md, STATUS.md.

**2. Tests**

| Check                              | Result                                                                             |
| ---------------------------------- | ---------------------------------------------------------------------------------- |
| `make lint typecheck`              | pass                                                                               |
| `make test`                        | 463 pass, 1 fail: ssrf.test.ts (gagal juga di origin/dev, jaringan Mac ini)        |
| `make test-web-db`                 | pass: 145                                                                          |
| `make test-edge`                   | pass: 709                                                                          |
| `make e2e`                         | 57 pass, 1 fail: swipe.spec.ts (gagal 1 dari 5 juga di origin/dev)                 |
| Screenshot tablet 533x837, 893x477 | dialog atasan, PIN salah (tetap login), BAST otomatis, foto, bon, menu: overflow 0 |

**3. Needed from you**

- [ ] Tes di tablet asli: PIN atasan benar dan salah, centang APD/Fasilitas, BAST otomatis, foto, tombol Sekarang, Selesai.

**4. Next**

- Pasang di pc-spbe-01 setelah disetujui.

## 2026-12-17 · edge+web · Suara APD lengkap dan fasilitas siap (branch feat/suara-apd-fasilitas)

**1. Result**

- Dua klip baru, `apd_lengkap` dan `fasilitas_bongkar_siap` (wav di `edge/spbe_edge/assets/suara/`), dua saklar `voice_apd` dan `voice_facility` (nyala bawaan) di Setelan Gate.
- `apd_lengkap`: checklist lajur IN disimpan dengan APD benar (juga bila segel gagal; APD salah: diam). `fasilitas_bongkar_siap`: skid tank dengan `facility_check`, saat checklist lolos dan fasilitas siap, atau saat Manager menandai siap selagi `FACILITY_WAIT`; urutan `apd_lengkap`, `fasilitas_bongkar_siap`, `gerbang_terbuka`. Sekali per attempt; izinkan dari wait tidak bersuara.
- Tombol "Tes suara" di panel Keluaran suara (Setelan Gate): klip dari dropdown diputar di tablet, speaker gate (`POST /speaker/test`) atau keduanya.
- Migrasi 0017 (bukan 0016: nomor itu sudah dipakai alur SOP): melebarkan `ck_gate_settings_key` dan mengisi dua saklar hidup; downgrade menghapus dua baris itu dan memulihkan constraint 0016.
- Batas klip basi di antrean (tablet dan speaker gate) naik dari 15 s ke 20 s: satu truk kini bisa sampai 8 klip.
- Docs: SPEC-EDGE.md (§4.5, daftar saklar), SPEC-DATA.md (`gate_settings`), FLOW-GATE.md, STATUS.md, DEVELOPMENT.md, TODO.md (T-73), deploy/pc-spbe/README.md, skill `setup-pc-spbe`, spec desain suara gate.

**2. Tests**

| Check                                 | Result                                                                   |
| ------------------------------------- | ------------------------------------------------------------------------ |
| `make -k check` (Node 26.12.1)        | pass: 463 tests                                                          |
| `make test-edge` (ruff, mypy, pytest) | pass: 721 passed, 2 skipped                                              |
| `make test-web-db`                    | pass: 142 passed                                                         |
| `make e2e`                            | 56 passed, 2 flaky (setelan-gate, swipe), lulus 8/8 dengan `--workers=1` |
| Simulasi browser (speaker sim)        | pass                                                                     |

**3. Needed from you**

- [ ] Dengar kedua klip lewat tombol "Tes suara" di tablet dan speaker USB pc-spbe-01 (T-73).

**4. Next**

- Pasang di pc-spbe-01 (migrasi 0017) lalu tes T-73.

**Decisions**

- Migrasi bernomor 0017, karena 0016 sudah milik alur SOP.
- `apd_lengkap` disuarakan juga saat segel gagal: itu hasil APD sendiri, dan layar menunjukkan penolakannya.

## 2026-12-17 · edge+web · Alur gate SOP-OPS-002 (branch feat/alur-sop)

**1. Result**

- Migrasi 0016: role Kepala Regu (KR) dan Petugas Administrasi (PA), Supervisor tampil "Manager SPBE", `users.extra_roles`, 5 saklar SOP + `facility_ready`, kendaraan/flow `OWNER`, kolom SOP di `visits`, tabel `nonconformities`.
- Edge: HOLD hanya dijawab Manager (`manager_hold`), `FACILITY_WAIT`, `CREW_SUBSTITUTE`, keluar SOP (BAST / verifikasi, hitung, GI), checklist di snapshot, basis palang, bon 80 mm ESC/POS ke printer USB.
- Web: `/api/sop/*` dengan kode + PIN per aksi, checklist di tablet, dialog PIN Manager, BAST foto/manual, bon, saklar di Setelan Gate, peran tambahan di Petugas.
- Docs: FLOW-GATE.md, SPEC-EDGE.md §4.6, SPEC-DATA.md, DEVELOPMENT.md, STATUS.md, TODO.md (T-74), OPEN_QUESTIONS.md (#24-#26).

**2. Tests**

| Check                       | Result                                                                    |
| --------------------------- | ------------------------------------------------------------------------- |
| edge `uv run pytest -q`     | pass: 708                                                                 |
| `make test-web-db`          | pass: 141                                                                 |
| `make e2e`                  | 56 passed, 2 failed: swipe (flaky, lulus di run sebelumnya, tidak diubah) |
| `make check` (minus `test`) | pass; `make test`: 1 fail di packages/core ssrf.test.ts (tidak diubah)    |

**3. Needed from you**

- [ ] T-74: tes di tablet dengan saklar SOP nyala, printer bon USB.

**4. Next**

- Kirim field SOP ke cloud setelah bpt + agen-lokasi siap (OQ #24).

## 2026-12-16 · e2e · Edge palsu untuk e2e, spec dokumen-gate (PR #54)

**1. Result**

- `e2e/fake-agent.ts` juga menjadi layanan proses edge (`EDGE_PROCESS_URL`): menjawab cek plat, jalur `/api/*` lain 502 `PROCESS_DOWN`. Sebelumnya spec yang membuat kendaraan lulus di lokal hanya karena edge dev menyala, dan gagal di CI.
- `e2e/dokumen-gate.spec.ts` (desktop saja): nomor LO tak dikenal, dokumen manual dengan alasan, palang buka, baris di Dokumen. Menyalakan `doc_check` di awal dan mematikannya lagi; `setelan-gate` mobile memakai `live_gate` supaya tidak berebut saklar.
- `e2e/hak-akses.spec.ts` lewat Peran & Akses, tab Hak Akses, dan Select aplikasi.
- Docs: CLAUDE.md, DEVELOPMENT.md, STATUS.md.

**2. Tests**

| Check             | Result   |
| ----------------- | -------- |
| `make e2e` 3 kali | pass: 51 |
| CI PR #54         | pass     |

## 2026-12-16 · edge+web · Suara gate (PR #85, branch feat/suara-gate)

**1. Result**

- Klip Indonesia saat RFID, plat, dokumen, Face ID lolos atau gagal, dan palang terbuka/tertutup: edge mengisi snapshot `voice` (plus `voice_epoch`, `audio_output`); tablet memutar lewat `apps/web/src/lib/voice-player.ts` (tombol "Aktifkan suara" bila browser menolak), mini PC lewat `edge/spbe_edge/devices/speaker.py` (`speaker` di config edge, bawaan mati).
- Migrasi 0015: saklar `voice_*` (nyala bawaan) dan tabel `audio_output`; /api/audio-output; Setelan Gate grup Suara dan Keluaran suara. Installer: `alsa-utils`, grup audio.
- Docs: SPEC-EDGE.md, SPEC-DATA.md, FLOW-GATE.md, STATUS.md, DEVELOPMENT.md, README.md, TODO.md, deploy/pc-spbe/README.md, setup-pc-spbe skill, .claude/README.md.

**2. Tests**

| Check                          | Result                                          |
| ------------------------------ | ----------------------------------------------- |
| `make check` (Node 26.12.1)    | pass                                            |
| `make test-edge`               | pass: 678 passed, 11 skipped                    |
| `make test-web-db`, `make e2e` | pass: 134; 56 (swipe flaky, lulus saat diulang) |
| Simulasi browser, 11 skenario  | pass                                            |

**3. Needed from you**

- [ ] T-73: tes suara di tablet asli dan speaker USB di pc-spbe-01.

**4. Next**

- Klip lewat Azure Speech resmi sebelum rollout (lisensi edge-tts belum jelas).

## 2026-12-16 · edge+web · Tag truk yang masih di dalam: tampil dan bisa dibatalkan (PR #83, #84)

**1. Result**

- Lajur IN: tag kendaraan dengan kunjungan IN_SITE tetap tidak memulai lintasan, tapi snapshot membawa `inside {visit_id, plate, gate_in_at}` 30 detik dan tablet menampilkannya (`apps/web/src/app/gate/_parts/inside-box.tsx`).
- `POST /api/lanes/{lane}/cancel-visit {visit_id, reason}`: kunjungan CANCELLED + flag CANCELLED_AT_GATE, `gate_events` OVERRIDE `cancel_visit`; visit_id harus yang sedang tampil (409 bila tag lain terbaca di antaranya). Dokumen tidak diturunkan (kontrak 4.8).
- Docs: SPEC-EDGE.md, SPEC-DATA.md, STATUS.md, FLOW-GATE.md, PROGRESS.md.

**2. Tests**

| Check                                      | Result                                                        |
| ------------------------------------------ | ------------------------------------------------------------- |
| `cd edge && uv run pytest -q`              | pass: 650 passed, 11 skipped (PR #83)                         |
| `uv run pytest -q tests/test_api_lanes.py` | pass: 32 passed (PR #84)                                      |
| `pnpm run typecheck`, `make web-build`     | pass                                                          |
| `pnpm exec vitest run`                     | 1 fail: `packages/core` ssrf.test.ts, sama di dev (DNS lokal) |

**3. Needed from you**

- [ ] Tes di tablet: tag truk yang masih di dalam, Batalkan kunjungan, tag lagi.

**4. Next**

- Tampilkan kunjungan yang masih di dalam di halaman Proses dengan tombol yang sama.

## 2026-12-16 · web · Tombol "Tarik sekarang" dan daftar Dokumen refresh sendiri (branch feat/tarik-sekarang)

**1. Result**

- Halaman Dokumen: tombol "Tarik sekarang" di samping "Data dokumen terakhir diperbarui": agen-lokasi menarik SPA/LO dari cloud saat itu juga (dulu tunggu putaran berikutnya, sampai 60 detik).
- Daftar Dokumen dan jam tarik terakhir dibaca ulang sendiri tiap 5 detik (baca lokal saja, cloud tidak ditanya); dulu cuma saat halaman dibuka.
- Route `POST /api/documents/pull`, cukup fitur `dokumen` VIEW (field baru `refresh` di `apps/web/src/lib/features.ts`). Butuh agen-lokasi dengan `POST /v1/agent/dokumen/tarik`; agen lama menjawab 404, tampil sebagai `AGEN_DOWN`.
- Docs: ARCHITECTURE.md (downlink dokumen), SPEC-EDGE.md (route), PROGRESS.md.

**2. Tests**

| Check                  | Result                                                                                                                      |
| ---------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| `pnpm lint`            | pass                                                                                                                        |
| `pnpm typecheck`       | pass                                                                                                                        |
| `pnpm exec vitest run` | 439 pass, 1 fail: `packages/core/src/http/ssrf.test.ts` rebind ke loopback, gagal juga tanpa perubahan ini (lingkungan Mac) |
| Tablet di PC SPBE      | belum dites                                                                                                                 |

**3. Needed from you**

- [ ] Tes di tablet setelah PC SPBE di-update (spbe-gate + agen-lokasi).

**4. Next**

- Update pc-spbe-01 dengan installer baru.

## 2026-12-16 · web · Buka aplikasi dan masuk langsung ke Gate (branch feat/mulai-di-gate)

**1. Result**

- Alamat /mulai (tanpa halaman): proxy mengalihkan ke Gate (/gate-langsung), Gate demo (/gate) selama saklar `live_gate` mati, atau Face ID (/) bila role tanpa gate (`startPage`).
- Login tanpa `next` dan `start_url` PWA ke /mulai; / dan /mulai tanpa sesi ke /login tanpa `next` (dulu /login?next=%2F, jadi masuk kembali ke Face ID).
- Docs: SPEC-EDGE.md (Auth), STATUS.md.

**2. Tests**

| Check                                                                                             | Result   |
| ------------------------------------------------------------------------------------------------- | -------- |
| `vitest run apps/web/src/server/access.test.ts`                                                   | pass: 17 |
| `vitest --config vitest.int.config.ts apps/web/src/server/auth-gate.int.test.ts` (Postgres lokal) | pass: 4  |
| `pnpm typecheck`, `eslint`                                                                        | pass     |

**3. Needed from you**

- [ ] Di tablet: buka ulang aplikasi terpasang (PWA). Chrome memperbarui `start_url` sendiri setelah beberapa waktu; kalau masih ke Face ID, pasang ulang aplikasinya.

**4. Next**

- Pasang di pc-spbe-01 bersama perbaikan installer berikutnya.

## 2026-12-16 · web, edge · Palang 1 / Palang 2, satu baris per portal (branch feat/palang-1-2)

**1. Result**

- Label kiri/kanan jadi Palang 1 / Palang 2 di mana pun orang membacanya (kiri truk masuk = kanan truk keluar): tab Palang "Palang 1 naik/turun, Palang 2 naik/turun", Setelan Gate "Dua-duanya / Palang 1 saja / Palang 2 saja". Nilai tersimpan tetap `both`/`left`/`right`.
- Tab Palang: lajur dengan modul dan relay naik/turun sama (IN-1, OUT-1) tampil satu baris "Gate 1 (masuk & keluar)"; tombolnya memakai lajur pertama (`portals`, `portalNumber` di `apps/web/src/lib/barrier.ts`).
- `io_check --which 1|2|keduanya`; `kiri`/`kanan` tetap diterima.
- Docs: SPEC-EDGE.md, FLOW-GATE.md, STATUS.md, deploy/pc-spbe/README.md, edge/config.example.yaml.

**2. Tests**

| Check                                                                                 | Result                                                                                                          |
| ------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| `.venv/bin/python -m pytest -q tests/test_io_esp32.py tests/test_io_modbus.py` (edge) | pass: 16                                                                                                        |
| `pnpm typecheck`, `eslint` pada berkas yang berubah                                   | pass                                                                                                            |
| `pnpm test`                                                                           | 432 pass, 1 gagal: `packages/core/src/http/ssrf.test.ts` (DNS rebinding, jaringan lokal; berkas tidak disentuh) |

**3. Needed from you**

- [ ] Pasang installer baru di pc-spbe-01, lalu cek tab Palang dan Setelan Gate di tablet.

**4. Next**

- Tes tombol fisik Palang 1/2 naik dan turun.

## 2026-12-16 · edge · Palang turun: relay naik dan turun, dua portal bersama IN dan OUT (branch feat/palang-turun)

**1. Result**

- Config `io.close_coils` ([kiri, kanan], relay turun): sepanjang `barrier_coils`, beda semua. IN dan OUT boleh berbagi portal hanya bila `(module, barrier_coils, close_coils)` persis sama; relay lain yang dipakai dua lajur tetap ditolak.
- `LaneIo.close(which)` mem-pulse relay turun pilihan; lajur tanpa loop (relay USB/ESP32) tidak lagi menolak `close` dengan `IO_UNREACHABLE` (bug). Tanpa `close_coils`: tetap `set_coil` off.
- Kendaraan yang dibukakan palang lalu lewat (state PASSING) menurunkan palang (barrier/cmd `close`, reason `LEFT`); mundur sebelum palang dibuka tidak menurunkan apa pun.
- `POST /io/barriers/{lane}/close?which=` (409 `NO_CLOSE_RELAY` bila lajur tanpa relay turun); `io_check --close LAJUR`; ringkasan `deploy/pc-spbe/pasang.sh` menulis `relay naik 1+3, turun 2+4`.
- Docs: SPEC-EDGE.md, FLOW-GATE.md, STATUS.md, DEVELOPMENT.md, deploy/pc-spbe/README.md, edge/config.example.yaml.

**2. Tests**

| Check                               | Result                         |
| ----------------------------------- | ------------------------------ |
| `cd edge && uv run pytest -q`       | pass: 623                      |
| `uv run mypy`                       | pass                           |
| `uv run ruff check`, `ruff format`  | pass                           |
| `make check-docs`, `check-comments` | pass                           |
| Relay ESP32 asli di gate            | belum dites: butuh papan Vicki |

**3. Needed from you**

- [ ] Web: regex fitur `palang` di `apps/web/src/lib/features.ts` ikut `close`, lalu tombol turun di tab Palang.
- [ ] Tes di PC SPBE dengan papan ESP32 Vicki: `io_check --open IN-1` lalu `--close IN-1`.

**4. Next**

- Config PC: kedua lajur `barrier_coils: [1, 3]`, `close_coils: [2, 4]`.

## 2026-12-16 · deploy · PC SPBE: jaringan tahan ganti modem, kunci dari orang iseng, pencari alat (branch feat/kunci-pc-spbe, T-69)

**1. Result**

- `deploy/pc-spbe/jaringan.sh` (installer): 10.43.0.1 for the devices on the LAN port beside the modem's DHCP (networkd drop-in), the tablet hotspot `SPBE-GATE-<kode>` 10.42.0.1 (hostapd, `ap_isolate`, DHCP + NAT, `spbe-hotspot-fw` keeps the tablet off the client's and the devices' networks). Topology: modem -> one cable -> switch with the PC and all devices; nothing to set in the modem.
- `deploy/pc-spbe/kunci.sh` (installer): ufw by address (gate 8443/8009 from the hotspot only, SSH `limit`), strict `rp_filter`, SSH root off and passwords off once a key exists, power key and Ctrl+Alt+Del ignored, GRUB password with unrestricted normal entries and no recovery entries.
- `deploy/pc-spbe/tls.sh` always names 10.42.0.1; `spbe-web` listens on 127.0.0.1 only; `deploy/pc-spbe/cek.sh` checks device network, hotspot, firewall, SSH, GRUB, and with a hotspot only 10.42.0.1 in the certificate.
- Edge device finder (`edge/spbe_edge/devices/finder.py`): learns each RFID reader's, plate camera's and Modbus module's MAC; one unreachable for 30 s is looked for by MAC on the PC's networks (UDP sweep, one a minute) and followed (DB host, or an override for config.yaml's modules). Two real-Linux bugs fixed after the VM test: `ip -j -4` drops `link_type`, one socket's buffer filled after a few hundred silent addresses.
- Docs: deploy/pc-spbe/README.md ("Network", "Locked down"), docs/SPEC-EDGE.md (pencari perangkat), skill setup-pc-spbe, TODO T-69.

**2. Tests**

| Check                                                                              | Result                                                                                                                                                             |
| ---------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `shellcheck deploy/pc-spbe/*.sh`                                                   | pass                                                                                                                                                               |
| `make test-edge`                                                                   | pass: 566 passed, 11 skipped                                                                                                                                       |
| VM pc-spbe-paket with a virtual Wi-Fi (`mac80211_hwsim`), a fake tablet in a netns | pass: DHCP 10.42.0.195, gate https 307, CA page 200, internet and DNS, 8010 / client LAN / devices refused, no tablet packet out of the LAN port, LAN refused 8443 |
| VM reboot                                                                          | pass: firewall, rp_filter, device address, hotspot, GRUB boot unattended                                                                                           |
| Finder on the VM's real network                                                    | pass: learnt the tablet's MAC, found it after it moved .195 -> .90                                                                                                 |
| Spoofed 10.42.x from the client LAN                                                | not tested: no second host on the VM's LAN; `rp_filter` 1 checked on every card                                                                                    |
| Real mini PC (pc-spbe-01)                                                          | not tested                                                                                                                                                         |

**3. Needed from you**

- [ ] Before installing on pc-spbe-01: add the office Windows laptop's SSH key, and wait for PR #66 (esp32_http, two barriers): this branch alone does not know `esp32_http`.
- [ ] At the office: set cameras and readers to 10.43.0.x without gateway and change their admin passwords.

**4. Next**

- BIOS password + USB boot off, LUKS with TPM: per-PC steps in the install template.
- esp32_http relay into the finder once PR #66 is merged.

## 2026-12-16 · web · Gestur geser: kembali dan maju di riwayat (branch feat/gestur-geser)

**1. Result**

- Geser satu jari kiri ke kanan = kembali, kanan ke kiri = maju (hanya kalau sebelumnya kembali); panah kecil menunjukkan arah.
- Tidak jalan dari field, canvas (tanda tangan), video, kamera (`Viewer`, `data-no-swipe`), tabel yang bisa digeser, saat dialog/popover/drawer terbuka, atau dari 24 px tepi layar (gestur back Android).
- Tidak pernah keluar dari app (Navigation API canGoBack/canGoForward).
- Docs: DEVELOPMENT.md (Web), STATUS.md.

**2. Tests**

| Check                                                    | Result                                                                                       |
| -------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| `pnpm exec vitest run apps/web/src/lib/swipe.test.ts`    | pass: 6 tests                                                                                |
| `make check`                                             | fail: hanya `packages/core/src/http/ssrf.test.ts` "rebinds to loopback" (sudah gagal di dev) |
| `E2E_WEB_PORT=3141 pnpm exec playwright test` (tanpa DB) | pass: 26 tests, termasuk `e2e/swipe.spec.ts`                                                 |
| Geser di tablet Tab A11 asli                             | belum dites                                                                                  |

**3. Needs from you**

- [ ] Coba geser di tablet (PWA terpasang), termasuk di halaman Gate dan form tanda tangan.

**4. Next**

- Kalau nanti ada form panjang, tambah penjaga "perubahan belum disimpan" dan hormati di gestur.

## 2026-12-16 · edge+web · Pesan gangguan perangkat tanpa teks teknis (branch feat/pesan-galat-perangkat)

**1. Result**

- Edge: `edge/spbe_edge/devices/fault.py` memetakan exception perangkat ke kode `DISCONNECTED|UNREACHABLE|TIMEOUT|FAILED`; reader RFID (GET /rfid/readers, field `error`) dan `RELAY_FAILED` (`fault`) mengirim kode itu, bukan teks exception; teks asli hanya di log edge.
- Web: `apps/web/src/lib/device-fault.ts` + useReasonText().fault jadi satu peta kode ke teks (`faults` di messages): "RFID terputus", "Palang tidak merespons. Coba lagi."; kode tak dikenal jadi "... terganggu".
- Teks teknis diganti: `PROCESS_DOWN`/`unreachable` "Server tidak terhubung. Coba lagi.", `unknown` "Terjadi gangguan. Coba lagi.", `CAMERA_NEEDS_HTTPS`, `NO_ANPR_MODELS`, `TEMPLATE_KEY_MISMATCH`, `NO_LANE` tanpa URL, nama env atau perintah.
- Docs: SPEC-EDGE (GET /rfid/readers, POST /io/barriers/{lane}/open), OPEN_QUESTIONS #19.

**2. Tests**

| Check                                                                                | Result                                                                                 |
| ------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------- |
| `make test-edge`                                                                     | pass: 600 passed, 11 skipped                                                           |
| `make check`                                                                         | fail: 416/417, hanya `packages/core/src/http/ssrf.test.ts` rebind (sudah gagal di dev) |
| `make dup-check check-docs check-comments check-workflows check-env-example ai-lint` | pass                                                                                   |
| Cabut reader RFID / relay palang sungguhan                                           | belum dites: tidak ada perangkat di mesin ini                                          |

**3. Needed from you**

- [ ] Cabut kabel reader RFID dan relay palang di PC SPBE, pastikan tablet menampilkan teks baru.

**4. Next**

- Putuskan OPEN_QUESTIONS #19 (`giveId`, `AGEN_DOWN` masih "tim nexio").

## 2026-12-16 · web, edge · Detail dokumen dalam modal, modal seragam (branch feat/detail-dokumen-modal)

**1. Result**

- Daftar dokumen ringkas (Jenis, Nomor, Perusahaan, Kendaraan, Jumlah, Status); klik baris membuka detail semua kolom dengan Riwayat, Batalkan, Ubah. Menu ⋯ tetap (ditambah "Lihat detail").
- Sorotan biru terbelah saat baris disentuh hilang: hover hanya untuk mouse, baris yang ditekan berwarna sesaat (kartu utuh di layar sempit).
- Semua modal: kepala judul + X (`DialogHead`), `InfoDialog` untuk detail/riwayat, kosong = `DialogEmpty`, satu tombol tidak melebar penuh, isi panjang bergulir.
- Riwayat: "Jumlah: 0" tampil "Tanpa jumlah"; checklist truk agen tidak menanyakan jumlah tabung untuk LO tanpa jumlah (edge `cargo_asked`).
- Docs: STATUS.md, FLOW-GATE.md, SPEC-DATA.md.

**2. Tests**

| Check              | Result                                                      |
| ------------------ | ----------------------------------------------------------- |
| `make check`       | fail: 1, tes ssrf rebind (sudah gagal di dev), sisanya pass |
| `make test-web-db` | pass: 128                                                   |
| `make test-edge`   | pass: 587                                                   |
| `make e2e`         | pass: 53                                                    |

**3. Needed from you**

- Coba di tablet: sentuh baris dokumen, modal detail, Riwayat.

**4. Next**

- Nothing.

## 2026-12-16 · edge, web · Dokumen SPA/LO tanpa jumlah (branch feat/dokumen-tanpa-jumlah)

**1. Result**

- qty 0 pada dokumen = "tanpa jumlah": tarikan cloud tetap diterima, lajur OUT tidak memberi `QTY_MISMATCH`, GR/GI tanpa `qty_document`/`variance`, skid tank tanpa angka tidak membuat GR 0 kg.
- Web: tampil "Tanpa jumlah" (detail gate, daftar dokumen), label checklist/keluar tanpa angka LO/SPA; form buat/ubah dokumen boleh kosong (disimpan 0).
- Docs: SPEC-DATA, SPEC-EDGE §4.2, SPEC-SYNC-BPT.

**2. Tests**

| Check                  | Result                                           |
| ---------------------- | ------------------------------------------------ |
| `make test-edge`       | pass: 574 passed, 11 skipped                     |
| `make test-web-db`     | pass: 128                                        |
| `make test`            | fail: 1, tes ssrf rebind (tidak disentuh, lokal) |
| `make web-build`, lint | pass                                             |

**3. Needed from you**

- Nothing.

**4. Next**

- Cloud bpt menerima qty 0 di spbe.kirim sebelum dokumen tanpa jumlah dibuat di gate.

## 2026-12-16 · edge+web · Palang ganda: dua palang per lajur, dibuka per jenis kendaraan (branch feat/palang-ganda)

**1. Result**

- Config lajur `io.barrier_coils: [kiri, kanan]` (1 atau 2 relay; `barrier_coil` lama tetap diterima); satu relay tidak boleh dipakai dua lajur.
- Tabel `barrier_rules` (migrasi 0014): per jenis kendaraan Keduanya / Kiri saja / Kanan saja, diatur di Developer > Setelan Gate (API GET/PUT /api/barrier-rules, audit `BARRIER_RULES`). Belum diatur, jenis tidak dikenal atau aturan gagal dibaca: keduanya.
- Edge: field `which` di BarrierCmd, controller memilih dari aturan saat palang dibuka (IN dan OUT), `LaneIo` memulse relay terpilih bersamaan.
- Tab Palang: Buka kiri / Buka kanan / Buka keduanya (`?which=`), 409 `NO_SUCH_BARRIER`; `io_check --open LAJUR --which kiri|kanan|keduanya`.
- Docs: STATUS.md, SPEC-EDGE.md, SPEC-DATA.md, FLOW-GATE.md, deploy/pc-spbe/README.md.

**2. Tests**

| Check                                        | Result           |
| -------------------------------------------- | ---------------- |
| `uv run pytest -q` (edge)                    | pass: 599 passed |
| `uv run mypy`, `uv run ruff check`           | pass             |
| `pnpm run lint`, typecheck, prettier         | pass             |
| `make test-web-db`                           | pass: 128 tests  |
| Dua palang asli di PC SPBE, layar di browser | belum dites      |

**3. Needs from you**

- [ ] Pasang di pc-spbe-01, isi `barrier_coils`, tes per jenis kendaraan.

**4. Next**

- Tes lintasan OUT dengan dua palang (controller teruji di lajur IN).

## 2026-12-16 · edge · Driver relay USB HID dan ESP32 WiFi untuk palang (branch feat/io-usb-hid)

**1. Result**

- `driver: usb_hid` (`edge/spbe_edge/devices/io_usb.py`): papan relay USB HID 16c0:05df (Vicki) membuka palang dengan pulse `barrier_pulse_ms` (500 ms) lewat Linux hidraw; channel dari 1; tanpa input, jadi loop tetap datang/lewat dari tablet.
- `driver: esp32_http` (`edge/spbe_edge/devices/io_esp32.py`): papan relay ESP32 Vicki lewat WiFi, `POST /cmd` form `c=pulse <relay> <ms>` (ESP32 sendiri yang mematikan relay), kunci opsional di header `X-Key` dari env var `key_env`, status ditanya tiap 5 s; tab Palang menampilkan relay 1-4.
- `LaneIo(watch_loop=False)` untuk lajur di usb_hid dan esp32_http; GET /api/health dan `io_check --open` ikut usb_hid dan esp32_http.
- `deploy/pc-spbe/install.sh` menulis udev rule 70-spbe-relay-usb.rules supaya `spbegate` boleh memakai relay.
- Developer > Perangkat, tab Palang (fitur `palang`, Developer saja): relay tiap lajur, statusnya, dan tombol Buka palang (pulse 500 ms tanpa cek truk; `GET /api/io/barriers`, `POST /api/io/barriers/{lane}/open`, dicatat di log edge dengan id petugas).
- Docs: deploy/pc-spbe/README.md, SPEC-EDGE.md, STATUS.md, DEVELOPMENT.md, TASKS.md, TODO.md, config.example.yaml.

**2. Tests**

| Check                                                | Result                                                                      |
| ---------------------------------------------------- | --------------------------------------------------------------------------- |
| `uv run pytest -q` (edge)                            | pass: 472 passed, 11 skipped                                                |
| `uv run mypy`, `uv run ruff check`                   | pass                                                                        |
| `pnpm run lint`, `pnpm --dir apps/web run typecheck` | pass                                                                        |
| `pnpm exec vitest run`                               | 396 pass, 1 gagal: ssrf.test.ts (DNS lokal, gagal juga tanpa perubahan ini) |
| Tab Palang di browser, papan relay asli di PC SPBE   | belum dites                                                                 |

**3. Needs from you**

- [ ] Colok relay ke PC SPBE, isi config, jalankan `io_check --open IN-1`.
- [ ] Vicki: upload perintah pulse, tambah API key (header `X-Key`), kunci IP ESP32.

**4. Next**

- Pilihan "Relay USB" di menu `deploy/pc-spbe/pasang.sh` kalau relay ini dipakai di lapangan.

## 2026-12-16 · web · Baris kamera Gate, kartu driver cocok, dropdown kosong (PR #63, #64, T-67)

**1. Result**

- Gate: preview kamera plat, foto plat dan foto wajah dalam satu baris; setelah wajah cocok dan 3 detik, kamera wajah diganti kartu "Face ID driver cocok" dengan `Nama [KODE]` (pesan gate crewLine).
- T-67 selesai: perusahaan kosong di form Kendaraan dan Daftar wajah menawarkan "Buat baru" (modal, jenis terisi, `CompanySelect`); Dokumen dan Tag RFID yang kosong memberi tautan ke halamannya (`EmptyHint`); `FormDialog` tidak lagi meneruskan submit ke form luar.
- Docs: TODO T-67, STATUS, DEVELOPMENT, FLOW-GATE, PROGRESS.

**2. Tests**

| Cek                                                                                                      | Hasil          |
| -------------------------------------------------------------------------------------------------------- | -------------- |
| `pnpm lint`, `pnpm --filter web typecheck`, vitest web                                                   | pass: 228 test |
| CI e2e (tes baru di `e2e/kendaraan.spec.ts`: perusahaan dibuat di modal, form kendaraan tidak tersubmit) | pass           |

**3. Needed from you**

- Tes di tablet: install bundel dev 6ea07ae di mini PC.

**4. Next**

- T-68 Reset mencatat petugas.

## 2026-12-16 · web · SPA/LO dari cloud: nomor diketik di gate, dokumen manual dengan alasan (branch feat/dokumen-cloud, T-54)

**1. Result**

- Gate: gate keeper mengetik jenis dan nomor SPA/LO lalu Periksa; DOC_MULTIPLE dihapus; setiap HOLD DOC\_\* punya teks id/en, tidak pernah kode mentah (`apps/web/src/i18n/raw-codes.test.ts` menjaga ini).
- DOC_NOT_FOUND menawarkan "Buat dokumen manual": nomor terisi, alasan minimal 10 karakter; dicek ke cloud (agen `cekDokumen`, 3,5 detik); nomor yang hidup di SPBE lain ditolak (DOCUMENT_TAKEN_CLOUD), saat offline disimpan dengan catatan belum dicek.
- Dokumen: kolom Sumber, Dibuat oleh, Alasan, Status cek, pill Bentrok, baris "Data dokumen terakhir diperbarui HH:MM", aksi Ubah/Batalkan dan panel Riwayat (`document_edits`). Tanggal dihitung dalam zona waktu SPBE (kolom timezone di tabel sites), bukan WIB tetap.
- Ubah boleh untuk dokumen Terbuka dari cloud maupun gate. Batalkan hanya dokumen buatan gate (dokumen cloud: DOCUMENT_CLOUD_CANCEL) dan wajib alasan yang jelas; alasannya ikut ke cloud seperti ubah (`edit_reason`, riwayat Status: Terbuka menjadi Dibatalkan).
- Hak Akses: centang per aksi (Buat manual, Ubah, Batalkan) di dalam fitur Dokumen (`role_actions`); path aksi ditolak tanpa centang. Bawaan: Petugas Gate dapat Dokumen VIEW + Buat manual, Supervisor ketiganya; level yang sudah diatur Developer tidak diubah.
- Outbox membawa `edited_by_name`, `edit_reason`, `edited_at` (kontrak-spbe-v1 bagian 4), dan `edit_id` (id baris riwayat edit/batal di gerbang; cloud menamai riwayatnya dengan id itu, jadi tarikan balik tidak menggandakan Riwayat). Tulisan lain (palang IN_USE/CONSUMED, tarikan) mengosongkan `edited_id`. Nama petugas ikut naik, jadi nama petugas, nomor dan alasan dokumen ikut aturan cloud persis (`teks-tidak-aman`): tolak `<`, `>`, karakter kontrol, U+2028, U+2029 dan surrogate tunggal; kutip, apostrof, `&` dan backtick boleh (Ma'ruf, D'Angelo). Migrasi 0013 membuang tanda itu dari nama lama.
- Urutan status sama dengan cloud (kontrak 4.8): Terbuka < Dibatalkan < Dipakai < Selesai. Status tidak pernah turun: tarikan Terbuka tidak membuka lagi dokumen Dibatalkan, dan status yang lebih tinggi menang walau datanya lebih lama (`RANK` di `edge/spbe_edge/sync/inbox_dokumen.py`). Panjang alasan dan nama dihitung per karakter seperti cloud (emoji = 1).
- Migrasi 0013 diubah di tempat (belum rilis, tidak masuk dev sebelum uji lapangan 2026-12-17). Alembic tidak menjalankan ulang revisi yang sudah jalan, jadi setiap database yang sudah menjalankan 0013 lama (DB dev, VM pc-spbe-paket, cluster tes) wajib di-reset lalu dimigrasi ulang.
- Docs: SPEC-DATA, GLOSSARY (Manual gate, Bentrok), OPEN_QUESTIONS #2 dijawab, TODO (T-54 ditutup; plan di repo bpt, docs/superpowers/plans/2026-12-15-spa-lo-dari-cloud.md).

**2. Tests**

| Check              | Result                                           |
| ------------------ | ------------------------------------------------ |
| lihat laporan sesi | `make test-web-db`, `make test-edge`, `make e2e` |

**3. Needed from you**

- [ ] Uji di tablet: ketik nomor, buat dokumen manual, cek pill Bentrok setelah cloud menarik.

**4. Next**

- Merge bersama PR bpt T-54 (pintu `dokumen` dan `cek`).

## 2026-12-16 · web · Identifikasi 1/2, kolom SPA/LO, wajah cocok 3 detik, preview plat menyambung ulang (branch feat/gate-id-face-preview)

**1. Result**

- Langkah Identifikasi: "Identifikasi 1/2" lalu "2/2" sesuai bacaan RFID dan plat yang masuk.
- SPA/LO: jenis 1/4 lebar, nomor 3/4, Periksa di bawahnya; kursor langsung di kolom nomor begitu identifikasi selesai.
- Wajah cocok: kamera wajah tetap di atas 3 detik, centang hijau dan bingkai berdenyut, lalu turun (juga bila langsung ke palang).
- Preview kamera plat suka blank di tablet: stream di PC jalan (39 gambar dalam 8 detik, 5 fps), jadi `Picture` kini menyambung ulang setelah error dan saat layar kembali aktif.
- Foto bukti plat dan wajah per lintasan (T-66): JPEG terkompres di folder frames PC, 90 hari, tampil di Gate dan Logbook; wajah perlu DPIA sebelum pilot.
- TODO: T-67 pintasan dropdown kosong (selesai, PR #64), T-68 Reset mencatat petugas.
- Docs: STATUS.md, TODO.md, PROGRESS.md.

## 2026-12-16 · web+edge · Gate: ceklis RFID dan plat, tombol Reset; error jadi popup; login tidak bergeser; daftar tag ringkas (branch feat/gate-steps-reset-popup)

**1. Result**

- Halaman Gate: di bawah langkah, RFID dan Kamera plat masing-masing dicentang begitu terbaca, jadi kelihatan mana yang belum.
- Tombol Reset (konfirmasi dulu) mengosongkan lajur yang terpicu tidak sengaja: POST /api/lanes/{lane}/reset di edge, selesai seperti loop kosong dengan alasan RESET.
- Semua pesan gagal (`Notice` teks) muncul sebagai popup merah di atas layar sampai ditutup, di halaman mana pun dan di dalam dialog (`apps/web/src/components/notice.tsx`).
- Halaman login tidak bisa di-scroll atau digeser lagi di tablet.
- Pasang tag RFID: tag di depan reader tampil sebagai daftar ringkas (EPC, antena, RSSI, kapan), tombol Pakai jadi "Dipakai" hijau pada tag yang dipilih.
- Docs: STATUS.md, FLOW-GATE.md, SPEC-EDGE.md, PROGRESS.md.

## 2026-12-16 · web+edge · Login di tengah, preview kamera plat, Gate (demo) dan Gate (branch feat/gate-preview-login-center)

**1. Result**

- Form login di tengah layar (tegak dan miring).
- Preview kecil kamera plat lajur di halaman Gate, di atas data kendaraan: GET /api/lanes/{lane}/plate.mjpg (edge, 5 fps, tanpa deteksi plat, jadi ringan); stream ditutup saat halaman ditinggal (`Picture`).
- Nama menu: "Gate langsung" jadi "Gate", Gate simulasi tetap "Gate" dengan badge "demo"; subjudul lajur demo "Lajur IN-1 · demo (simulasi)". Rute tidak berubah.
- Reader RFID wajib punya minimal 1 antena (form dan server); reader baru langsung terisi Antena 1 di lajur pertama. Tes di mini PC: reader tanpa antena membaca tag tapi gate diam (Abel 2026-12-16).
- Docs: STATUS.md, FLOW-GATE.md, SPEC-EDGE.md, DEVELOPMENT.md, PROGRESS.md.

## 2026-12-16 · web+edge · PIN 1 menit, lampu status tetap, Ulangi PIN, tombol mata PIN (branch fix/pin-tunggu-1-menit)

**1. Result**

- Tunggu setelah 5 PIN salah (masuk dan ganti PIN sendiri) 1 menit, bukan 5 (Abel 2026-12-16, tes di tablet; batas harian per kode tidak dipakai dulu).
- Lampu status: Database, RFID, Kamera plat dan Cloud selalu tampil; RFID dan Kamera plat merah "simulasi" tanpa alat asli, Cloud merah "Belum aktivasi" sebelum aktivasi; lampu kamera wajah dihapus. GET /api/health `rfid` tidak lagi memuat reader sim.
- Tambah petugas: isian Ulangi PIN; semua isian PIN punya tombol mata (`apps/web/src/components/pin-input.tsx`).
- Docs: STATUS.md, SPEC-EDGE.md, DEVELOPMENT.md, PROGRESS.md.

**2. Tests**

| Check                                                                               | Result      |
| ----------------------------------------------------------------------------------- | ----------- |
| `pnpm --dir apps/web run typecheck`, eslint file yang diubah                        | pass        |
| `vitest run --project web`                                                          | pass: 215   |
| `uv run pytest` test_api_rfid, test_api_anpr_cameras, test_api_face, test_io_modbus | pass: 53    |
| int test sign-in, e2e, tablet                                                       | belum dites |

## 2026-12-16 · web · Halaman bersaklar hilang juga untuk Developer, lajur OUT merah (branch fix/proses-off-out-red)

**1. Result**

- Dokumen, Proses dan Gate langsung (`SWITCHED`) kini hilang juga untuk Developer selama saklar gate-nya (`doc_check` / `exit_check` / `live_gate`) mati: tidak ada di menu, URL dialihkan ke halaman pertama yang boleh, API yang hanya dicakup fitur itu 403 (`allowed()` di `apps/web/src/server/access.ts`, `holds()` di `apps/web/src/components/views.tsx`). Form bongkar dan QC di Proses tidak dipakai selama cek keluar mati; kodenya tetap ada.
- Halaman yang dimatikan di tab Halaman tetap terlihat oleh Developer dengan tanda "Nonaktif" (tidak berubah). Saklar dan pemeriksaan nomor SPA/LO di gate tidak berubah.
- Dicek: dengan `exit_check` mati lajur OUT langsung OPENING (`edge/spbe_edge/orchestrator/lane_out.py`), langkah "Cek keluar" tidak tampil, tidak ada yang meminta data bongkar.
- Gate: tombol dan panel lajur OUT merah (`--bad` / `--bad-bg`, terang dan gelap), menggantikan kuning tua; lajur di Logbook hanya teks, tidak berwarna.
- Petunjuk saklar di Setelan Gate (id, en) ikut diubah.
- Docs: STATUS.md, FLOW-GATE.md, SPEC-EDGE.md (Auth, `live_gate`), DEVELOPMENT.md, PROGRESS.md.

**2. Tests**

| Check                                      | Result                                                            |
| ------------------------------------------ | ----------------------------------------------------------------- |
| `pnpm lint`, `pnpm typecheck`              | pass                                                              |
| `pnpm exec vitest run`                     | 396 pass, 1 fail (`packages/core` ssrf.test.ts, known, unrelated) |
| `make fmt-check check-docs check-comments` | pass (571 files)                                                  |
| `make e2e`                                 | pass: 48 (desktop + mobile)                                       |

**3. Needed from you**

- [ ] Lihat sekilas warna merah lajur OUT di tablet (tema terang dan gelap).

**4. Next**

- Nyalakan `exit_check` lagi bila bongkar / QC dipakai: halaman Proses muncul kembali tanpa perubahan kode.

## 2026-12-16 · web · Kerangka, Select, kalender, kartu (branch fix/ui-uji-2)

**1. Result**

- Kerangka: data akun (me) dan status alat disimpan selama aplikasi terbuka (`useMe`, `forgetMe` saat Keluar), jadi menu dan kode SPBE tidak kosong saat pindah halaman. Lampu status pindah ke puncak laci; header hanya titik merah bila ada alat mati, menempel saat scroll; kelompok menu bisa dilipat (`nav-groups-closed`); versi aplikasi di bawah Keluar; tombol kembali ke atas.
- `Select` dan `DateInput` milik app (`apps/web/src/components/select.tsx`, `apps/web/src/components/date-input.tsx`): daftar pilihan dan kalender di popover top layer (di atas modal, naik ke atas bila ruang di bawah sempit), keyboard lengkap; menggantikan semua select dan isian tanggal bawaan.
- Kartu baris (layar sempit): tombol ⋯ di pojok kanan atas.
- Daftar Face ID: label "Pengambilan wajah selesai" setelah 5 foto.
- Lampu Cloud: GET /api/health memberi `outbox {pending, oldest_age_s}` (null sebelum aktivasi, satu query lewat `ix_outbox_unsent`); merah "N data belum terkirim" bila data tertua sudah 5 menit, ikut titik merah header.
- Jam header: tanggal kecil WIB di atas jam ("Rab, 16 Des 2026"), juga di tablet.
- Tambah kendaraan: setelah Simpan kendaraan langsung lanjut ke dialog Pasang tag kendaraan baru, tombol Nanti saja melewatinya.
- Docs: STATUS, SPEC-EDGE (/health), DEVELOPMENT, TODO (T-60, T-61, T-62), PROGRESS.

**2. Tests**

| Check                                                                                                                             | Result                                                                       |
| --------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| `make fmt-check lint typecheck dup-check check-docs check-comments check-workflows check-env-example ai-lint`, `make web-build`   | pass                                                                         |
| `make test`                                                                                                                       | 394 pass, 1 fail `packages/core/src/http/ssrf.test.ts` (gagal juga di `dev`) |
| Lampu Cloud, tanggal, Tambah kendaraan: `pnpm lint`, `pnpm typecheck`, `make check-docs check-comments fmt-check`                 | pass                                                                         |
| `pytest tests/test_api_face.py tests/test_api_rfid.py tests/test_api_anpr_cameras.py tests/test_io_modbus.py tests/test_serah.py` | 72 pass                                                                      |
| `make e2e` (baru: `e2e/kendaraan.spec.ts`; `status-alat` cek lampu Cloud)                                                         | 48 pass                                                                      |

## 2026-12-16 · web · Menu digabung, Pasang tag, dokumen SPA/LO (branch fix/ui-uji-2-b)

**1. Result**

- Menu digabung jadi halaman bertab (`apps/web/src/components/tabs.tsx`, `?tab=`): Face ID `/` (Uji, Daftar), Kendaraan (Kendaraan, Tag RFID), Developer > Peran & Akses (Peran, Hak Akses, Halaman dari Setelan Gate), Developer > Perangkat (Reader RFID, Kamera ANPR). Alamat lama dialihkan di `apps/web/next.config.ts`.
- Kode fitur tidak berubah (tanpa migrasi): halaman gabungan terbuka bila role memegang salah satu fiturnya, tab hanya untuk fitur yang dipegang. Fitur `kendaraan` kini juga membaca reader RFID (dialog Pasang tag).
- Halaman (saklar per fitur) kini dari `features.<code>`, termasuk Uji Face ID yang dulu tampil padahal tidak bisa dimatikan.
- Tambah kendaraan: kolom kapasitas (`POST /api/vehicles` menerima `capacity`), tanpa kolom EPC. Aksi baris Pasang tag membuka dialog bacaan reader meja + kolom untuk reader USB (keyboard).
- Dokumen: form hanya SPA dan LO; DO/SPP/BPPK lama tetap tampil, API tetap menerima.
- Docs: SPEC-EDGE (Auth, RFID, ANPR, tabel API), STATUS, DEVELOPMENT, skill setup-pc-spbe, deploy/pc-spbe/README, CLAUDE.md.

**2. Tests**

| Check                                                                   | Result                                                     |
| ----------------------------------------------------------------------- | ---------------------------------------------------------- |
| `pnpm lint`, `pnpm typecheck`, `make web-build`                         | pass                                                       |
| `pnpm exec vitest run --exclude "**/*.int.test.ts"`                     | 380 pass, 1 fail (`packages/core` ssrf DNS, tidak terkait) |
| `apps/web/src/server/vehicles.int.test.ts` (kapasitas saat tambah), e2e | not run: butuh DB / `make e2e`                             |

**Decisions**

- Face ID tetap di `/` (bukan /face-id): `/` selalu terbuka dan jadi cadangan `firstPage`; pindah ke /face-id bisa membuat redirect berputar bagi role tanpa fitur.

## 2026-12-16 · web+edge · Perbaikan UI dari uji lokal Abel (branch fix/ui-uji-2026-12-15)

**1. Result**

- Menu samping di layar 1100 px ke bawah jadi laci (tombol hamburger di header), menggantikan rel ikon dan baris atas; menu akun (petugas, Keluar merah) di kaki laci; header tablet satu baris ringkas.
- Link menu pakai navigasi klien Next: pindah halaman tanpa muat ulang penuh, jadi splash PWA tidak muncul lagi tiap pindah (±0,3 s, sebelumnya ±1,5 s + splash). Splash 3 detik saat aplikasi dibuka.
- Notice: error teks merah tanpa bar biru, sukses hijau, info netral (`apps/web/src/components/notice.tsx`).
- Skor wajah (skor, live, frame) hanya untuk peran Developer (`showFaceScores`), menggantikan aturan saklar `live_gate`.
- SIM disembunyikan di web (kolom crew dan dialog ubah SIM dihapus); edge tetap menahan `LICENSE_EXPIRED` untuk tanggal yang sudah tersimpan.
- Logbook: tombol "Langkah" jadi "Riwayat". Baris logbook, kendaraan, kamera ANPR, reader RFID dan perusahaan bisa diklik langsung untuk detail.
- Perusahaan: modal detail berisi kendaraan dan crew (`GET /api/companies/{id}`).
- Tag RFID: panel Cek tag (ketik/scan EPC, tampil kendaraan pemiliknya), jalan tanpa reader.
- `DateInput` bersama (ikon kalender, "16 Des 2026") untuk tanggal KIR, hari logbook, berlaku dokumen.
- Badge status/dokumen berwarna dan selebar sama, hover tabel terbaca di mode terang, latar di tengah, jenis kendaraan rata kanan, tanda X wajah tidak muncul lagi setelah kamera mati/nyala, ikon wajah di tengah.
- Modal: ikon di samping judul (merah untuk aksi berbahaya), ikon di tombol Batal dan aksi, aksi berbahaya merah penuh, halaman di belakang di-blur.
- Edge: tag kendaraan yang sudah di dalam tidak memulai lintasan di lajur IN yang IDLE, kendaraan di luar tidak di lajur OUT yang IDLE (antena bersebelahan); skenario `rfid_in_vehicle_inside_ignored`, `rfid_out_vehicle_outside_ignored`.
- Docs: STATUS, TODO (T-47), README, deploy/pc-spbe/README, SPEC-EDGE, FLOW-GATE.

**2. Tests**

| Check              | Result                                                                                 |
| ------------------ | -------------------------------------------------------------------------------------- |
| `make e2e`         | lulus: 46                                                                              |
| `make test-web-db` | lulus: 95                                                                              |
| edge `pytest`      | 453 lulus, 1 gagal `test_pasang` (sudah gagal di `dev`)                                |
| `make test`        | 378 lulus, 1 gagal `packages/core/src/http/ssrf.test.ts` rebind (sudah gagal di `dev`) |

**3. Needed from you**

- [ ] Uji di A11 asli: laci menu, pindah halaman tanpa splash (TODO T-47).

**4. Next**

- Lintasan dimulai dari loop detector, RFID hanya mengenali (saat modul IO terpasang).

## 2026-12-15 · web · Tablet potret jadi orientasi utama (branch feat/tablet-portrait)

**1. Result**

- Galaxy Tab A11 dipakai tegak (potret, 533×837 CSS px); landscape tetap jalan. Semua halaman difoto di kedua orientasi (headless Chrome, edge uji dengan kamera foto) dan dicek.
- Gate potret: saat langkah Face ID (cek wajah atau HOLD wajah) kamera naik ke atas detail; saat checklist/jumlah keluar, form dan tombolnya di atas detail, jadi tombol "Simpan checklist" kelihatan tanpa scroll (sebelumnya ±240 px di bawah layar).
- Uji Face ID potret: kamera dibuat lebih pendek supaya tombol "Cek wajah" kelihatan tanpa scroll.
- Skor wajah (skor, live, jumlah frame) di Uji Face ID hanya tampil saat saklar "Alat gate terpasang" (`live_gate`) mati (demo); saat nyala hanya nama/crew atau alasan gagal (`showFaceScores`, `apps/web/src/lib/gate-settings.ts`). Gate, Logbook dan Daftar memang tidak pernah menampilkan skor.
- Menu baris atas (potret): grup menu tidak lagi menyusut sehingga link Plat dan Perusahaan saling tumpuk, dan halaman yang dibuka digeser masuk ke baris itu.
- Header potret: nama SPBE dan grup satu baris dengan judul; tombol kamera di gambar dan "Daftarkan wajah driver" minimal 44 px di layar sentuh.
- `e2e/tablet.spec.ts` sekarang mencakup semua halaman (21 + /login) di kedua orientasi.
- Docs: PROGRESS, TODO (T-47, T-56: uji potret di A11).

**2. Tests**

| Check              | Result                                    |
| ------------------ | ----------------------------------------- |
| lihat laporan sesi | `make check`, `make e2e`, tangkapan layar |

**3. Needed from you**

- [ ] Uji di A11 asli dalam posisi tegak (TODO T-47).

**4. Next**

- PWA (branch lain): manifest `orientation: portrait` supaya terpasang tegak.

## 2026-12-15 · edge+web · Halaman nonaktif di Setelan Gate (branch feat/halaman-nonaktif)

**1. Result**

- Developer > Setelan Gate punya bagian **Halaman**: satu saklar per halaman non-Developer, disimpan di `disabled_features` (migrasi 0012, ada baris = mati), API GET/PUT /api/page-settings, audit `PAGE_SETTINGS`.
- Halaman yang dimatikan ditolak untuk semua role kecuali Developer: lewat URL dialihkan ke halaman pertama yang boleh, API yang hanya dicakup fitur itu dijawab 403 `NOT_ALLOWED`; API yang dipakai fitur lain yang masih aktif tetap jalan (`heldGrants` di `apps/web/src/server/access.ts`).
- Saklar `doc_check` / `exit_check` / `live_gate` kini juga menutup URL dan API Dokumen / Proses / Gate langsung (dulu hanya menyembunyikan menu). Ketiganya terkunci di bagian Halaman.
- Fitur Developer tidak bisa dimatikan. Developer tetap melihat halaman nonaktif di menu dengan tanda "Nonaktif".
- Daftar halaman nonaktif ikut cache hak akses (`clearGrantsCache()`, dihapus tiap simpan Halaman dan Setelan Gate), jadi proxy tidak menambah query per request.
- Docs: SPEC-EDGE (Auth), STATUS, FLOW-GATE, PROGRESS.

**2. Tests**

| Check              | Result                                                                                       |
| ------------------ | -------------------------------------------------------------------------------------------- |
| `make check`       | fail: 1 bawaan (`packages/core` ssrf.test.ts, DNS di Mac ini); 370 lulus; langkah lain lulus |
| `make test-web-db` | pass: 93 (18 file, termasuk page-settings.int.test.ts)                                       |
| `make test-edge`   | pass: ruff, mypy, pytest 424 (11 dilewati), termasuk test_migration_0012.py                  |
| `make e2e`         | 43 lulus, 1 gagal: tablet.spec.ts timeout 30 s saat jalan paralel; sendirian lulus (16,4 s)  |

**3. Needed from you**

- [ ] Coba di tablet: matikan satu halaman, buka URL-nya sebagai Gate keeper, harus dialihkan.

**4. Next**

- Review dan PR ke branch feat/rfid-anpr-camera, atau ke dev setelah branch itu masuk.

**Decisions**

- Halaman nonaktif dikurangi dari grants sebelum `allowed()` (bukan parameter ke-5): `allowed()` dan `firstPage()` tidak berubah, batas `max-params` 4 tetap.
- Uji Face ID (`/`) bisa dimatikan, tetapi `/` tetap terbuka sebagai halaman dasar (`ALWAYS_PAGES`); yang tertutup menunya dan API verifikasi wajahnya.

## 2026-12-15 · edge+web · Lampu Kamera plat dan RFID di baris status (branch feat/status-alat)

**1. Result**

- `GET /api/health` menambah `rfid` (reader yang berjalan per kode: `connected`; sim selalu true) dan `anpr` (kamera Kamera ANPR per kode); salah satu mati membuat `status` `degraded`, seperti modul IO.
- Kamera plat dianggap hidup bila stream-nya memberi frame dalam 5 s terakhir (`health()` di `edge/spbe_edge/devices/anpr_cameras.py`). Health tidak membuka stream: kamera yang belum dibuka (sebelum baca plat pertama atau halaman Kamera ANPR) dianggap hidup. `live` di GET /anpr/cameras tidak dipakai: ia membuka stream dan tetap true setelah stream putus (frame terakhir tertinggal).
- Baris status di shell: lampu **Kamera plat** dan **RFID**, hanya bila ada satu yang diset; yang mati disebut kodenya ("terputus: RFID-002").
- Docs: SPEC-EDGE §7 (baris GET /health).

**2. Tests**

| Check                                                                                | Result                                                                    |
| ------------------------------------------------------------------------------------ | ------------------------------------------------------------------------- |
| `make test-edge`                                                                     | pass: 425, 11 dilewati                                                    |
| `make check`                                                                         | fail: 1, `packages/core` ssrf.test.ts (DNS di Mac ini, bawaan)            |
| `make dup-check check-docs check-comments check-workflows check-env-example ai-lint` | pass                                                                      |
| `make e2e E2E_WEB_PORT=3411` (baru: `e2e/status-alat.spec.ts`)                       | pass: 44 (run sebelumnya `e2e/tablet.spec.ts` sekali timeout, lalu lulus) |

**3. Needed from you**

- [ ] Cek di gate: cabut kabel CCTV plat atau reader, lampu merah dengan kodenya dalam ±15 s.

**4. Next**

- Pertimbangkan membuka stream kamera plat sejak start (seperti kamera wajah RTSP), supaya lampu jujur sebelum truk pertama dan baca plat pertama tidak menunggu stream dibuka.

## 2026-12-15 · web · PWA tablet: manifest, ikon, splash, latar tidak ikut ter-scroll

**1. Result**

- Tablet bisa memasang gate sebagai aplikasi (layar penuh, ikon sendiri): `apps/web/src/app/manifest.ts` (teks dari `meta` di messages), ikon `apps/web/public/icons/`; manifest dan ikonnya terbuka tanpa sesi (`apps/web/src/server/access.ts`).
- Splash PERTA PAS ±2 detik, CSS saja, hanya di aplikasi terpasang (`apps/web/src/components/splash.tsx`, kelas splash di `apps/web/src/app/globals.css`).
- Latar truk jadi lapisan `body::before` tetap, bukan `background-attachment: fixed` (Chrome Android ikut men-scroll-nya, glitch di Tab A11); `overscroll-behavior: none`; `--muted-foreground` digelapkan ke 4,5:1.

**2. Tests**

- `make fmt-check lint typecheck check-comments check-docs`, vitest web 177, `make e2e` 22 lulus; Chrome CDP: 0 installability error; splash hilang di ~2,05 detik.
- Belum: di Tab A11 sungguhan (butuh installer baru).

## 2026-12-15 · edge+web · Face ID terpandu masuk ke dev (branch feat/guided-face-enroll)

**1. Result**

- Daftar wajah terpandu (toleh kiri/kanan dengan panah dan ceklis), animasi cek Face ID, kotak wajah digambar tablet, dan ganti kamera depan/belakang sekarang ada di `dev`.
- Kamera tablet sempat dibuat dua kali (PR #36 dan branch ini). Versi branch ini dipakai, dengan nama driver dari `dev` (`driver: tablet`), jadi installer dan PC SPBE yang sudah terpasang tetap jalan. Dari versi PR #36 tetap ada: HTTPS LAN untuk tablet, tombol kamera di pojok gambar, aturan health (kamera tablet selalu OK), cap waktu frame yang selalu naik.
- Gagal liveness tampil "Mendeteksi..." di layar, bukan "Bukan wajah asli" (Abel 2026-12-08).
- Docs: README, ARCHITECTURE, SPEC-EDGE §3.2/§3.5/§7, STATUS, ADR 0002, OPEN_QUESTIONS #22 dan #23 (dulu #19/#20 di branch ini; #23 dijawab HTTPS PR #36).

**2. Tests**

| Check                                  | Result                                                                    |
| -------------------------------------- | ------------------------------------------------------------------------- |
| edge: ruff, mypy, pytest               | pass: 456; 3 dilewati (bawaan Windows: `test_pasang`, `test_serah[mode]`) |
| `make -k check`                        | pass kecuali bawaan Windows: `packages/core` (6) dan `ai-lint`            |
| `vitest --project web`                 | pass: 193                                                                 |
| `vitest --config vitest.int.config.ts` | pass: 89; `apps/web/tools/tls-proxy.int.test.ts` gagal di Windows (bash)  |

**3. Needed from you**

- [ ] Coba di tablet lewat `https://<PC>:8443/`: Daftar Face ID (toleh kiri/kanan), Uji Face ID, dan Gate saat cek wajah.

**4. Next**

- Hapus stash lama `guided-face-enroll WIP` setelah dicek (isinya sudah ada di branch ini).

## 2026-12-15 · edge+web · Kamera ANPR (CCTV) dari halaman web (branch feat/rfid-anpr-camera)

**1. Result**

- Kamera plat per lajur di database (migrasi 0011, ADR 0004): CCTV Hikvision lewat RTSP, stream 101 atau 102, satu per lajur; edge membaca tiap 5 s dan menutup stream yang alamatnya berubah (`edge/spbe_edge/devices/anpr_cameras.py`). Lajur tanpa kamera tetap memakai `anpr_camera` di config.
- Password diteruskan server web ke edge (`PUT /api/anpr-cameras/{id}/password`, audit `ANPR_CAMERA_PASSWORD_SET` tanpa password) dan disegel AES-256-GCM dengan kunci turunan HKDF dari `FACE_TEMPLATE_KEY` (`edge/spbe_edge/devices/secrets.py`); web tidak pernah memegang kunci atau membaca password.
- Pembaca plat gate (AnprService) dan halaman Plat memakai kamera dari tabel.
- Halaman **Kamera ANPR** (Developer, fitur `kamera-anpr`): tambah, ubah, hapus, status (tersambung, belum ada password, tidak ada gambar), tampilan langsung. Form Reader RFID dan Kamera ANPR berbagi `apps/web/src/components/device-form.tsx`.
- Docs: SPEC-EDGE §5 dan §7, ADR 0004, STATUS.

**2. Tests**

| Check                                                          | Result                                                                         |
| -------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| edge: ruff, mypy --strict                                      | pass                                                                           |
| edge: pytest                                                   | pass: 431; 3 dilewati (bawaan Windows: `test_pasang`, `test_serah[mode]`)      |
| `make fmt-check lint typecheck dup-check check-docs web-build` | pass                                                                           |
| `vitest --project web`                                         | pass: 187                                                                      |
| `vitest --config vitest.int.config.ts` (anpr-cameras, rfid)    | pass: 4                                                                        |
| `make test`                                                    | fail: 6 bawaan Windows di `packages/core` (logger, ssrf)                       |
| CCTV 192.168.1.64 di stack lokal                               | ANPR-001 tersimpan dan dipakai edge; gambar belum dicek (password diisi owner) |

**3. Needed from you**

- [ ] Isi password CCTV di Developer → Kamera ANPR → ANPR-001 → Ubah, lalu cek status "Tersambung" dan tampilan langsung.

**4. Next**

- Uji baca plat dari CCTV asli di halaman Plat; pilih stream 101 atau 102 menurut beban mini PC.

## 2026-12-15 · edge+web · Reader RFID dan Tag RFID dari halaman web (branch feat/rfid-anpr-camera)

**1. Result**

- Driver reader UHF gate `uhf_tcp` (`edge/spbe_edge/devices/rfid_uhf.py`, dari kode riset read_tags.py di luar repo): mode TCP Server + Active, edge hanya mendengar, sambung ulang tiap 2 s.
- Reader dan antena di database (migrasi 0010, ADR 0003), bukan di config: edge membaca tiap 5 s dan menyambung, memutus, atau mengikat ulang antena ke lajur tanpa restart (`edge/spbe_edge/devices/rfid_readers.py`). Config lama dengan `rfid` tetap dimuat (diabaikan, ada peringatan); `deploy/pc-spbe/pasang.sh` tidak lagi menanyakan reader.
- Halaman **Reader RFID** (Developer): tambah, ubah, hapus reader, antena ke lajur atau meja pendaftaran, status dan tag 30 s terakhir langsung, uji tag untuk reader `sim`.
- Halaman **Tag RFID** (Data Master, fitur `tag-rfid`): tag dari reader didaftarkan ke kendaraan.
- Docs: SPEC-EDGE §3.2, §3.3, §7 dan contoh config, ADR 0003, OPEN_QUESTIONS #21, STATUS, TODO T-8, skill `setup-pc-spbe`.

**2. Tests**

| Check                                         | Result                                                                                                                |
| --------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| edge: ruff, ruff format --check, mypy         | pass                                                                                                                  |
| edge: pytest                                  | pass: 424; fail: 2 bawaan Windows (`test_pasang` input `\r\n`, `test_serah[mode]`)                                    |
| `pnpm run lint`, web `tsc --noEmit`, prettier | pass                                                                                                                  |
| `vitest --project web`                        | pass: 183                                                                                                             |
| `make test-web-db`                            | pass: 86 (reader 2); fail: `apps/web/tools/tls-proxy.int.test.ts` (bash `deploy/pc-spbe/tls.sh` di Windows, dari dev) |
| local-app-qa (reader `sim` di halaman)        | not run                                                                                                               |

**3. Needed from you**

- [ ] Uji dengan reader asli: tambah reader `uhf_tcp` di Reader RFID, cek nomor antena dan RSSI (OQ #21), lalu daftar tag di Tag RFID.

**4. Next**

- ANPR dari kamera CCTV (bagian kedua permintaan ini).

## 2026-12-15 · deploy, claude · skill setup-pc-spbe dan skrip cek PC SPBE

**1. Result**

- Skill `setup-pc-spbe`: bikin installer, pasang, aktivasi, cek, tablet sekali pasang, update, dan tes tablet lewat Mac sebelum mini PC ada (`apps/web/tools/teruskan-port.mjs`).
- `deploy/pc-spbe/cek.sh`: satu baris OK/GAGAL per cek (layanan, aktivasi dan alarm agen, database, kamera, modul IO, sertifikat per IPv4, https 8443, halaman CA, jam NTP, disk), exit 1 kalau ada yang gagal; ringkasan installer menyebutnya.
- Docs: `deploy/pc-spbe/README.md` (Check an installed PC), `CLAUDE.md` bagian 7.

**2. Tests**

| Check                                                    | Result                                         |
| -------------------------------------------------------- | ---------------------------------------------- |
| `sudo bash cek.sh` di VM pc-spbe-paket (PL-00008, UJT52) | pass: 13 OK, exit 0                            |
| sama, dengan `spbe-tls` dimatikan                        | pass: 3 GAGAL (tls, https, halaman CA), exit 1 |
| teruskan-port.mjs lewat alamat Mac                       | pass: https 307 verify 0, halaman CA 200       |
| `make ai-lint`                                           | pass                                           |

**3. Needed from you**

- Nothing.

**4. Next**

- Pakai skill ini untuk mini PC sebelum uji Kamis.

## 2026-12-14 · web · semua halaman pas di tablet gate (Galaxy Tab A11)

**1. Result**

- Lebar 761-1100 px (tablet landscape): sidebar jadi rel ikon 96 px dengan nama di bawah ikon, header dua baris pendek yang ikut tergulung, sel tabel lebih rapat, kode tag RFID panjang boleh patah, kendaraan dan kamera wajah di gate tetap berdampingan, Daftar Face ID/Plat/Akun dua kolom.
- Lebar 760 px ke bawah (tablet portrait, HP): tiap baris DataTable dan Hak Akses jadi kartu, tiap sel diberi nama kolomnya (`data-label`).
- Layar sentuh (`pointer: coarse`): tombol tabel, pencarian, jumlah baris, halaman, menu baris dan tema minimal 44 px.
- Dialog: tombol Batal/Simpan menempel di bawah saat isi dialog digulung; dua isian sebaris turun jadi satu kolom kalau sempit.
- Sidebar setinggi `100dvh`, jadi menu bawah tidak tertutup bilah alamat Chrome.
- Tes baru `e2e/tablet.spec.ts`: semua halaman di 893x477 dan 533x837 tanpa gulir ke samping.
- Docs: README (Target tablet).

**2. Tests**

| Check                                                                       | Result            |
| --------------------------------------------------------------------------- | ----------------- |
| `make check-comments check-docs fmt-check lint typecheck`                   | pass              |
| screenshot Playwright 1005x544, 893x477, 600x949, 533x837 (sentuh, Android) | dicek per halaman |

**3. Needed from you**

- [ ] Buka app di Chrome Tab A11 (landscape dan portrait), cek Gate, Logbook dan satu dialog.

**4. Next**

- Nothing.

## 2026-12-14 · edge, web, deploy · kamera depan tablet jadi kamera wajah bawaan, HTTPS di LAN

**1. Result**

- Edge: sumber kamera wajah `driver: tablet` (tablet.py, diganti versi Face ID saat merge 2026-12-15): tablet mengirim frame JPEG ke `POST /api/cameras/{lane}/face-frame`, edge menyimpan frame terbaru saja di memori (basi setelah 2 s), dibaca verifikasi dan pendaftaran wajah seperti kamera lain. `GET /api/face/cameras` menambah `tablet`.
- Web: `FaceView` membuka kamera depan (`getUserMedia`, `facingMode: user`) untuk lane bertablet, menampilkan video lokal (dicerminkan) dan mengirim 4 frame 640 px per detik selama tampilan wajah terbuka (tablet-camera.tsx (diganti versi Face ID saat merge 2026-12-15)); pesan Indonesia untuk izin ditolak, kamera tidak ada, dan halaman bukan https. `Permissions-Policy` jadi `camera=(self)`; cookie sesi Secure juga di balik proxy TLS (`x-forwarded-proto`).
- Deploy: `spbe-tls` (deploy/pc-spbe/spbe-tls.service): CA milik PC + sertifikat untuk alamat LAN-nya (`deploy/pc-spbe/tls.sh`), HTTPS di 8443 lewat `apps/web/tools/tls-proxy.ts`, halaman unduh CA dan langkah Android di http 8009; http 8010 tetap jalan. Installer menu: kamera wajah "Kamera tablet (kamera depan tablet)" pertama dan bawaan (Abel 2026-12-14); templat config IN-1 juga tablet.
- Docs: README.md, deploy/pc-spbe/README.md, docs/SPEC-EDGE.md, docs/TODO.md (T-56, T-41).

**2. Tests**

| Check                                                                                                                 | Result                                                                                                                                                                                                                       |
| --------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `make test-edge`                                                                                                      | pass                                                                                                                                                                                                                         |
| `make test`                                                                                                           | pass kecuali tes DNS ssrf di packages/core (gagal di sandbox ini, sudah dikenal)                                                                                                                                             |
| `make test-web-db`                                                                                                    | pass (termasuk `apps/web/tools/tls-proxy.int.test.ts`)                                                                                                                                                                       |
| uji manual: build produksi + edge (`driver: tablet`) + proxy TLS, Chromium Playwright dengan kamera palsu (y4m wajah) | login lewat form di https, cookie Secure; /daftar: centang izin, Ambil wajah, Simpan crew (AMT-004, 5 foto); gate IN-1: tag + plat, langkah wajah MATCH (live 0.99) lalu CHECKLIST; http di nama LAN menampilkan pesan https |
| `make e2e`                                                                                                            | pass: 41                                                                                                                                                                                                                     |
| `shellcheck deploy/pc-spbe/tls.sh deploy/pc-spbe/install.sh deploy/pc-spbe/pasang.sh`                                 | pass                                                                                                                                                                                                                         |
| tablet Galaxy Tab A11 asli                                                                                            | belum: uji lapangan Kamis (T-56)                                                                                                                                                                                             |

**3. Needed from you**

- [ ] Uji di tablet asli (T-56).

**4. Next**

- Uji lapangan Kamis 2026-12-17 dengan kamera tablet.

**Decisions**

- HTTPS lewat proxy Node kecil + CA openssl, bukan Caddy: tanpa paket baru, bisa dites di laptop dan CI, sertifikat diperbarui sendiri saat alamat PC berubah (saat layanan start).

## 2026-12-14 · deploy · kode aktivasi salah atau kosong ditanya ulang, installer tidak berhenti (T-55)

**1. Result**

- `deploy/pc-spbe/aktivasi.sh` membungkus `python -m agen aktivasi` di `deploy/pc-spbe/install.sh`: kode kosong ditanya ulang tanpa panggilan server, kode ditolak server ditanya ulang (maks 5 kali, lalu berhenti dengan pesan server), server tidak terjangkau ditawari "Coba lagi? [Y/n]". Penolakan lain (kode terpakai, 429, 503) tetap berhenti.
- Tanpa terminal perilaku tetap: installer berhenti sebelum bertanya.
- Docs: deploy/pc-spbe/README.md (langkah 3), TODO T-55 (sisa traceback di repo agen-lokasi).

**2. Tests**

| Check                                                                  | Result                                         |
| ---------------------------------------------------------------------- | ---------------------------------------------- |
| `cd edge && uv run pytest tests/test_aktivasi.py tests/test_pasang.py` | pass: 8 (6 baru, agen-lokasi ditiru skrip)     |
| `shellcheck deploy/pc-spbe/aktivasi.sh deploy/pc-spbe/install.sh`      | pass                                           |
| aktivasi sungguhan di PC/VM Ubuntu                                     | not run: butuh root, agen-lokasi dan kode asli |

**3. Needed from you**

- [ ] Saat memasang PC SPBE berikutnya: ketik kode kosong lalu kode salah, cek installer bertanya ulang.

**4. Next**

- T-55 sisa: pesan bersih untuk traceback di agen-lokasi.

## 2026-12-14 · deploy · installer PC SPBE pakai menu pilihan, bahasa awam, ringkasan rapi

**1. Result**

- `deploy/pc-spbe/pasang.sh`: tiap pertanyaan berpilihan jadi menu panah atas/bawah + Enter (alat: "Belum ada alat (simulasi)" / "Isi alamat IP" / "Sama dengan jalur sebelumnya"; kamera: "Belum ada" / "Kamera RTSP (isi URL)" / "Webcam USB (isi nomor)"; cek sambungan gagal, pakai config lama, lanjut memasang). Tanpa terminal (tes, jawaban di-pipe) menu jadi pilihan bernomor.
- Empat langkah berjudul ("Langkah 1/4: Server" sampai langkah 4), kalimat tanya untuk orang awam (nomor relay/input dijelaskan "Relay 1" dan "DI1" = 0), alat simulasi tidak ditanya nomornya.
- Ringkasan per jalur (RFID, palang & loop, kamera plat, kamera wajah) menggantikan YAML mentah; `--hanya-config` juga menampilkannya.
- Keluaran installer agen-lokasi (pip, pesan aktivasi yang menyesatkan) masuk berkas log pasang-pc-spbe-agen.log di /var/log; layar cuma satu baris, ekor log kalau gagal. Installer spbe-gate tetap di layar karena menanyakan kode aktivasi dan Developer.
- Docs: deploy/pc-spbe/README.md.

**2. Tests**

| Check                                                     | Result                                                       |
| --------------------------------------------------------- | ------------------------------------------------------------ |
| `cd edge && uv run pytest tests/test_pasang.py`           | pass: 2 (jawaban bernomor, ringkasan dicek)                  |
| `shellcheck deploy/pc-spbe/pasang.sh`                     | pass                                                         |
| `make check-comments check-docs`                          | pass                                                         |
| `--hanya-config` di pseudo-terminal dengan tombol panah   | pass: menu terlipat jadi satu baris jawaban, ringkasan benar |
| alur penuh sebagai root (langkah 1, 3, 4) di PC/VM Ubuntu | not run: butuh root dan Linux                                |

**3. Needed from you**

- [ ] Jalankan bundel baru di PC SPBE atau VM sampai langkah 3 lalu pilih Batal, cek tampilannya.

**4. Next**

- Nothing.

## 2026-12-14 · web + edge · logbook per kunjungan, catatan wajib saat buka palang dengan cek gagal

**1. Result**

- Logbook: satu baris per kunjungan (plat, perusahaan, awak, jam masuk, jam keluar atau "-", durasi, status Di dalam / Selesai / Dibatalkan / Menunggu lewat, tanda "Izin manual"); judul "X kunjungan · Y di dalam · Z selesai"; kunjungan ikut hari masuk dan hari keluarnya.
- Logbook: attempt yang tidak jadi kunjungan (ditolak, mundur, masih di gate) di tabel terpisah "Tidak jadi masuk atau keluar"; _Langkah_ kini dialog berisi langkah masuk lalu keluar.
- `GET /api/logbook` kini `{visits, attempts}` (`apps/web/src/server/logbook.ts`, tipe di `apps/web/src/lib/logbook.ts`).
- Gate: catatan checklist wajib bila palang dibuka dengan cek gagal ("Buka palang" mati, petunjuk merah); edge menolak tanpa catatan dengan 422 `NOTES_REQUIRED` (`edge/spbe_edge/orchestrator/controller.py`).
- Docs: README (repo map), STATUS (Gate, Logbook), SPEC-EDGE (§4.1 CHECKLIST, tabel API), CLAUDE.md (spec e2e yang perlu DB).

**2. Tests**

| Check                                                                                                         | Result                                                                                        |
| ------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| `make test`                                                                                                   | pass kecuali `packages/core/src/http/ssrf.test.ts` (DNS sandbox, sudah dikenal): 357 dari 358 |
| `make fmt-check lint typecheck dup-check check-docs check-comments check-workflows check-env-example ai-lint` | pass                                                                                          |
| `make test-web-db`                                                                                            | pass: 84                                                                                      |
| `make test-edge`                                                                                              | pass: 395, 11 skipped                                                                         |
| `make e2e`                                                                                                    | pass: 41                                                                                      |

**3. Needed from you**

- [ ] Cek di tablet: Logbook (dua tabel, dialog Langkah) dan catatan wajib di checklist Gate.

**4. Next**

- T-11 ekspor Logbook (CSV/PDF) dari tabel per kunjungan.

**Decisions**

- Kunjungan tampil di hari masuk dan di hari keluarnya, supaya yang menginap tetap tercatat di hari keluar.
- Attempt tanpa kunjungan dari lajur keluar (mis. `NO_OPEN_VISIT`) ikut tabel kedua, judulnya "Tidak jadi masuk atau keluar".
- "Menunggu lewat" = kunjungan yang attempt terakhirnya belum berakhir (palang terbuka, loop belum kosong).

## 2026-12-14 · web · perbaikan UI dari uji di PC SPBE (modal, dropdown, plat, lajur, logbook)

**1. Result**

- Semua modal tambah/ubah: Batal (merah) dan Simpan satu baris, masing-masing setengah lebar; `FormDialog` kini memegang tombol simpan (`submitLabel`, `canSubmit`). Modal konfirmasi ikut 50/50.
- Dropdown di seluruh app: panah sendiri berjarak dari tepi kanan (`appearance: none`).
- Plat kendaraan (form Kendaraan dan plat manual panel simulasi Gate): kapital saat diketik, maks. 11 karakter, pola 1-2 huruf / 1-4 angka / 0-3 huruf; salah = kolom merah dan penjelasan; route `POST /api/vehicles` menolak `BAD_PLATE` sebelum normalisasi edge.
- Gate: tab dan panel lajur IN hijau, OUT kuning tua; buka palang dengan pemeriksaan yang tidak lolos minta konfirmasi (daftar yang gagal + catatan, "Ya, buka palang").
- Logbook: awak kosong tampil "–" dan "Tanpa awak terdaftar".
- Docs: README (Web), STATUS, SPEC-EDGE (/vehicles).

**2. Tests**

| Check                                                                                          | Result                                                                                        |
| ---------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| `make check`                                                                                   | pass kecuali `packages/core/src/http/ssrf.test.ts` (DNS sandbox, sudah dikenal): 349 dari 350 |
| `make dup-check check-docs check-comments check-workflows check-env-example ai-lint web-build` | pass                                                                                          |
| `make test-web-db`                                                                             | pass: 81                                                                                      |
| `make e2e`                                                                                     | pass: 39                                                                                      |

**3. Needed from you**

- [ ] Cek tampilan di tablet gate (terang dan gelap): modal, dropdown, warna lajur, modal buka palang.

**4. Next**

- Nothing.

## 2026-12-14 · deploy · pasang PC SPBE dengan satu perintah dari bundel (T-53 sebagian)

**1. Result**

- `deploy/pc-spbe/pasang.sh`: tanya server, jumlah jalur IN/OUT, dan per jalur RFID reader, modul IO, kamera ANPR dan wajah (IP/URL atau `sim`, cek TCP 3 detik, ulangi atau pakai saja), tulis config dari templat, ringkasan (sandi kamera disamarkan), lalu jalankan installer agen-lokasi (dilewati bila versi dan server sama) dan `deploy/pc-spbe/install.sh --config`. Jalan ulang menawarkan config yang terpasang.
- `deploy/pc-spbe/bundle.sh`: satu berkas .run (kepala shell + tar.gz) atau tar.gz berisi spbe-gate HEAD, agen-lokasi cabang main, model ONNX, pasang.sh di atas, VERSI, SHA256SUMS; `deploy/pc-spbe/install.sh` membaca versi dari berkas .versi di bundel.
- Docs: deploy/pc-spbe/README.md (jalur satu perintah dulu, manual jadi cadangan), README, TODO (T-53).

**2. Tests**

| Check                                                       | Result                                                                                                                                             |
| ----------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| `make test-edge`                                            | pass: 406 (2 tes baru `edge/tests/test_pasang.py`)                                                                                                 |
| `shellcheck deploy/pc-spbe/*.sh`                            | pass                                                                                                                                               |
| bundel di VM Ubuntu 24.04 arm64 baru, semua perangkat `sim` | pass sampai kode aktivasi (agen-lokasi terpasang, config sah, PC belum diaktivasi: exit 1); jalan ulang: config dipakai lagi, agen-lokasi dilewati |
| build aplikasi, layanan, Developer pertama lewat bundel     | not run: tanpa kode aktivasi                                                                                                                       |

**3. Needed from you**

- [ ] Coba bundel di PC SPBE asli dengan kode aktivasi dari halaman Bengkel.

**4. Next**

- Unduh bundel lewat `curl` dari server kita (T-53).

## 2026-12-14 · web · header menampilkan kode SPBE dari DB, bukan "SPBE-DEMO"

**1. Result**

- Menu samping dan judul halaman menampilkan kode site edge ini dari tabel `sites` (nama site saat kursor di atasnya), lewat field `site` di jawaban /api/auth/me; sebelum aktivasi tertulis "Belum aktivasi", bukan error.
- Teks tetap "SPBE-DEMO" (kunci shell.site) dihapus dari messages id dan en.
- Docs: SPEC-EDGE (isi jawaban /auth/me).

**2. Tests**

| Check              | Result                                   |
| ------------------ | ---------------------------------------- |
| `make test-web-db` | pass: 81 (1 tes baru: tanpa site → null) |
| `make e2e`         | pass: 39                                 |

**3. Needed from you**

- [ ] Cek header di PC SPBE asli setelah update: harus kode SPBE-nya (mis. UJT52).

**4. Next**

- Nothing.

## 2026-12-14 · deploy · installer produksi PC SPBE, Site dan lajur dari aktivasi (T-51)

**1. Result**

- `deploy/pc-spbe/install.sh` memasang SPBE Gate di PC SPBE (Ubuntu 24.04) sebagai layanan systemd `spbe-edge` dan `spbe-web`, aman dijalankan ulang. Keempat temuan T-51: (1) Site + lajur dibuat di DB kosong oleh `python -m spbe_edge.provision`, kode dan nama SPBE dari jawaban aktivasi cloud (loket agen-lokasi `spbe`), lajur dari `lanes` di config; tanya manual hanya bila cloud tidak mengirim; (2) `libatomic1` dipasang; (3) `FACE_TEMPLATE_KEY` di edge.env (/etc/spbe-gate, 0600 root, `EnvironmentFile`), dibuat sekali dan tidak pernah diganti; (4) web dan edge jalan sebagai `spbegate` dan membaca salinan serah-token 0600 miliknya.
- PostgreSQL lewat peer auth (tanpa sandi), Node/pnpm/uv dipatok versinya dan dicek checksum, `APP_ENV=prod`, `SUPERVISOR_PIN` kosong, Developer pertama ditanya di akhir.
- Docs: deploy/pc-spbe/README.md (baru), README, TODO (T-51 selesai, T-52 baru, T-27).

**2. Tests**

| Check                                                                                                                                                                                                                                                                                                           | Result                                                         |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------- |
| `make test-edge`                                                                                                                                                                                                                                                                                                | pass: 385, 11 skip (7 tes baru `edge/tests/test_provision.py`) |
| `shellcheck -S warning deploy/pc-spbe/install.sh`                                                                                                                                                                                                                                                               | pass                                                           |
| Ujung ke ujung di VM Multipass Ubuntu 24.04 arm64: agen-lokasi install, installer run 1 (berhenti minta isi lajur, exit 3), run 2 (aktivasi ke cloud.localhost lewat gerbang perangkat nginx, SPBE `UJI-T51` dari aktivasi, Site + IN-1/OUT-1, layanan), run 3 ulang (identitas dibaca lagi, Developer DEV-001) | pass                                                           |
| Di VM: izin /etc/spbe-gate, `tag_check` nyala (0009), web baca status agen, truk masuk IN-1 (RFID + plat + checklist), visit + kendaraan + perusahaan sampai cloud (karantina 0)                                                                                                                                | pass                                                           |
| Jalur tanya kode/nama manual (cloud lama tanpa `spbe`)                                                                                                                                                                                                                                                          | belum dites ujung ke ujung: cloud lokal sudah versi baru       |

**3. Needed from you**

- [ ] Rilis bpt (identitas SPBE di aktivasi) ke cloud dulu, lalu coba installer di PC SPBE asli (T-52).

**4. Next**

- T-27: rilis siap pakai (tanpa build ~5 menit di PC), backup, TLS.

## 2026-12-14 · edge · tukar tag RFID diblokir bawaan (migrasi 0009)

**1. Result**

- Migrasi 0009 menulis baris `tag_check` hidup di `gate_settings`, jadi setiap PC SPBE baru atau yang naik versi memblokir tag tukaran tanpa disetel. Pilihan Developer yang sudah tersimpan tidak ditimpa; turun ke 0008 hanya menghapus baris tanpa `updated_by`.
- Docs: FLOW-GATE, SPEC-EDGE, SPEC-DATA, STATUS, TODO (T-46).

**2. Tests**

| Check            | Result                                  |
| ---------------- | --------------------------------------- |
| `make test-edge` | pass: 378, 11 skip (1 tes migrasi baru) |

**3. Needed from you**

- Tidak ada.

**Decisions**

- Abel 2026-12-14: saklar Blokir tukar tag RFID selalu nyala bawaan.

## 2026-12-13 · edge · penjaga outbox (T-40, migrasi 0008)

**1. Result**

- Hapus keras di `companies`, `vehicles`, `documents`, `visits`, `overrides` ditolak (trigger `BEFORE DELETE` per statement); data tetap dihapus lunak lewat `deleted_at`.
- Baris outbox belum terkirim di luar lima jenis kontrak ditolak saat ditulis (CHECK `ck_outbox_unsent_kind`), bukan lagi bikin `GET /v1/outbox/events` 503 untuk semua baris di belakangnya.
- `outbox_waktu` STABLE (dulu IMMUTABLE).
- Docs: SPEC-EDGE §8, SPEC-DATA, SPEC-SYNC-BPT, TODO (T-40 selesai).

**2. Tests**

| Check              | Result                                                  |
| ------------------ | ------------------------------------------------------- |
| `make test-edge`   | pass: 377, 11 skip (7 tes baru, termasuk turun ke 0007) |
| `make test-web-db` | pass: 80/80                                             |

**3. Needed from you**

- Tidak ada.

## 2026-12-13 · edge, web · saklar "Blokir tukar tag RFID" (`tag_check`)

**1. Result**

- Saklar baru di Setelan Gate (migrasi 0007, mati bawaan): hidup = tag RFID milik kendaraan lain dari plat yang terbaca jadi HOLD `PLATE_RFID_MISMATCH` walau `enforcement: warn`, bisa diizinkan dengan alasan; mati = flag saja seperti sebelumnya. `RFID_MISSING` tidak terpengaruh.
- Ditemukan di gladi 2026-12-13: di mode warn truk dengan tag tukaran lolos, hanya diberi tanda.
- Docs: SPEC-EDGE, SPEC-DATA, STATUS, TODO (T-46).

**2. Tests**

| Check                                                                       | Result                                                                      |
| --------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| `make test-edge`                                                            | pass: 370, 11 skip (2 tes baru `tag_check`)                                 |
| `make test-web-db`                                                          | pass: 80/80 (simpan dan baca `tag_check` lewat CHECK migrasi 0007)          |
| `make test`                                                                 | pass kecuali `packages/core/src/http/ssrf.test.ts` (gagal sejak sebelumnya) |
| `make fmt-check lint typecheck dup-check check-docs check-comments ai-lint` | pass                                                                        |
| Layar Setelan Gate di browser                                               | belum dites: tidak menyalakan stack                                         |

**3. Needed from you**

- Putuskan saklar ini nyala atau mati untuk pilot (saran: nyala).

## 2026-12-08 · edge, web · tampilan gate untuk tablet, saklar Gate langsung

**1. Result**

- Latar halaman: truk dengan logo resmi Pertamina (SVG dari Wikimedia Commons "File:Pertamina Logo.svg").
- Loading: logo PERTA PAS berdenyut seperti bpt (`Loading` di `apps/web/src/components/perta-pas-mark.tsx`, dipakai halaman Gate).
- Merek: NEXIO diganti PERTA PAS (sidebar, login, judul tab), logo P merah-biru PERTA PAS seperti bpt, juga favicon.
- Gate: tab IN-1/OUT-1 selebar halaman, detail kendaraan jadi kotak-kotak, tombol kamera di pojok kanan atas gambar kamera.
- Gate (revisi 2): lajur masuk 3 langkah (Identifikasi, Face ID Driver, Gerbang; checklist APD di langkah Gerbang), kamera tanpa label LIVE/lajur, bingkai hijau/merah sesuai hasil, ikon kamera dicoret saat mati, panel kendaraan setinggi layar; kotak wajah kuning "Mendeteksi..." lalu hijau "Wajah terdeteksi" (edge).
- Kotak wajah di kamera tanpa tulisan "Siap (live …)"; kartu "Cocok" tanpa skor dan live.
- Gate: kendaraan selebar halaman, langkah satu baris dengan ikon status, detail di samping kamera, panel simulasi di bawah; baris Dokumen hilang bila cek dokumen mati.
- Saklar baru `live_gate` ("Alat gate sudah terpasang", migrasi 0006 diubah): mati = menu Gate langsung disembunyikan.
- Form memakai `method="post"` dan dev mengizinkan 127.0.0.1: sebelumnya di 127.0.0.1 halaman tidak hidup dan PIN terkirim di URL.
- Saklar mati = hilang di semua layar: lajur kosong membaca saklar ulang tiap 5 detik (OUT tidak lagi menampilkan "Cek keluar"), kolom Dokumen (Logbook, Perusahaan) dan GR/GI (Logbook) ikut saklar.
- Gate (revisi 3): langkah Face ID merah bila lolos tanpa awak cocok, tombol "Daftarkan wajah driver" di kotak Awak, detail dua kolom tanpa kotak menggantung, checklist sejajar kaki kamera.
- `make dev`: cache Turbopack dev dimatikan (`turbopackFileSystemCacheForDev: false` di `apps/web/next.config.ts`); cache basi dari sesi sebelumnya bikin tiap tab reload terus-terusan (halaman nyangkut di "Memuat lajur...", status "terputus").
- Keterangan langkah Kunjungan di OUT: "Kunjungan terbuka" jadi "Cek data masuk".
- Langkah Gerbang hijau begitu palang buka; tombol Masuk di login tetap mati setelah diklik; form yang memakai `useSubmit` menolak klik kedua selama simpan jalan.
- Docs: FLOW-GATE, SPEC-EDGE, SPEC-DATA, STATUS, ARCHITECTURE, DOCS-MAP, CLAUDE.md, TODO (T-47, T-49), OPEN_QUESTIONS (#19, #20).

**2. Tests**

| Check                                                   | Result                                                                                                                                                              |
| ------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `make test-edge`                                        | pass: 379 (termasuk lajur kosong ikut saklar)                                                                                                                       |
| `make test-web-db`                                      | pass: 80/80                                                                                                                                                         |
| `npx vitest run src/app/logbook`                        | pass: 2 (kolom Logbook ikut saklar)                                                                                                                                 |
| Playwright lokal 1180x820                               | pass: tombol Masuk mati setelah klik; Logbook dan Perusahaan tanpa kolom Dokumen/GR-GI                                                                              |
| `make test`                                             | pass kecuali `packages/core/src/http/ssrf.test.ts` (gagal sejak sebelumnya)                                                                                         |
| `make lint typecheck check-docs`                        | pass                                                                                                                                                                |
| Playwright lokal 768x1024, 1024x768, 1180x820, 1440x900 | pass: tanpa scroll ke samping, langkah dan detail terbaca                                                                                                           |
| `make e2e`                                              | pass: 39 (port agen palsu sementara 3198, dikembalikan); tes Supervisor di Aktivasi PC kini mengizinkan 502 karena Gate memanggil edge yang tidak ada di e2e (T-31) |

**3. Needed from you**

- Tes manual di tablet (TODO T-47); PR #21 merged ke `dev`.

## 2026-12-07 · edge, web · gate fokus: cek dokumen, muatan dan cek keluar di balik saklar

**1. Result**

- Mas Samuel: gate fokus ke siapa lewat dan kapan. Tabel `gate_settings` (migrasi 0006): `doc_check`, `cargo_check`, `exit_check`, `kir_check`, tidak ada baris = mati (bawaan).
- Masuk: RFID + plat → wajah → APD → palang; keluar: RFID + plat → kunjungan terbuka → palang. Kode alur lengkap tetap ada.
- Developer > Setelan Gate (halaman /developer/setelan-gate, API GET/PUT /api/gate-settings, audit `GATE_SETTINGS`); berlaku untuk kendaraan berikutnya.
- Menu Dokumen dan Proses disembunyikan selama saklarnya mati; tablet menyembunyikan langkah dokumen dan cek keluar, checklist hanya APD.
- Halaman Masuk: tombol tidak lagi mati saat Chrome mengisi kode dan PIN otomatis; nilai dibaca dari form saat dikirim, aturan PIN 4-8 angka dicek browser (`apps/web/src/app/login/page.tsx`).
- KIR (Abel): dimatikan dulu lewat saklar `kir_check`; KIR lewat tanggal tidak ditahan, kolom dan isian KIR di Kendaraan disembunyikan, tanggal tersimpan tetap ada.
- Docs: FLOW-GATE (diagram aktif + lengkap, draw.io), ARCHITECTURE (diagram cara kerja baru), SPEC-EDGE, SPEC-DATA, STATUS, DOCS-MAP, CLAUDE.md.

**2. Tests**

| Check                                              | Result                                                                                                                                                                                                                                                                                                                            |
| -------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `make test-edge`                                   | pass: 378 (2 skenario baru `focus_*`, 1 tes saklar KIR)                                                                                                                                                                                                                                                                           |
| `make test-web-db`                                 | pass: 80/80                                                                                                                                                                                                                                                                                                                       |
| `make test`                                        | pass kecuali `packages/core/src/http/ssrf.test.ts` (sudah gagal sebelum perubahan ini, DNS lokal)                                                                                                                                                                                                                                 |
| `make lint typecheck web-build`                    | pass                                                                                                                                                                                                                                                                                                                              |
| `make e2e`                                         | pass: 39 (port agen palsu 3199 dipakai proses lain, dijalankan di 3198 lalu dikembalikan)                                                                                                                                                                                                                                         |
| QA lokal di browser (edge + web build, DB sendiri) | pass: saklar mati semua, masuk langsung ke checklist APD lalu palang buka, keluar langsung palang buka, logbook mencatat jam masuk dan keluar; KIR habis: saklar mati lolos ke checklist dan kolom KIR hilang, saklar nyala HOLD `KIR_EXPIRED` dan kolom tampil; migrasi 0006 diturunkan lalu dinaikkan lagi; tanpa error console |

**3. Needed from you**

- Tidak ada.

**4. Next**

- Foto saat override (kolom `photo_ref` ada, belum diisi).
- Saklar lain yang perlu diatur Developer tanpa ubah kode (mis. `enforcement`).

## 2026-12-01 · edge, web · API lokal ke agen-lokasi berbahasa Inggris

**1. Result**

- Outbox API: `GET /v1/outbox/events?limit=` (`{events}`), `POST /v1/outbox/acks` (`{acknowledged}`), `POST /v1/outbox/resends` (201 `{queued}`); kode `OUTBOX_TOKEN`, `OUTBOX_TOKEN_FILE`, `OUTBOX_KIND`. Dulu serah ambil, tandai, ulang.
- Agen: web memanggil `GET /v1/agent/status` dan `POST /v1/agent/activation` `{code}` (201); field `activated, name, kind, certificate_expires_at, last_report_at, queue_size, alarms`, galat `{message}`. Route web `POST /api/pc/activation`.
- Harus naik bareng agen-lokasi versi yang sama (belum ada PC di lapangan, jadi tanpa masa transisi).
- Docs: README, SPEC-EDGE, SPEC-SYNC-BPT, STATUS.

**2. Tests**

| Check             | Result                                                                                          |
| ----------------- | ----------------------------------------------------------------------------------------------- |
| `make test-edge`  | pass: 372                                                                                       |
| `make check-docs` | pass                                                                                            |
| `make -k check`   | lokal gagal hanya di `fmt-check` (berkas lokal) dan `packages/core/src/http/ssrf.test.ts` (DNS) |

**3. Needed from you**

- [ ] Merge bareng agen-lokasi PR bahasa Inggris.

**4. Next**

- PC BPT memakai pola outbox yang sama.

## 2026-12-01 · edge · kirim ulang semua untuk identitas PC baru (PR #19)

**1. Result**

- `POST /serah/v1/ulang` menjalankan `outbox_isi_awal()`: semua baris lima tabel kontrak masuk outbox lagi dengan event_id baru, jawab `{"diantrikan": n}`. agen-lokasi (PR #7) memanggilnya sekali tiap identitas PC berubah (snag 12 gladi 2026-11-20).
- `test_api_lanes` jalan di jam `SeedClock` (mulai 2026-11-15): SPA dan LO di `edge/tests/fixtures/seed_basic.yaml` habis 2026-11-30, jadi 6 tes gagal sejak 2026-12-01.
- Docs: SPEC-EDGE.md (Serah, §8 Uplink), SPEC-SYNC-BPT.md (hand-off).

**2. Tests**

| Check              | Result                                                                                                       |
| ------------------ | ------------------------------------------------------------------------------------------------------------ |
| `make test-edge`   | pass: 372                                                                                                    |
| `make test-web-db` | pass                                                                                                         |
| `make -k check`    | fail di luar perubahan ini: format 3 berkas lokal tak ter-track, `packages/core/src/http/ssrf.test.ts` (DNS) |

**3. Needed from you**

- [ ] Review dan merge PR #19.

**4. Next**

- Uji agen + edge + cloud sekaligus setelah PR #19 dan agen-lokasi PR #7 merge.

## 2026-11-06 · edge+web · Daftar wajah terpandu ala Face ID (branch feat/guided-face-enroll)

**1. Result**

- Daftar wajah dari kamera gate terpandu: wajah awak di lingkaran (dicerminkan seperti kamera depan ponsel), cincin 60 garis yang terisi tiap foto dan tiap toleh, panah toleh, teks langkah dan petunjuk dari i18n.
- Edge (`edge/spbe_edge/vision/face/guide.py`): 5 foto lurus, lalu toleh kiri dan kanan urutan acak, oleh wajah yang sama; salah arah langsung gagal, tidak menoleh atau wajah lain gagal saat waktu habis.
- API: progres di GET /face/cameras/{lane}/capture, satu capture per lajur (409 CAPTURE_BUSY), preview polos face.mjpg?plain=true; yaw kini bertanda (lebih dari 0 = toleh ke kiri awak).
- Tiap toleh yang terhitung: ceklis dan cahaya hijau besar di lingkaran sekitar 1 detik (hanya cahaya, tanpa gerak, jadi tetap tampil saat reduced motion); ceklis tetap tampil setelah toleh terakhir.
- Kamera wajah (Uji Face ID, Gate, Gate langsung): kotak dan confidence tidak lagi digambar ke video (buram setelah JPEG diperkecil); edge mengirim posisi wajah di GET /cameras/{lane}/face (`edge/spbe_edge/vision/face/preview.py`), tablet menggambar sudut kotak dan petunjuk i18n yang tajam; garis scan saat cek, lalu kilatan ✓ hijau / ✗ merah (`apps/web/src/components/face-mark.tsx`, dipakai juga di Daftar).
- Kamera wajah = kamera tablet (ADR 0002): driver baru `browser`, kini `tablet` (`edge/spbe_edge/devices/pushed_source.py`), halaman web membuka kamera perangkat (depan/belakang, `apps/web/src/components/use-browser-camera.ts`) dan mengirim frame ke POST /cameras/{lane}/frame; satu perangkat per lajur (409 CAMERA_IN_USE); `Permissions-Policy: camera=(self)` di `apps/web/src/proxy.ts` (T-45); config dev IN-1 memakai kamera tablet.
- Hak akses (setelah gabung dengan hak akses dev): GET progres capture masuk bacaan fitur `daftar-wajah`; tanpa itu non-Developer tidak melihat panah tapi edge tetap minta toleh (WRONG_TURN).
- Docs: SPEC-EDGE §6.4 dan §7, STATUS (Daftar), OPEN_QUESTIONS #19 (kini #22).

**2. Tests**

| Check                                                                | Result                                                                                                   |
| -------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| edge: ruff check, ruff format --check, mypy (venv; uv tidak di PATH) | pass                                                                                                     |
| edge: pytest                                                         | pass: 333                                                                                                |
| `pnpm run format:check`, `pnpm run lint`, `pnpm run typecheck`       | pass                                                                                                     |
| `pnpm run test`                                                      | fail: 6 di packages/core (path logger dengan backslash di Windows, SSRF rebind); paket itu tidak diubah  |
| jscpd, check-doc-links, check-comments, check-workflows, env-example | pass                                                                                                     |
| `node scripts/ai-lint.mjs`                                           | fail: hook test butuh python3; dengan python 8 error symlink dan os.killpg Windows; .claude tidak diubah |
| `pnpm --dir apps/web run build`                                      | pass                                                                                                     |
| local-app-qa (Chrome headless, edge dengan kamera foto)              | pass: daftar penuh, toleh kiri dan kanan tampil, daftar ulang dari tabel menggulir ke panduan            |

**3. Needed from you**

- [ ] Coba di tablet dengan kamera gate asli: daftar satu awak, lalu coba salah arah dan foto di HP.

**4. Next**

- Ukur `match_threshold` dengan wajah awak asli di kamera gate (OQ #22).
- PR ke `dev`.

**Decisions**

- Template hanya dari foto lurus: template samping menaikkan FAR 3,5–4,5 kali (uji Pointing'04) tanpa menambah akurasi di gate.
- `liveness: none` (dev) juga melewati toleh, supaya alur daftar bisa diuji ujung ke ujung dengan kamera foto: folder foto yang berulang hanya kadang lolos toleh acak.
- Tanpa kedip: butuh model baru (MediaPipe Face Mesh, Apache-2.0) dan hanya sedikit menambah keamanan di atas toleh.

## 2026-11-18 · dev · make up tidak lagi menyalakan web tanpa database (PR #16)

**1. Result**

- Target baru `make db-ready`: menyalakan Postgres lokal (migrate, seed) sekali; `make up`, `make dev` dan `make prod` menjalankannya dulu dan berhenti kalau gagal, sebelum edge dan web jalan berdampingan.
- `web-start` menolak `DATABASE_URL` kosong dengan pesan jelas (dulu web jalan lalu 500 "invalid config DATABASE_URL").
- Docs: README (Run it on your computer), CLAUDE.md (make targets), entri ini.

**2. Tests**

| Check                           | Result                             |
| ------------------------------- | ---------------------------------- |
| `make db-ready` (Postgres mati) | pass: exit 0                       |
| `make web-start EDGE_PY=false`  | pass: ditolak dengan pesan, exit 2 |
| `make -n prod`                  | pass: build, db-ready, lalu -j 2   |

**3. Needed from you**

- [ ] Review dan merge PR #16.

**4. Next**

- Race aslinya belum terulang persis; kalau 500 muncul lagi, cek log make up (make logs).

## 2026-11-18 · web · Next.js 16.4.6, tambal keamanan (PR #17)

**1. Result**

- `next` 16.4.3 jadi 16.4.6: dua celah moderate (bocor cache antar root param lewat `use cache`, ditambal di 16.4.5); 16.4.3 juga menolak `next build` sekali dengan SecurityFatalError.
- Docs: entri ini; tidak ada docs lain yang menyebut versi patch Next.

**2. Tests**

| Check                           | Result                                     |
| ------------------------------- | ------------------------------------------ |
| `pnpm audit --prod`             | pass: celah Next hilang; sisa 2 bukan Next |
| `pnpm --dir apps/web run build` | pass                                       |
| `make e2e` (tanpa DB)           | pass: 22                                   |

**3. Needed from you**

- [ ] Review dan merge PR #17.

**4. Next**

- picomatch (lewat next-intl) belum punya versi tambalan; cek lagi saat ada.

## 2026-11-18 · web · hak akses per role, Aktivasi PC, make developer (branch feat/hak-akses)

**1. Result**

- Migrasi 0005: tabel `roles`, `role_permissions`, `audit_akses`; kolom role di `users` jadi FK ke `roles`; role ADMIN, HQ, REGION dihapus.
- `apps/web/src/lib/features.ts` jadi daftar fitur; hak tiap role dibaca dari DB (Lihat = halaman + baca, Ubah = juga tulis). Halaman terlarang dialihkan ke halaman pertama yang boleh.
- API roles + matriks izin, halaman Hak Akses dan Peran di menu Developer (hanya Developer).
- Aturan Petugas: ganti role hanya Developer, `LAST_DEVELOPER`, `STAFF_ABOVE_YOU`, `ROLE_NOT_ALLOWED`.
- `make developer` membuat Developer pertama (`apps/web/tools/developer-pertama.mjs`, PIN tersembunyi, tercatat di `audit_akses`).
- `SUPERVISOR_PIN` default `123456` (sementara, T-42).
- Aktivasi PC: route status dan aktivasi di /api/pc dan halaman Aktivasi PC (Developer) dengan foto QR (`jsqr`); web memanggil agen-lokasi di loopback (`AGEN_URL`, `AGEN_TOKEN_FILE`), bukan lewat edge.
- e2e mode DB: `E2E_DB`, Postgres di e2e/.pgtest (dibuat saat tes), job `e2e` di workflow python, rute `POST /test-only/developer`.
- Docs: PROGRESS, STATUS, CLAUDE.md, README, CONTRIBUTING, ARCHITECTURE, SPEC-EDGE, SPEC-DATA, skill `local-app-qa`.

**2. Tests**

| Check              | Result                                                                |
| ------------------ | --------------------------------------------------------------------- |
| `make test-edge`   | pass: ruff, mypy 103 files, pytest 371 passed                         |
| `make test-web-db` | pass: 79 tests (13 files)                                             |
| `make e2e`         | pass: 37 tests (desktop + mobile, termasuk hak-akses dan aktivasi-pc) |
| `make web-build`   | pass (setelah satu kali berhenti di anjuran upgrade Next, diulang)    |
| `make test`        | 323 pass, 1 gagal: tes ssrf rebind (gagal lama, bukan dari perubahan) |
| `make ai-lint`     | pass                                                                  |

**3. Needed from you**

- [ ] Migrasi 0005 berhenti bila masih ada akun ADMIN, HQ atau REGION: pindahkan role akun itu dulu.
- [ ] Aktivasi PC butuh agen-lokasi branch feat/agen-loket sudah di-merge dan terpasang di PC.
- [ ] Next 16.4.3 punya peringatan keamanan saat build: naik versi atau tidak, keputusan pemilik.

**4. Next**

- Merge feat/hak-akses, lalu `make developer` di PC pilot.
- Ganti default `SUPERVISOR_PIN` (T-42).
- Uji Aktivasi PC dengan agen-lokasi asli di tablet.

**Decisions**

- PIN default `123456` untuk Supervisor pertama tetap dipakai sementara, diganti sebelum dipakai di lokasi (T-42).
- Skrip `make developer` ada di `apps/web/tools/`, bukan `apps/web/scripts/`, karena `scripts/` dimiliki template.

## 2026-11-17 · sync · Lima jenis ke bpt + nama pengemudi (branch feat/kirim-ringkas)

**1. Result**

- Migrasi 0004: outbox tinggal lima tabel (visits, overrides, vehicles, companies, documents); crews, transactions, unloading_params, qc_samplings tidak lagi masuk outbox, baris belum terkirimnya ditandai terkirim (tidak pernah keluar PC). Keputusan Abel 2026-11-17, kontrak bpt §11.
- Visit membawa `driver_name` = `crews`.`name` awaknya (dipotong 100 karakter, `<` `>` dan karakter kontrol dibuang, null kalau kosong): satu-satunya data awak ke cloud.
- `serah`.`KINDS` dan pengirim dev `kirim_bpt`.`JENIS` jadi lima; header gerbang dev jadi `X-BPT-Gerbang-Perangkat` (nama bpt sejak v0.0.33).
- Docs: SPEC-SYNC-BPT (mirror kontrak §11, schema `driver_name`), SPEC-DATA, SPEC-EDGE §8, ARCHITECTURE.

**2. Tests**

| Check                                                                                                         | Result                                                                                    |
| ------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| `make test-edge`                                                                                              | pass: ruff, mypy 101 files, pytest 358 passed, 11 skipped                                 |
| `uv run pytest tests/test_migration_0004.py tests/test_outbox.py tests/test_kirim_bpt.py tests/test_serah.py` | pass: 45                                                                                  |
| `make test-web-db`                                                                                            | 40 lulus, 1 gagal: timeout 5 s di sign-in.int (tidak disentuh, CPU penuh), 2x berbeda tes |

**3. Needed from you**

- [ ] Deploy bpt v0.0.34 (cloud) dulu sebelum 0004 sampai ke PC SPBE: cloud lama menolak `driver_name` (`field-asing`).

**4. Next**

- Ganti agen-lokasi (kalau punya peta jenis sendiri) ke lima jenis.

**Decisions**

- Nama pengemudi dibersihkan di SQL outbox, bukan ditolak: nama awak lama yang mengandung `<`/`>` tidak boleh membuat seluruh visit dikarantina di cloud.

## 2026-11-16 · web · Rentang parameter bongkar tampil di form Proses (branch fix/rentang-bongkar)

**1. Result**

- Form bongkar skid tank menampilkan catatan rentang per kolom (level 0-100 %, tekanan 0-50 kg/cm², suhu -20 sampai 80 °C, cermin `LIMIT` di `apps/web/src/server/visits.ts`); kolom di luar rentang merah (`aria-invalid`, class `field-note bad`) dan Simpan nonaktif. Kunci pesan `range` dan `outOfRange` (grup `process`) di id.json dan en.json. Dulu suhu 81 cuma dapat "Isian belum lengkap atau tidak valid" tanpa tahu kolom mana.
- Docs: STATUS (Proses); TODO T-43 (alamat LAN mini PC tetap, diatur dari app, Abel 2026-11-17) dan T-44 (catatan rentang untuk berat sampel QC).

**2. Tests**

| Check                        | Result      |
| ---------------------------- | ----------- |
| `npx tsc --noEmit -p .`      | lulus       |
| `npx eslint` (unloading.tsx) | lulus       |
| `make web-build`             | lulus       |
| tampilan di browser          | belum dites |

**3. Needed from you**

- [ ] Restart `make prod`, isi suhu 81 di Isi bongkar: kolom merah, Simpan nonaktif.

**4. Next**

- Catatan rentang yang sama untuk berat sampel QC (maks 100 kg).

## 2026-11-16 · web · Pilihan tag di panel gate tetap terpilih (branch fix/gate-tag-select)

**1. Result**

- Dropdown "pilih tag" di panel perangkat gate dulu selalu kembali ke kosong setelah dipilih; sekarang tag yang dipilih tetap tampil sampai dibaca atau EPC diketik manual (`apps/web/src/app/gate/_parts/device-panel.tsx`).
- Docs: tidak ada yang perlu, perilaku layar tidak dijelaskan di docs.

**2. Tests**

| Check        | Result |
| ------------ | ------ |
| `make check` | lulus  |

**3. Needed from you**

- [ ] Klik tes di halaman Gate: pilih tag, pastikan dropdown tetap menunjukkan tag itu.

**4. Next**

- Nothing.

## 2026-11-16 · tooling · Port bawaan proses edge 8011 (branch fix/edge-port-8011)

**1. Result**

- Port bawaan proses edge pindah dari 8001 ke 8011 (`project.mk`, `tools/dev.py`, `tools/stack.py`, `EDGE_PROCESS_URL` di schema config dan `.env.example`): bench bpt di Mac dev memakai `*:8001`, jadi `make up` polos dulu bentrok. Sekarang cukup `make up`.
- Docs: README, STATUS.

**2. Tests**

| Check                                   | Result                                          |
| --------------------------------------- | ----------------------------------------------- |
| `make up`, `make status`, curl web/edge | lulus: web 200 di 8010, health edge 200 di 8011 |

**3. Needed from you**

- [ ] Kalau file env lokal kamu mengisi EDGE_PROCESS_URL dengan port 8001, ganti ke 8011 (`make up` sendiri sudah mengisinya).

**4. Next**

- Nothing.

## 2026-11-16 · tooling · `make up` menjalankan build produksi web (branch chore/make-up-prod)

**1. Result**

- `make up` sekarang `next build` lalu `next start` (target baru `make prod` = `web-build` + `edge-dev` + `web-start`); `make up DEV=1` tetap `next dev` dengan live reload.
- `tools/stack.py up --target dev|prod`; batas tunggu siap naik ke 480 detik karena `next build` lama di cold start.
- Docs: README (Run it on your computer), CLAUDE.md §3.

**2. Tests**

| Check                                              | Result                                                                                        |
| -------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| `make up EDGE_PROCESS_PORT=8011`, lalu `make down` | lulus: web build terlayani di http://localhost:8010/ (port 8001 dipakai bench bpt di Mac ini) |
| `make check`                                       | lulus (lint, format, typecheck, test, build)                                                  |

**3. Needed from you**

- Nothing.

**4. Next**

- Setelah ubah kode web: `make down` lalu `make up` lagi (atau pakai `make up DEV=1`).

## 2026-11-14 · edge · Outbox lengkap untuk cloud bpt dan serah ke agen-lokasi (branch feat/outbox-bpt)

**1. Result**

- Migrasi 0003: kolom seq di `outbox`, trigger DB di sembilan tabel kontrak menulis baris outbox berbentuk `data` kontrak (web, edge, api/face.py, seed ikut tanpa kode tambahan) dan mengisi `updated_at = clock_timestamp()`; baris lama diisi sekali berurutan companies sampai qc_samplings. `attempts`, `gate_events`, `checklists` tidak masuk outbox lagi.
- Teks bebas menolak `< > " ' & \`` (`UNSAFE_TEXT`) di edge dan web; override mencatat petugasnya.
- Serah /serah/v1/ambil dan /tandai di `127.0.0.1:8471` (`edge/spbe_edge/serah.py`, `kind` = nama tabel, `KINDS`), server kedua di proses `spbe-edge` (port API edge terpisah), token dari file 0600 (dev: .devdata/serah-token).
- Pengirim dev python -m spbe_edge.sync.kirim_bpt (hanya pustaka standar): memetakan nama tabel ke `jenis` kontrak, `tandai` hanya `baru` dan `sudah`, berhenti di kode sementara; kind tak dikenal dilewati tanpa ack dan dihitung (`lewati`).
- Catatan yang ditunda dari review: tidak ada guard `BEFORE DELETE` (hapus lunak saja), `outbox_waktu` IMMUTABLE padahal STABLE (tidak berdampak), `kind` tersimpan tak dikenal = `ambil` 503 (bug kode saja); semuanya di TODO T-40.
- Docs: SPEC-EDGE §1, §4.3, §7, §8, SPEC-DATA, SPEC-SYNC-BPT (hand-off: `kind` = nama tabel), ARCHITECTURE, README, TODO (T-33 selesai, T-24 dan T-40).

**2. Tests**

| Check                                                                     | Result                                                                                         |
| ------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| `make test-edge`                                                          | pass: 358 test (8 untuk pengirim)                                                              |
| `vitest run packages/core/src/http/ssrf.test.ts -t "rebinds to loopback"` | gagal juga di `dev` (worktree bersih): `UNAVAILABLE` bukan `VALIDATION`; bukan dari branch ini |
| langkah 4 Task 5 (ujung ke ujung dengan bpt, lihat di bawah)              | lulus: run 1 `baru=16 sudah=0 tolak=0`, run 2 `baru=0 sudah=0 tolak=0`, Kendaraan SPBE 4       |

Bukti ujung ke ujung (2026-11-14, bpt branch feat/spbe-kirim, cloud.localhost mode sumber): folder CA perangkat dari `tools/ca_perangkat.sh root` + `turunan` plus `gerbang_mesin`, lalu `bpt.perangkat._uji_siapkan`, `bpt.spbe.siapkan_uji` (SPBE `UJI-OUTBOX`, MOR 3), outbox dev (data seed: 2 perusahaan, 4 kendaraan, 6 awak, 2 dokumen, 1 kunjungan, 1 override; semua belum terkirim) dikirim `python -m spbe_edge.sync.kirim_bpt --serah http://127.0.0.1:8471 --bpt http://<IP LAN>:8001 --host cloud.localhost --token-file <spbe.key> --gerbang-file <gerbang_mesin> --sertifikat-file <PEM> --sekali`. Run 1 `baru=16 sudah=0 tolak=0`, run 2 `baru=0 sudah=0 tolak=0`, outbox belum terkirim 0, `frappe.client.get_count` Kendaraan SPBE `UJI-OUTBOX` = 4. Run ini hanya mengirim 16 baris seed: PIN supervisor tidak diketahui, jadi dua baris (perusahaan dan kendaraan) yang di rencana dibuat lewat web dilewati. Run live memakai PEM yang di-unescape dengan tangan; jalur file yang sudah di-escape hanya dicakup test unit. Setelah itu `bpt.perangkat._uji_bersihkan`: "2 PC dihapus, 2 SPBE dihapus, konfig dipulihkan". Temuan: (1) file sertifikat (akhiran .sertifikat) dari `siapkan_uji` sudah di-escape, pengirim dulu meng-escape dua kali; sekarang di-unescape dulu (test baru). (2) `make dev` tanpa `EDGE_PROCESS_PORT` mengikat edge ke `127.0.0.1:8001` dan membayangi bench bpt (`*:8001`) untuk alamat 127.0.0.1, jadi bukti ini memakai IP LAN.

**3. Needed from you**

- [ ] Sebelum agen pertama jalan di PC yang sudah punya data: cari teks tersimpan berisi `<` atau `>` di kolom teks sembilan tabel (mis. `SELECT code, name FROM companies WHERE name ~ '[<>]'`, ulangi per kolom teks) dan betulkan lewat form; cloud menolaknya selamanya (`teks-tidak-aman`).
- [x] Bukti ujung ke ujung dengan bpt (rencana Task 5 langkah 4): lulus, tabel di atas. Jalankan edge dengan `EDGE_PROCESS_PORT=8011` di Mac yang juga menjalankan bench bpt.

**4. Next**

- `agen-lokasi` (Fase 3) memakai serah ini.

**Decisions**

- Serah memberi `kind` = nama tabel (bukan `jenis`): pemetaan ke kontrak ada di agen, jadi serah tidak bergantung pada kontrak.

## 2026-11-06 · web · Tombol nyala/mati kamera di Gate (branch fix/gate-camera-switch)

**1. Result**

- Gate (saat cek wajah) sekarang punya tombol _Matikan/Nyalakan kamera_ yang sama dengan Uji Face ID: `apps/web/src/app/gate/_parts/lane-panel.tsx` memakai `CameraSwitch` dan `toggle` dari `useFaceCamera`.
- PR #2 sampai #6 sudah masuk `dev` (merge commit 885cd8e).
- Docs: STATUS (kamera wajah).

**2. Tests**

| Check                                 | Result                                                                          |
| ------------------------------------- | ------------------------------------------------------------------------------- |
| `fnm exec --using=26.12.1 make check` | pass: 277 test (2 tes eslint sempat timeout saat CPU sibuk, lulus saat diulang) |

**3. Needed from you**

- Nothing.

**4. Next**

- T-39: trusted proxy untuk `X-Forwarded-For`.

## 2026-11-06 · web · Batas login hanya hitung PIN salah, plus batas per IP (T-37, branch fix/login-rate-limit-failed-only)

**1. Result**

- `apps/web/src/server/sign-in.ts`: hanya PIN salah yang dihitung, 5 per kode dan 20 per IP per 5 menit; PIN benar menghapus hitungan kodenya. Login yang benar tidak lagi ikut mengunci. Percobaan dihitung sebelum PIN dicek (lalu ditarik bila benar), jadi tebakan paralel tidak lolos semua.
- `apps/web/src/server/failure-limit.ts` (baru): penghitung gagal per kunci di memori; `apps/web/src/platform/rate-limit.ts` milik template, jadi tidak diubah.
- IP = alamat terakhir `X-Forwarded-For` (`clientIp`); tanpa header (belum ada reverse proxy) batas IP tidak dipakai, supaya semua klien tidak berbagi satu hitungan.
- Pesan `TOO_MANY_TRIES` tidak lagi menyebut "kode ini".
- Docs: SPEC-EDGE (tabel route web), STATUS, TODO (T-37 keluar).

**2. Tests**

| Check                                       | Result                 |
| ------------------------------------------- | ---------------------- |
| `fnm exec --using=26.12.1 make test-web-db` | pass: 8 file, 34 test  |
| `fnm exec --using=26.12.1 make check`       | pass: exit 0, 277 test |

**3. Needed from you**

- Nothing.

**4. Next**

- Ganti PIN (`apps/web/src/server/staff-admin.ts`) masih menghitung semua percobaan, termasuk yang benar; risikonya kecil karena per petugas yang sudah masuk.

## 2026-11-06 · docs · Docs basi dibetulkan (T-36, branch docs/stale-status-docs)

**1. Result**

- `docs/STATUS.md`: GitHub Actions sudah ada (M0), halaman disajikan web app Next.js (14 halaman, bukan "tablet"), Cara menjalankan menyebut `SUPERVISOR_PIN` dan langkah `torch` di `make models`, jumlah test web 272.
- `tools/dev.py`: docstring pakai `make edge-dev` dan path Mac/Linux, port bawaan 8001 sama dengan Makefile.
- `CLAUDE.md`: logging edge = modul `logging` standar, bukan `structlog`.
- Docs: entri ini, TODO (T-36 keluar), OPEN_QUESTIONS #18 (SPEC-EDGE masih menyebut `structlog`, spec tidak diubah).

**2. Tests**

| Check                                 | Result                      |
| ------------------------------------- | --------------------------- |
| `fnm exec --using=26.12.1 make check` | pass: exit 0, 272 unit test |

**3. Needed from you**

- [ ] Jawab OQ #18: tetap `logging` standar atau pindah ke `structlog`.

**4. Next**

- T-37: batas login hanya hitung yang gagal.

## 2026-11-06 · web · HOLD SIM kadaluarsa tanpa "Ulangi cek wajah" (T-38, branch fix/license-expired-no-face-retry)

**1. Result**

- Gate: tombol "Ulangi cek wajah" hanya untuk HOLD yang diterima edge (`canRetryFace` di `apps/web/src/app/gate/_parts/steps.ts`, sama dengan `lane_in.FACE_HOLDS`); `LICENSE_EXPIRED` tetap tampil di langkah Wajah awak, dengan Izinkan dan Tolak saja.
- Test unit `canRetryFace` di `apps/web/src/app/gate/_parts/steps.test.ts`.
- Docs: entri ini, TODO (T-38 keluar, catatan edge uji di T-31).

**2. Tests**

| Check                                                           | Result                                                                                                                        |
| --------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| `fnm exec --using=26.12.1 make check`                           | pass: exit 0, 272 unit test (42 file)                                                                                         |
| `fnm exec --using=26.12.1 make e2e`                             | pass: 22 test (desktop + mobile)                                                                                              |
| skrip Playwright ke build lokal + edge uji (skill local-app-qa) | pass: NO_ENROLLED_CREW tampil tombol, retry-face 200; LICENSE_EXPIRED tanpa tombol, Izinkan ke CHECKLIST; tanpa error console |
| `make test-edge`                                                | not run: kode edge tidak berubah                                                                                              |

**3. Needed from you**

- [ ] Merge PR #2, #3, lalu PR branch ini (ditumpuk di atas #3).

**4. Next**

- T-36: betulkan docs yang basi.
- T-37: batas login hanya hitung yang gagal.

## 2026-11-06 · repo · make check hijau di Mac (T-35, branch fix/eslint-ignore-remember)

**1. Result**

- ESLint mengabaikan .remember/ (file sementara plugin remember); ESLint tidak membaca `.gitignore`.
- Folder lokal tablet/ (sisa build tablet lama: .next, node_modules, out) dan .vitest/ (laporan tes JSON dari run manual) dipindah keluar repo, atas persetujuan pemilik.
- T-39 selesai: chore/make-targets di-commit dan dibuka sebagai PR #2 ke `dev`; branch ini ditumpuk di atasnya (merge #2 dulu).
- Docs: entri ini dan TODO (T-35, T-39 keluar).

**2. Tests**

| Check                                   | Result                                                      |
| --------------------------------------- | ----------------------------------------------------------- |
| `fnm exec --using=26.12.1 make check`   | pass: exit 0, 271 unit test (42 file), ai-lint ok, build ok |
| `make test-edge`, `make e2e`, `make ci` | not run: tidak ada kode edge atau alur web yang berubah     |

**3. Needed from you**

- [ ] Review dan merge PR #2, lalu PR branch ini.

**4. Next**

- T-38: tombol "Ulangi cek wajah" untuk HOLD `LICENSE_EXPIRED`.
- T-36: betulkan docs yang basi.

## 2026-11-05 · repo · Perintah harian make setup/up/down (PR #2)

**1. Result**

- `project.mk`: `make up`, `down`, `status`, `logs`, `reset`, sama gaya dengan erp-internal dan bpt; kerjanya di `tools/stack.py` (stdlib, Mac dan Windows), log di .devdata/dev.log, pid di .devdata/dev.pid.
- `make setup` di luar CI (tanpa env CI) juga menjalankan `edge-install` dan `models`; CI tetap hanya pnpm. Makefile (milik template) tidak diubah.
- `make down` mematikan web + edge yang dinyalakan `make up`, lalu Postgres lokal (dipakai bareng `make dev` di terminal lain).
- Docs: README (bagian Run it on your computer, Quick start, repo map), CLAUDE.md Commands, docs/STATUS.md Cara menjalankan, skill new-worktree; agen docs-sweep dijalankan dan temuannya dibetulkan.

**2. Tests**

| Check                                                                            | Result                                                                                                        |
| -------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| worktree uji: `make setup`, `make up/status/down/reset` di port 8020/8002        | pass: siap dalam satu kali up, down bersih (port kosong), reset batal dan ya jalan                            |
| `uv run ruff check`, `ruff format --check`, `mypy --strict` untuk tools/stack.py | pass                                                                                                          |
| `fnm exec --using=26.12.1 make -k check`                                         | fail: hanya tablet/out/ dan .remember/tmp/last-ndc.ts (T-35); 271 unit test, ai-lint, check-docs, build lulus |
| `make logs`                                                                      | not run: mengikuti log terus sampai Ctrl+C                                                                    |

**3. Needed from you**

- [ ] Jawab T-35: boleh hapus folder tablet/ lokal?
- [ ] Setuju commit + PR chore/make-targets ke `dev` (PROGRESS/TODO ini ikut dev, jangan ikut commit branch ini).

**4. Next**

- Commit file branch ini saja: `project.mk`, `tools/stack.py`, README.md, CLAUDE.md, docs/STATUS.md, skill new-worktree; lalu PR ke `dev`.
- T-35, lalu `make check` hijau.
- Di Mac pakai Node 26.12.1 (`fnm use`): di Node 24 test SSRF di packages/core gagal.

## 2026-11-05 · repo · Naskah demo 6 Nov dan cek update dev

**1. Result**

- Branch dev di origin tidak berubah sejak entri di bawah (masih 27a8acf); tidak ada kode yang diubah.
- Naskah demo untuk 6 Nov 2026 (persiapan, skenario klik per klik, HOLD, fitur per halaman, cara kerja, data contoh, jebakan) dipublish sebagai artifact privat https://claude.ai/artifact/BmzuhR7ps23Yu3kgSCHyJB, disusun dari `apps/web/src/app/gate/_parts/`, `edge/spbe_edge/orchestrator/`, `edge/config.dev.yaml` dan edge yang jalan.
- Temuan: HOLD `LICENSE_EXPIRED` menampilkan "Ulangi cek wajah", tapi edge menolaknya (T-38).
- Data dev di Mac: AMT-003 Abel satu-satunya crew dengan wajah (5 template); video uji ANPR (mobilspbejalan.mp4, lokal, tidak di git) tidak ada, jadi halaman Plat kosong dan gate memakai tag (catatan ANPR_MISS).
- Docs: entri ini dan TODO (T-38 baru).

**2. Tests**

| Check                                      | Result                              |
| ------------------------------------------ | ----------------------------------- |
| `curl -s http://127.0.0.1:8001/api/health` | pass: db true, kamera IN-1 true     |
| `curl` ke preview MJPEG ANPR lajur IN-1    | fail: 200 tapi 0 byte dalam 4 detik |
| `make check`, `make test-edge`             | not run: tidak ada kode yang diubah |

**3. Needed from you**

- [ ] Sebelum demo: bikin SPA/LO baru setelah latihan (dokumen bawaan jadi CONSUMED begitu kendaraannya keluar), daftarkan wajah ke DRV-001 kalau mau demo truk agen.
- [ ] Jawab: boleh hapus folder tablet/ lokal (T-35)?

**4. Next**

- T-38: tombol "Ulangi cek wajah" untuk HOLD `LICENSE_EXPIRED`.
- T-35: `make check` hijau di Mac.
- T-36: betulkan docs yang basi.

## 2026-11-05 · repo · Cek branch dev di Mac dan cara menjalankannya

**1. Result**

- Branch `dev` (27a8acf, PR #1) dipetakan di MacBook: edge, web, CI dan docs; tidak ada kode yang diubah. T-1 selesai: dev di remote = 27a8acf, branch backup sudah tidak ada.
- Edge crash saat start karena edge/models/minifasnet_fused.onnx belum ada (langkah ke-2 `make models`, export lewat torch); sesudah `make models` edge hidup (`GET /api/health`: db dan kamera IN-1 ok, 4 crew seed).
- Login pertama butuh `SUPERVISOR_PIN` karena seed tidak punya petugas: `SUPERVISOR_PIN=<pin> make dev`, masuk sebagai SPV-001 di http://localhost:8010.
- `make dev` aman di run pertama: `$(shell tools/dev.py url)` milik web-dev selesai sebelum edge-dev mulai (dicek dengan Makefile kecil). Dua `tools/dev.py` barengan di folder data baru tetap crash di alembic (duplicate `alembic_version`).
- Docs: entri ini dan TODO (T-1 keluar, T-35 sampai T-37 baru, catatan di T-23).

**2. Tests**

| Check                          | Result                                                                                                                                                                                                                                       |
| ------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `make test-edge`               | pass: ruff, mypy, 318 test                                                                                                                                                                                                                   |
| `make test-web-db`             | pass: 31 test (8 file)                                                                                                                                                                                                                       |
| `make -k check` (Node 26.12.1) | fail: fmt-check, lint, dup-check, hanya karena tablet/ untracked dan .remember/tmp/last-ndc.ts (T-35); typecheck, 271 unit test (95,12% statements), check-docs, check-comments, check-workflows, check-env-example, ai-lint, web-build pass |
| `make e2e`, `make ci`          | not run: tidak diminta; butuh Chromium Playwright dan Docker                                                                                                                                                                                 |

**3. Needed from you**

- [ ] Hentikan `make dev` yang lama, jalankan lagi dengan `fnm use` lalu `SUPERVISOR_PIN=<pin> make dev`, masuk sebagai SPV-001.
- [ ] Setujui T-35 (hapus tablet/ lokal, abaikan .remember/ di ESLint) supaya `make check` hijau.

**4. Next**

- T-35: `make check` hijau di Mac.
- T-36: betulkan docs yang basi (STATUS, docstring `tools/dev.py`).
- T-37: batas login yang bisa mengunci SPV-001.

## 2026-11-05 · web · Nama aplikasi NEXIO SPBE Gate

**1. Result**

- Merek di menu samping jadi tiga baris setinggi logo: NEXIO (kecil, warna brand), SPBE Gate, nama site (SPBE-DEMO); judul tab browser NEXIO SPBE Gate.
- Docs: tidak ada yang menyebut nama tampilan aplikasi selain entri ini.

**2. Tests**

| Check                             | Result                                         |
| --------------------------------- | ---------------------------------------------- |
| Chrome headless di build produksi | pass: judul tab, merek di menu (terang, gelap) |
| lint, format, test locale         | pass                                           |

**3. Needed from you**

- [ ] Logo "SG" tetap; ganti bila NEXIO punya logo sendiri.

**4. Next**

- Nothing.

## 2026-11-05 · web · Mode gelap dan terang, halaman Akun

**1. Result**

- Mode gelap dan terang: setiap token warna punya pasangan gelap (`light-dark()`); tombol matahari/bulan di header, pilihan Ikuti sistem / Terang / Gelap di Akun; disimpan per perangkat (cookie `theme`, dibaca saat render, tanpa kedip). Latar skid tank diredupkan di mode gelap.
- Halaman Akun (/akun, dari nama petugas di header, semua peran): profil, tampilan, ganti PIN sendiri lewat `PUT /api/auth/pin` (PIN lama dicek dengan argon2, 422 `CURRENT_PIN_WRONG`, 5 percobaan per 5 menit).
- Docs: STATUS (Akun dan tampilan, peran), SPEC-EDGE §7 (route, peran).

**2. Tests**

| Check                                                       | Result                                                                                    |
| ----------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| `make test-web-db`                                          | pass: 31 test (ganti PIN sendiri: PIN lama salah ditolak, benar mengganti)                |
| `vitest` access                                             | pass: gate keeper boleh /akun dan PUT /api/auth/pin                                       |
| Chrome headless (Playwright, skrip lokal) di build produksi | pass: tombol gelap/terang, tetap sesudah muat ulang, Ikuti sistem, PIN lama salah ditolak |
| lint, typecheck, format, jscpd, komentar, docs, web build   | pass                                                                                      |

**3. Needed from you**

- [ ] Review di http://localhost:8010 (tombol matahari/bulan di header, nama Anda membuka Akun).

**4. Next**

- Tampilan disimpan per perangkat; simpan per akun bila petugas berpindah tablet.

## 2026-11-05 · web · Nama halaman Face ID

**1. Result**

- Absen jadi Uji Face ID (judul Uji Face ID Driver): halaman untuk menguji pengenalan wajah driver. Daftar jadi Daftar Face ID Driver. Rute tetap / dan /daftar.
- Docs: STATUS, TODO (T-5, T-13, T-14).

**2. Tests**

| Check                                  | Result                                  |
| -------------------------------------- | --------------------------------------- |
| Chrome headless di build produksi      | pass: label menu dan judul halaman baru |
| lint, format, komentar, docs, test web | pass                                    |

**3. Needed from you**

- [ ] T-5: apakah hasil Uji Face ID perlu dicatat, sekarang fungsinya untuk menguji?

**4. Next**

- Nothing.

## 2026-11-05 · web · Gate langsung (tanpa simulasi)

**1. Result**

- Halaman baru Gate langsung (/gate-langsung, menu Operasional): lajur yang sama dengan Gate, tanpa panel simulasi perangkat; gate keeper boleh membukanya.
- Satu komponen untuk keduanya: `apps/web/src/app/gate/_parts/gate-view.tsx` (dengan atau tanpa simulasi); data kendaraan untuk simulasi tag hanya dimuat di Gate.
- Docs: STATUS (Gate dan Gate langsung, peran).

**2. Tests**

| Check                                                       | Result                                                     |
| ----------------------------------------------------------- | ---------------------------------------------------------- |
| `vitest` access                                             | pass: gate keeper boleh membuka /gate-langsung             |
| Chrome headless (Playwright, skrip lokal) di build produksi | pass: Gate langsung tanpa panel simulasi, Gate masih punya |
| lint, typecheck, format, jscpd, komentar, docs, web build   | pass                                                       |

**3. Needed from you**

- [ ] Review di http://localhost:8010/gate-langsung; putuskan apakah gate keeper langsung masuk ke halaman ini sesudah login (sekarang ke Gate).

**4. Next**

- Driver alat asli (M7) supaya Gate langsung bergerak tanpa simulasi.

## 2026-11-05 · web · Truk agen seperti di video gate

**1. Result**

- Halaman Truk agen menggambar truk agen seperti di video gate: kabin _cab-over_ merah, bak besi merah dengan kerangkeng tinggi, spanduk hijau, tanda gas, rel pengaman kuning; tabung hijau yang terlihat dari samping mengikuti jumlah muatan (`cylinderSlots`, baris terdekat).
- Gradien bersama di `apps/web/src/components/load/rig-paints.tsx`; gambar 3D lama, isi `apps/web/src/components/load/scene.tsx` selain `usePictureId`, dan gaya CSS-nya dihapus.
- Docs: STATUS (Truk agen).

**2. Tests**

| Check                                                       | Result                                                             |
| ----------------------------------------------------------- | ------------------------------------------------------------------ |
| Chrome headless (Playwright, skrip lokal) di build produksi | pass: 0/10/140/150/560 tabung tampil 0/1/14/15/56; Skid tank tetap |
| lint, typecheck, format, jscpd, komentar, docs, web build   | pass                                                               |

**3. Needed from you**

- [ ] Review tampilan di http://localhost:8010/truk-agen (Ctrl+Shift+R).

**4. Next**

- Halaman Gate tanpa panel simulasi.

## 2026-11-05 · web · Halaman Skid tank memakai truk latar

**1. Result**

- Gambar di halaman Skid tank diganti dengan skid tank gaya latar: traktor _cab-over_ merah, tangki putih bulat dengan LPG merah, trailer tiga gandar; isi LPG terlihat lewat jendela di tengah tangki dan naik sesuai liter.
- Traktor di `apps/web/src/components/load/tractor.tsx`; kabin putih bergaris, gradien dan gaya CSS gambar lama yang tak terpakai dihapus (Truk agen tidak berubah).
- Docs: STATUS (Skid tank).

**2. Tests**

| Check                                                       | Result                                                     |
| ----------------------------------------------------------- | ---------------------------------------------------------- |
| Chrome headless (Playwright, skrip lokal) di build produksi | pass: Skid tank 0/75/100 %, Truk agen, tanpa console error |
| lint, typecheck, format, jscpd, komentar, docs, web build   | pass                                                       |

**3. Needed from you**

- [ ] Review tampilan di http://localhost:8010/skid-tank (Ctrl+Shift+R).

**4. Next**

- Truk agen dengan gaya yang sama, kalau diinginkan.

## 2026-11-05 · web · Tabel: cari, urut, halaman

**1. Result**

- Setiap tabel (Kendaraan, Perusahaan, Petugas, Dokumen, Daftar, Proses, Logbook, Plat) punya kotak cari, urut per kolom (naik, turun, lalu urutan asal; `aria-sort`), halaman dengan nomor, dan pilihan 10/25/50 baris; kaki tabel menulis "1–10 dari 23".
- Satu sumber: `apps/web/src/lib/arrange.ts` (cari, urut, potong halaman; dites) dan `apps/web/src/lib/use-table.ts`; `DataTable` merender toolbar, judul kolom dan kaki tabel.
- Panel lebih transparan (putih 72%) agar latar terlihat.
- Docs: STATUS (kerangka halaman).

**2. Tests**

| Check                                                       | Result                                                           |
| ----------------------------------------------------------- | ---------------------------------------------------------------- |
| `vitest` arrange                                            | pass: 4 test                                                     |
| Chrome headless (Playwright, skrip lokal) di build produksi | pass: 12 cek cari/urut/halaman + 35 data master + 21 operasional |
| lint, typecheck, format, jscpd, komentar, docs, web build   | pass                                                             |

**3. Needed from you**

- [ ] Review tampilan di http://localhost:8010 (Ctrl+Shift+R).

**4. Next**

- Filter per kolom (mis. status, jenis) bila dibutuhkan.

## 2026-11-05 · web · Latar: skid tank seperti foto acuan, di tengah

**1. Result**

- Skid tank di latar digambar ulang mengikuti foto acuan pemilik: traktor _cab-over_ merah, tangki putih dengan tulisan LPG merah di _semi-trailer_ tiga gandar, tangga dan _walkway_; tangki timbun LPG samar di belakangnya. Logo dan nama merek tidak digambar.
- Posisi di tengah bawah area konten (digeser setengah lebar menu samping); di halaman Masuk dan ponsel di tengah layar.
- Docs: STATUS (kerangka halaman).

**2. Tests**

| Check                                                                         | Result                                     |
| ----------------------------------------------------------------------------- | ------------------------------------------ |
| Chrome headless di build produksi (Masuk, Dokumen, Kendaraan, Proses, ponsel) | pass: latar di tengah, tanpa console error |
| format, check-docs, web build                                                 | pass                                       |

**3. Needed from you**

- [ ] Review tampilan di http://localhost:8010 (Ctrl+Shift+R).

**4. Next**

- Logo resmi di tangki, kalau ada izin dan file resminya.

## 2026-11-05 · web · Tabel ringkas seperti NextAdmin/TailAdmin

**1. Result**

- Aksi per baris di balik satu tombol ⋯ (popover bawaan browser, menempel di bawah tombolnya; tertutup lewat pilihan, Esc atau klik di luar). Proses dan Logbook tetap satu tombol kecil.
- Ukuran mengikuti referensi: teks sel 14 px, judul kolom 12 px huruf biasa, sel 12×16 px, badge 12 px, plat kecil; kepala kartu berisi judul + keterangan, tombol + Tambah berikon, tabel penuh selebar kartu. Baris Kendaraan 59 px (sebelumnya sekitar 115 px).
- Logbook: alasan tahan jadi teks kecil di bawah badge hasil.
- Docs: STATUS (kerangka halaman).

**2. Tests**

| Check                                                       | Result                                                          |
| ----------------------------------------------------------- | --------------------------------------------------------------- |
| Chrome headless (Playwright, skrip lokal) di build produksi | pass: 35 cek data master (termasuk menu ⋯) + 21 cek operasional |
| lint, typecheck, format, jscpd, komentar, docs, web build   | pass                                                            |

**3. Needed from you**

- [ ] Review tampilan di http://localhost:8010 (Ctrl+Shift+R).

**4. Next**

- Kalau perlu, cari dan filter di kepala tabel seperti referensi.

## 2026-11-05 · web · Latar halaman: skid tank di gate SPBE

**1. Result**

- Latar semua halaman (termasuk Masuk): ilustrasi skid tank LPG menghadap palang gate dan kamera ANPR, tangki bola, tangki _bullet_ dan kanopi samar di belakangnya; menempel di bawah layar, memudar ke atas dan ke kiri.
- SVG buatan sendiri (`apps/web/src/app/images/gate-scene.svg`), di-bundle Next ke _next/static sehingga tampil tanpa login dan jalan offline. Gambar di ui-ref hanya acuan gaya.
- Panel jadi kaca (putih 86% + blur); padat lagi dengan `prefers-reduced-transparency`.
- Docs: STATUS (kerangka halaman).

**2. Tests**

| Check                                                                               | Result                                  |
| ----------------------------------------------------------------------------------- | --------------------------------------- |
| Chrome headless di build produksi (Masuk, Dokumen, Kendaraan, Gate, Proses, ponsel) | pass: latar tampil, tanpa console error |
| format, check-docs, web build                                                       | pass                                    |

**3. Needed from you**

- [ ] Review tampilan di http://localhost:8010 (Ctrl+Shift+R).

**4. Next**

- Uji gulir di tablet gate: blur panel di atas latar tetap butuh GPU.

## 2026-11-05 · web · Proses, Logbook, Daftar, Plat jadi tabel

**1. Result**

- Proses: tabel kendaraan di dalam; form bongkar / QC terbuka di modal per kendaraan (konfirmasi simpan tetap, Esc di konfirmasi tidak menutup form).
- Logbook: tabel per lintasan (jam, plat, lajur, perusahaan, dokumen, awak, transaksi, hasil); _Langkah_ membuka tahapnya di baris bawah.
- Daftar: tabel crew; _Ubah SIM_ jadi modal. Langkah ambil wajah dan data crew tetap di halaman (kamera harus terlihat untuk daftar ulang wajah).
- Plat: tabel plat terbaca sejak halaman dibuka, di bawah kamera dan hasil terakhir (edge hanya menyimpan bacaan terakhir).
- Dialog dibuka sebelum isinya mengukur diri (kanvas tanda tangan QC di modal). CSS kartu lama yang tak terpakai dihapus.
- Docs: STATUS (Proses, Logbook, Face ID, Plat, kerangka halaman).

**2. Tests**

| Check                                                       | Result                                                                       |
| ----------------------------------------------------------- | ---------------------------------------------------------------------------- |
| Chrome headless (Playwright, skrip lokal) di build produksi | pass: 21 cek halaman baru + 32 cek data master (regresi), tanpa menulis data |
| lint, typecheck, format, jscpd, komentar, docs, web build   | pass                                                                         |
| unit test                                                   | pass, kecuali 5 test logger Windows (T-30)                                   |

**3. Needed from you**

- [ ] Review tampilan di http://localhost:8010.

**4. Next**

- Cek di track edge: data review punya 3 kunjungan terbuka sekaligus untuk B 9123 KXA.

## 2026-11-05 · web · Data master: daftar jadi tabel, form di modal

**1. Result**

- Kendaraan, Perusahaan, Dokumen, Petugas: daftar berupa tabel (satu kolom per data, aksi per baris); tambah data (dan ubah data kendaraan) dibuka sebagai modal dari tombol di kepala tabel dan tertutup sesudah tersimpan.
- Pesan gagal simpan tampil di dalam modal; membuka modal mengosongkan pesan lama. Modal form tertutup lewat Batal atau Esc saja (klik di luar tidak membuang isian).
- Komponen bersama: `apps/web/src/components/data-table.tsx`, `apps/web/src/components/form-dialog.tsx`, `apps/web/src/components/dialog.tsx` (juga dipakai modal konfirmasi).
- Semua modal kini di tengah layar: preflight Tailwind membuang `margin: auto` bawaan dialog.
- Di ponsel tabel bergulir di dalam panelnya, halaman tidak melebar. Dokumen: kolom Pemilik dipecah jadi Perusahaan dan Kendaraan.
- Docs: STATUS (data master, Kendaraan).

**2. Tests**

| Check                                                       | Result                                                                                |
| ----------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| Chrome headless (Playwright, skrip lokal) di build produksi | pass: 32 cek (tabel, modal tambah/ubah, galat di modal, klik di luar, posisi, ponsel) |
| lint, typecheck, format, jscpd, komentar, docs, web build   | pass                                                                                  |
| unit test                                                   | pass, kecuali 5 test logger Windows (T-30)                                            |

**3. Needed from you**

- [ ] Review tampilan di http://localhost:8010.

**4. Next**

- T-33: Proses menulis outbox.

## 2026-11-05 · web · Bongkar dan QC mencatat petugas

**1. Result**

- Parameter bongkar dan QC sampling di halaman Proses tersimpan dengan `user_id` petugas yang masuk (dari `x-staff-id` yang dipasang proxy).
- Docs: STATUS (Proses), SPEC-EDGE §7.

**2. Tests**

| Check                                 | Result                                       |
| ------------------------------------- | -------------------------------------------- |
| `make test-web-db`                    | pass: 30 test (bongkar dan QC cek `user_id`) |
| lint, typecheck, `make check` lainnya | pass, kecuali 5 test logger Windows (T-30)   |

**3. Needed from you**

- [ ] Nothing.

**4. Next**

- T-34 (track edge): checklist dan override juga mencatat `x-staff-id`.

## 2026-11-05 · web · Skid tank dan truk agen, satu halaman masing-masing

**1. Result**

- Muatan dipecah jadi dua halaman di menu Operasional: Skid tank (`apps/web/src/app/skid-tank/page.tsx`) dan Truk agen (`apps/web/src/app/truk-agen/page.tsx`).
- Skid tank dibuat mirip skid tank Pertamina: tangki putih bergaris biru-merah-hijau, tanda gas mudah terbakar 2.1, pelat UN 23/1075, tulisan LPG dan MUDAH TERBAKAR; isinya terlihat lewat potongan di tengah tangki.
- Truk agen dibuat mirip truk agen gas: kabin kuning, papan AGEN LPG 3 KG di atap, bak berkerangkeng besi berisi tabung bertumpuk.
- Gambar dan bingkainya pindah ke `apps/web/src/components/load/`, dipakai kedua halaman.
- Docs: STATUS.

**2. Tests**

| Check                                                              | Result                                                                                        |
| ------------------------------------------------------------------ | --------------------------------------------------------------------------------------------- |
| `make lint typecheck check-comments dup-check fmt-check web-build` | pass                                                                                          |
| `pnpm exec vitest run --project web`                               | 87 pass, 2 timeout di client-errors (CPU sibuk); diulang sendiri: 3/3 pass                    |
| Cek browser (Chrome headless, build produksi)                      | pass: isi 0/15/60/100%, 0/141/280/560 tabung, ponsel, menu aktif, /muatan 404, 0 error konsol |

**3. Needed from you**

- [ ] Lihat /skid-tank dan /truk-agen; kirim aset logo resmi kalau logo Pertamina mau dipasang.

**4. Next**

- Hubungkan angkanya ke data: isi skid tank dari timbangan atau SPA, jumlah tabung dari LO di gate keluar.

**Decisions**

- Logo dan nama Pertamina tidak digambar (merek dagang); kemiripan cukup dari warna, garis dan tanda bahaya.

## 2026-11-05 · web · Halaman Muatan (gambar ala 3D)

**1. Result**

- Halaman baru Muatan (menu Operasional): skid tank yang terisi sesuai liter yang diatur, dan truk agen dengan tabung LPG 3 kg di baknya sesuai jumlah yang diisi.
- Gambar SVG dengan tampilan 3D miring, tanpa library baru; isi naik dan tabung jatuh dengan animasi (dimatikan bila perangkat meminta gerak dikurangi).
- Tata letak tabung di `apps/web/src/lib/load.ts`: 14 x 10 x 4 = 560 tabung, dimuat dari sisi kabin, lapis demi lapis.
- Docs: STATUS.

**2. Tests**

| Check                                                              | Result                                                              |
| ------------------------------------------------------------------ | ------------------------------------------------------------------- |
| `make lint typecheck check-comments dup-check fmt-check web-build` | pass                                                                |
| `pnpm exec vitest run --project web`                               | pass: 89 tests (3 baru)                                             |
| Cek browser (Chrome headless, build produksi)                      | pass: isi 15/78/100%, 40/141/420/560 tabung, ponsel, 0 error konsol |

**3. Needed from you**

- [ ] Lihat tampilannya; bilang kalau gambar ini mau dipasang di gate keluar atau Proses (jumlah dari data).

**4. Next**

- Pasang gambar di gate keluar (kg diterima, tabung terisi) dan Proses (level bongkar).

## 2026-11-04 · web · Halaman Petugas

**1. Result**

- Halaman Petugas (/petugas, supervisor): tambah gate keeper / supervisor (kode otomatis GK-NNN / SPV-NNN, PIN di-hash argon2), ganti PIN lewat modal tersamar, nonaktifkan (langsung berlaku; tidak bisa akun sendiri).
- `nextCode` (`apps/web/src/server/codes.ts`): satu aturan kode berikutnya untuk perusahaan dan petugas.
- Docs: STATUS (Login petugas), SPEC-EDGE §7, TODO (T-3), CLAUDE.md §6 (test client-errors ikut timeout saat CPU sibuk).

**2. Tests**

| Check                                                                                      | Result                                                                            |
| ------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------- |
| `make test-web-db`                                                                         | pass: 30 test (3 baru: petugas)                                                   |
| fmt-check, lint, typecheck, dup-check, check-docs, check-comments, `next build`            | pass                                                                              |
| `make test`                                                                                | fail: 5 test logger Windows (T-30); 2 test client-errors timeout, lulus sendirian |
| Chrome headless: tambah, ganti PIN, masuk dengan PIN baru, nonaktifkan, tolak diri sendiri | pass                                                                              |

**3. Needed from you**

- [ ] Nothing.

**4. Next**

- T-34 (track edge): simpan `x-staff-id` sebagai `user_id` di checklist dan override.
- Bongkar/QC di halaman Proses mencatat petugas (`user_id`).

## 2026-11-04 · web · Login petugas (PIN) dan peran

**1. Result**

- Semua halaman dan /api wajib masuk: kode petugas + PIN (argon2), cookie sesi HMAC 8 jam (httpOnly, SameSite=Strict); percobaan PIN dibatasi 5 per kode per 5 menit.
- Peran di `apps/web/src/server/access.ts`: gate keeper (Gate, Proses, Logbook, Absen; mengubah lajur, bongkar/QC, cek wajah, kamera, ANPR) dan supervisor (semua). Untuk /api proxy juga mengecek ke DB, jadi petugas yang dinonaktifkan langsung tertolak.
- Proxy meneruskan id petugas ke layanan proses (`x-staff-id`, kiriman klien dibuang); /api punya matcher sendiri supaya header prefetch tidak bisa melewati cek.
- Env baru `SESSION_SECRET` dan `SUPERVISOR_PIN` (supervisor pertama SPV-001).
- Docs: SPEC-EDGE §7 (Auth), STATUS, README, TODO (T-3, T-21, T-31, T-34).

**2. Tests**

| Check                                                                                                | Result                                                 |
| ---------------------------------------------------------------------------------------------------- | ------------------------------------------------------ |
| `make test-web-db`                                                                                   | pass: 27 test (3 baru: login)                          |
| `make test`                                                                                          | fail: 5 test logger Windows (T-30); 259 lulus (5 baru) |
| fmt-check, lint, typecheck, dup-check, check-docs, check-comments, check-env-example, `next build`   | pass                                                   |
| curl ke server tes: tanpa sesi, header prefetch, cookie palsu, gate keeper 403, nonaktif 401, keluar | pass: 22 kasus                                         |
| Chrome headless: masuk, kembali ke halaman yang diminta, menu per peran, Keluar, PIN salah           | pass                                                   |

**3. Needed from you**

- [ ] Isi `SESSION_SECRET` (acak, minimal 32 karakter) dan `SUPERVISOR_PIN` di env edge; kosongkan `SUPERVISOR_PIN` setelah supervisor pertama masuk.

**4. Next**

- Halaman Petugas (tambah, ganti PIN, nonaktifkan).
- T-34 (track edge): simpan `x-staff-id` sebagai `user_id` di checklist dan override.

**Decisions**

- Sesi berupa cookie bertanda tangan HMAC, bukan JWT (SPEC-EDGE §7 diperbarui): layanan proses tidak memeriksa token sendiri, proxy yang meneruskan id petugas.

## 2026-11-04 · web · SIM crew (T-3)

**1. Result**

- Halaman Daftar, tombol _Ubah SIM_ di tiap crew: nomor SIM dan berlaku sampai; kartu crew menampilkan SIM habis/berlaku/belum diisi.
- API Next.js: `GET /api/crews/licenses`, `PUT /api/crews/{id}/license`; daftar crew lainnya tetap dari layanan proses (route crew FastAPI tetap lewat).
- `ExpiryTag` (`apps/web/src/components/expiry-tag.tsx`): satu aturan tanggal untuk KIR dan SIM.
- Docs: STATUS (Kelola crew), SPEC-EDGE §7, TODO (T-3).

**2. Tests**

| Check                                                                           | Result                                          |
| ------------------------------------------------------------------------------- | ----------------------------------------------- |
| `make test-web-db`                                                              | pass: 24 test (2 baru: SIM)                     |
| fmt-check, lint, typecheck, dup-check, check-docs, check-comments, `next build` | pass                                            |
| `make test`                                                                     | fail: 5 test logger Windows (T-30); 254 lulus   |
| Halaman Daftar di Chrome headless (skrip lokal), dengan edge proses jalan       | pass: SIM habis, SIM berlaku, nomor lama terisi |
| `PUT /api/crews/{id}/consent` lewat web app                                     | pass: HTTP 200 dari layanan proses              |

**3. Needed from you**

- [ ] Izinkan push dan PR (setelah branch sebelumnya).

**4. Next**

- T-3: AMT ↔ skid tank; petugas + login PIN.

## 2026-11-04 · web · Ubah data kendaraan dan tag hilang (T-3)

**1. Result**

- Halaman Kendaraan, tombol _Ubah data_: status (diblokir = ditahan gate), KIR berlaku sampai, kapasitas (kg / tabung utuh); kartu menampilkan KIR habis/berlaku/belum diisi dan kapasitas.
- Tombol _Tag hilang_: tag aktif jadi `LOST`, tidak dikenali gate lagi; kartu meminta tag baru.
- API: `PATCH /api/vehicles/{id}`, `DELETE /api/vehicles/{id}/tag`.
- Docs: STATUS (Kendaraan), SPEC-EDGE §7, TODO (T-3).

**2. Tests**

| Check                                                                           | Result                                                             |
| ------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| `make test-web-db`                                                              | pass: 22 test (3 baru: kendaraan)                                  |
| fmt-check, lint, typecheck, dup-check, check-docs, check-comments, `next build` | pass                                                               |
| `make test`                                                                     | fail: 5 test logger Windows (T-30); 254 lulus                      |
| Halaman Kendaraan di Chrome headless (Playwright, skrip lokal)                  | pass: ubah data, blokir, KIR habis, tag hilang, 5,5 tabung ditolak |
| Gate menahan kendaraan yang diblokir lewat halaman ini                          | not run: logika gate sudah diuji di edge (OQ #16)                  |

**3. Needed from you**

- [ ] Izinkan push dan PR (setelah T-1, T-2, dan branch Perusahaan).

**4. Next**

- T-3: SIM crew (nomor + masa berlaku) dan AMT ↔ skid tank.
- T-3: petugas + login PIN.

## 2026-11-04 · web · Halaman Perusahaan (T-3) dan worktree untuk session kedua

**1. Result**

- Halaman Perusahaan (/perusahaan): tambah transportir/agen (kode otomatis `TRP-NNN`/`AGT-NNN`), ganti nama, hapus (soft delete, ditolak bila masih punya kendaraan, crew, atau dokumen aktif); daftar menampilkan jumlah ketiganya.
- `FormPanel` (`apps/web/src/components/form-panel.tsx`) dipakai form Kendaraan dan Perusahaan: kerangka form tidak lagi disalin.
- Worktree ../spbe-gate-edge (branch feat/event-bus) untuk session edge (M2), dengan skill `new-worktree`.
- Docs: STATUS (halaman Perusahaan, tabel tes, cara menjalankan), SPEC-EDGE §7, TODO (T-3, T-4, T-32), CLAUDE.md §6 (trap eslint timeout, localhost) dan §7.

**2. Tests**

| Check                                                                           | Result                                              |
| ------------------------------------------------------------------------------- | --------------------------------------------------- |
| `make test-web-db`                                                              | pass: 19 test (3 baru: perusahaan)                  |
| fmt-check, lint, typecheck, dup-check, check-docs, check-comments, `next build` | pass                                                |
| `make test`                                                                     | fail: 5 test logger Windows (T-30); 254 lulus       |
| `make ai-lint`                                                                  | fail: `python3` = alias Microsoft Store (T-4)       |
| Halaman Perusahaan di browser (tambah, ganti nama, hapus, tolak hapus)          | pass                                                |
| `make e2e`                                                                      | not run: halaman butuh edge uji di webServer (T-31) |

**3. Needed from you**

- [ ] Izinkan commit dan push branch feat/company-page lalu PR (setelah T-1 dan T-2).

**4. Next**

- T-3: ubah kendaraan (blokir, KIR, kapasitas, tag hilang, AMT) dan ubah crew (SIM).
- T-3: petugas + login PIN.

**Decisions**

- Kode perusahaan dibuat otomatis per jenis, seperti kode crew; kode perusahaan yang dihapus tidak dipakai lagi (kolom `code` unik untuk semua baris).
- Jenis perusahaan tidak bisa diubah: kendaraan dan crew sudah dicek terhadap jenisnya.

## 2026-11-04 · edge · M3 orchestrator di atas bus (T-20)

**1. Result**

- `edge/spbe_edge/orchestrator/controller.py`: satu controller per lajur, menggantikan service di `edge/spbe_edge/api/lanes.py` (sekarang hanya HTTP). Input dari tablet dan dari bus (rfid, loop, anpr, face); timeout berjalan di jam edge.
- Satu event = satu transaksi DB: attempt, visit, gate_events, checklist, override, transaksi GR/GI dan outbox-nya bersama (waktu itu dari kode edge/spbe_edge/db/outbox.py, sejak 2026-11-14 dari trigger DB: kind = tabel, payload = isi baris). Gagal di tengah: tidak ada yang tercatat, lajur kembali ke keadaan sebelumnya.
- Bus: snapshot `state` (retained, sama dengan GET /lanes/{lane} + `attempt_id`), alert saat HOLD dan BARRIER_STUCK, face/request, barrier/cmd; semuanya setelah commit.
- Cek wajah dan baca plat jadi service bus: `edge/spbe_edge/vision/face/service.py` (M5 selesai), `edge/spbe_edge/vision/anpr/service.py` (publish `anpr`, M6).
- 16 skenario SPEC-EDGE §9 di `edge/tests/scenarios/`, runner `edge/spbe_edge/sim/scenario.py` (device sim, jam palsu, menunggu DB nyata tiap 0,1 s), `tools/sim.py run <skenario>` untuk demo.
- Docs: SPEC-EDGE §2 (payload anpr, face, state), §4.3 (transaksi + format outbox), §7, §9; TASKS (M3, M5, M6), STATUS, README, TODO (T-33 baru).

**2. Tests**

| Check                                                 | Result                                           |
| ----------------------------------------------------- | ------------------------------------------------ |
| `make test-edge`                                      | pass: ruff, mypy, 315 tests                      |
| coverage (pytest-cov sekali jalan, branch)            | orchestrator 92% (controller 90%, lane_in 94%)   |
| `tools/sim.py run plate_rfid_mismatch_override_allow` | PASS, langkah lajur tercetak per detik           |
| Uji app berjalan (web :8020 -> edge :8002)            | pass: 2 pass lajur IN, logbook web, baris outbox |

**3. Needed from you**

- [ ] OQ #17 (RFID tanpa loop) tetap terbuka.

**4. Next**

- M4: WebSocket untuk snapshot `state` (tablet masih polling), login PIN.
- M7: driver device asli; `/api/sim/{lane}` untuk device sim di app.

**Decisions**

- Cek wajah dan baca plat lewat bus (service sendiri), bukan dipanggil lajur langsung: sesuai SPEC-EDGE §2, dan skenario bisa menyuntik hasilnya.
- Outbox: satu baris per perubahan, berisi isi baris saat itu; pusat meng-upsert per id, event_id menjaga idempotensi.

## 2026-11-04 · edge · M2 bus & device sim (T-19)

**1. Result**

- `edge/spbe_edge/bus.py`: bus in-process bertipe (pydantic) per lajur; topik retained memberi nilai terakhirnya ke subscriber baru. Topik device di `edge/spbe_edge/topics.py` (rfid, loop, barrier/cmd, barrier/state, alert).
- `edge/spbe_edge/clock.py`: `SystemClock` dan `FakeClock` (waktu maju hanya lewat `advance`, untuk test dan simulator).
- Interface `RfidReader` dan `IoModule` di `edge/spbe_edge/devices/base.py`, sim-nya `edge/spbe_edge/devices/rfid_sim.py` (tag disuntik) dan `edge/spbe_edge/devices/io_sim.py` (coil dan input di memori).
- `edge/spbe_edge/devices/rfid.py`: aturan RFID §3.3 (min_rssi, dedup 2 s, lajur dengan RSSI tertinggi dalam 500 ms) dan pompa reader ke bus.
- `edge/spbe_edge/devices/io.py`: loop dipoll tiap 100 ms dengan debounce 200 ms; palang dibuka dengan pulse; close ditolak saat loop occupied, belum stabil clear atau tidak terbaca (alert `BARRIER_CLOSE_BLOCKED`).
- Lajur gate (`edge/spbe_edge/api/lanes.py`) belum memakainya: itu M3.
- Docs: SPEC-EDGE §3.2–3.4 (letak aturan, arti dedup, tie-break, kapan close ditolak), OQ #17, TASKS, STATUS, README, TODO.

**2. Tests**

| Check            | Result                                |
| ---------------- | ------------------------------------- |
| `make test-edge` | pass: ruff, mypy, 291 tests (32 baru) |

**3. Needed from you**

- [ ] Jawab OQ #17: read RFID tanpa loop occupied memulai attempt atau tidak.

**4. Next**

- M3 (T-20): lajur gate memakai bus, device sim dan `Clock`; 16 skenario YAML.

**Decisions**

- Polling dan debounce loop di `edge/spbe_edge/devices/io.py`, bukan di tiap driver: driver Modbus (M7) cukup membaca dan menulis coil/input.
- Topik anpr, face, face/request dan state diberi tipe bersama service yang menerbitkannya (M6, M5, M3).

## 2026-11-04 · web · Sidebar dan header baru

**1. Result**

- Menu samping seperti referensi di ui-ref (sidebar1/sidebar2): logo + nama SPBE, halaman per kelompok, halaman aktif menyala biru; tombol menciutkan menu jadi ikon. Pilihan itu diingat per perangkat (cookie `sidebar`), dan server langsung merender halaman berikutnya dalam keadaan yang sama, jadi tidak ada loncatan saat halaman dimuat.
- Header putih yang tetap terlihat saat scroll: SPBE dan kelompok halaman, judul, status database dan kamera wajah ("terputus" bila mati), jam WIB dengan tanggal.
- Kelompok halaman ada di `apps/web/src/components/views.tsx`: halaman baru wajib punya kelompok (dicek TypeScript).
- Docs: STATUS.

**2. Tests**

| Check                                                                         | Result                                                                           |
| ----------------------------------------------------------------------------- | -------------------------------------------------------------------------------- |
| `make lint typecheck check-comments dup-check check-docs fmt-check web-build` | pass                                                                             |
| `pnpm exec vitest run --project web`                                          | pass: 86 tests                                                                   |
| Cek browser (Chrome headless, build produksi + edge uji)                      | pass: 15 cek (ciut/lebar, cookie, tanpa loncatan, header sticky, tablet, ponsel) |

**3. Needed from you**

- [ ] Lihat tampilannya dan bilang kalau ada yang mau diubah.

**4. Next**

- Saat digabung dengan T-3: halaman Perusahaan masuk kelompok Data master.

## 2026-11-04 · web · Data ke Next.js (T-2)

**1. Result**

- Route data di `apps/web/src/server` (SQL langsung lewat pg): perusahaan, kendaraan + tag RFID, dokumen, Proses (bongkar, QC + tanda tangan PNG), logbook; path dan JSON sama, halaman tidak berubah.
- FastAPI tinggal proses: modul dokumen, kendaraan, visits dan daftar perusahaan dihapus dari `edge/spbe_edge/api`; baru `GET /api/anpr/plate`, supaya aturan plat tetap satu tempat.
- Batas hari logbook dihitung di Node (Intl), karena Postgres lokal (pgserver, Windows) tidak punya data zona waktu.
- `make test-web-db`: test data web di Postgres asli dengan skema migrasi edge, juga di CI (python.yml).
- Docs: SPEC-EDGE §7 (layanan per baris), ADR 0001, STATUS, ARCHITECTURE, README, CLAUDE.md, DOCS-MAP, TODO.

**2. Tests**

| Check                                                                                           | Result                                                              |
| ----------------------------------------------------------------------------------------------- | ------------------------------------------------------------------- |
| `make test-web-db`                                                                              | pass: 16 tests                                                      |
| `make test-edge`                                                                                | pass: 259 tests                                                     |
| `make test`                                                                                     | fail: 5 test logger template di Windows; 254 lulus                  |
| `make lint typecheck dup-check check-docs check-comments fmt-check check-env-example web-build` | pass                                                                |
| Uji browser (build produksi + edge uji)                                                         | pass: kendaraan, dokumen, gate masuk, bongkar, gate keluar, logbook |

**3. Needed from you**

- [ ] Izin push dan PR (T-1).

**4. Next**

- T-3: fitur pendaftaran yang belum ada.
- T-31: `make e2e` dengan edge uji.

**Decisions**

- Crew tetap di FastAPI: datanya terikat ke template wajah (kunci `FACE_TEMPLATE_KEY`, model wajah aktif, draft wajah).
- Aturan tag EPC (2 baris) ada di web (`epcOf`) dan di lajur edge (`lanes._epc`); aturan plat dipanggil dari FastAPI.

## 2026-11-04 · repo · Adopsi project-template v0.4.0

**1. Result**

- Struktur project-template v0.4.0 (komponen web): pnpm monorepo, `packages/core`, `packages/tooling`, Makefile + `project.mk`, CI template + `.github/workflows/python.yml`, husky, lapisan `.claude`.
- tablet/ jadi `apps/web` (Next.js 16, next-intl, Tailwind 4); teks UI di `apps/web/messages/`; /api diteruskan ke FastAPI proses (port 8001); `make dev` menjalankan keduanya.
- FastAPI tidak lagi menyajikan halaman; aturan file/fungsi template dipenuhi (komponen dan hook dipecah); komentar satu baris.
- 8 commit `dev` yang belum di-push ditulis ulang: Conventional Commits bahasa Inggris, tanpa atribusi AI (isi sama).
- Docs: CLAUDE.md (gabungan template + aturan proyek), README (peta repo, perintah Python), GLOSSARY, ADR 0001, DOCS-MAP, STATUS, TODO.

**2. Tests**

| Check                                                                                  | Result                                                                            |
| -------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| `make check`                                                                           | fail: 5 test logger template gagal di Windows (pemisah path); 251 test lain lulus |
| `make dup-check check-docs check-comments check-workflows check-env-example web-build` | pass: 0 clone, 101 file, 5 key, 13 halaman                                        |
| `make ai-lint`                                                                         | fail: 8 hook test template (os.killpg tidak ada di Windows)                       |
| `pnpm exec commitlint --from ad69b64`                                                  | pass: 8 commit                                                                    |

**3. Needed from you**

- [ ] Izinkan push `dev`, lalu PR chore/adopt-project-template ke `dev` (T-1).
- [ ] Pasang python3.exe dan fnm di laptop (T-4).

**4. Next**

- T-2: data dari FastAPI ke Next.js (SQL langsung).
- T-3: fitur pendaftaran yang belum ada.

**Decisions**

- ADR 0001: ikut project-template; FastAPI hanya untuk proses, halaman dan data di Next.js, skema tetap milik Alembic.

## 2026-11-04 · gate · Gate masuk dan keluar, Proses, Logbook

**1. Result**

- Webcam mati saat tidak dipakai, tombol on/off kamera; halaman Absen dan Daftar terpisah (daftar wajah dulu, baru data).
- Halaman Kendaraan (plat + tag RFID), modal sendiri (bukan pop-up browser), halaman Dokumen (SPA/LO/DO/SPP/BPPK).
- Gate masuk (lane IN): kendaraan, dokumen, wajah awak, checklist, palang simulasi, logbook; kendaraan diblokir, KIR dan SIM kedaluwarsa ditahan (OQ #16).
- Gate keluar (lane OUT): Good Received / Good Issue, visit selesai, dokumen `CONSUMED`; Hitung ulang setelah jumlah tabung beda.
- Halaman Proses (parameter bongkar, QC + tanda tangan) dan Logbook (kejadian per tanggal dan langkahnya).
- Simulasi plat dari foto truk; kamera wajah tampil dari kendaraan datang sampai checklist.
- Repo GitHub delta-anugrah/spbe-gate (`dev` + `main`), branch `core-fitur`.
- Docs: SPEC-EDGE (baris API), SPEC-DATA (`qty_ok`), OPEN_QUESTIONS #11–#16, STATUS, TODO.

**2. Tests**

| Check                                 | Result                                   |
| ------------------------------------- | ---------------------------------------- |
| `edge: ruff, mypy, pytest`            | pass: 282 tests                          |
| `tablet: eslint, tsc, vitest, build`  | pass: 3 tests                            |
| Uji browser di edge uji (foto kamera) | pass: gate masuk/keluar, Proses, Logbook |

**3. Needed from you**

- [ ] Daftarkan AMT dengan wajah untuk skid tank, supaya cek wajah benar-benar mencocokkan.

**4. Next**

- Adopsi project-template, lalu pindahkan data ke Next.js.

**Decisions**

- FastAPI hanya untuk proses (kamera, ANPR, wajah, lajur gate); halaman dan data ke Next.js dengan SQL langsung (pg); skema tetap milik Alembic.
- Kg Good Received skid tank boleh kosong (= SPA), OQ #14; tanda tangan QC sebagai PNG di folder data edge, OQ #15.

## 2026-11-03 · edge · Blueprint, data model, Face ID dan ANPR

**1. Result**

- Blueprint; scaffolding M0; data model M1 (SQLAlchemy, Alembic, repository, enkripsi template wajah, seed).
- Modul wajah M5 (YuNet, SFace, MiniFASNet, quality gate di 112 px) dan modul ANPR M6 (aturan plat Indonesia, OCR, voting).
- API dan tablet wajah + plat; preview lebih lancar, OCR plat ±4× lebih cepat; halaman terpisah dengan sidebar; hapus crew; panel hasil plat; putar/jeda video.
- Docs: blueprint (ARCHITECTURE, TASKS, SPEC-EDGE, SPEC-DATA, SPEC-CENTRAL, OPEN_QUESTIONS).

**2. Tests**

| Check                      | Result |
| -------------------------- | ------ |
| `edge: ruff, mypy, pytest` | pass   |

**3. Needed from you**

- [ ] Nothing.

**4. Next**

- Gate masuk (lane IN) dan halaman pendaftaran.
