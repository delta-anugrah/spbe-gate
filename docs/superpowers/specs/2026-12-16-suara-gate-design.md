# Gate voice prompts (suara gate): design

Approved by Abel 2026-12-16. Branch feat/suara-gate from `dev`.

## Intent

The gate keeper hears each identification step's result without looking at the screen: a short Indonesian
clip when RFID, plate, document and Face ID pass or fail, and when the barrier opens and closes. A truck never
waits for a clip.

## Goals

- 12 clips (Abel's own files, edge-tts voice id-ID-ArdiNeural, used as they are for now; the last two added
  2026-12-17, see the addendum): `rfid_valid`, `rfid_tidak_valid`, `plat_valid`, `plat_tidak_terbaca`,
  `dokumen_valid`, `dokumen_tidak_valid`, `wajah_valid`, `wajah_tidak_terdaftar`, `gerbang_terbuka`,
  `gerbang_tertutup`, `apd_lengkap`, `fasilitas_bongkar_siap`.
  - Tablet copy: `apps/web/public/suara/<clip>.mp3`.
  - Mini PC copy: `edge/spbe_edge/assets/suara/<clip>.wav` (mono, 22.05 kHz, 16-bit, for `aplay`).
- Setelan Gate: seven switches, default on, each covers its step's pass and fail clip:
  `voice_rfid`, `voice_plate`, `voice_doc`, `voice_face`, `voice_gate`, and (0017) `voice_apd`,
  `voice_facility`.
- Setelan Gate: audio output `audio_output` = `tablet` | `gate` | `both`, default `tablet`.
  `gate` = a speaker on the mini PC (USB audio, ALSA `aplay`); the tablet can't pick its own speaker
  (Chrome Android has no setSinkId; Android routes to a paired Bluetooth speaker by itself).

### Addendum 2026-12-17 (Abel): the plate spelled aloud

- Switch `voice_plate_spell` (migration `0021`), default off: lane IN spells the attempt's first ANPR read (also a
  truck photo; never a typed plate, never lane OUT, never while `plate_from_rfid` is on, Abel 2026-12-22) one character at a time before the identity clips.
- 37 clips `eja_a`..`eja_z`, `eja_0`..`eja_9`, `eja_jeda` (0.3 s silence between groups), trimmed of silence, same
  voice and formats; plus `plat_tidak_terdaftar` (a plate read but in no register). 13 named clips in all.
- The spelling is once per attempt by the lane (`plate_spelled`), not by `_said`, so repeated characters all play.
  Queues grow to 24 (tablet, speaker) and the snapshot's `voice` to 40. Detail: SPEC-EDGE §4.5.

### Addendum 2026-12-17 (Abel): two more clips, two more switches

- Clips `apd_lengkap` and `fasilitas_bongkar_siap` (12 clips in all; same tablet and mini PC copies).
- Switches `voice_apd` and `voice_facility`, default on (migration `0017`, since 0016 was taken by the SOP flow).
- `apd_lengkap`: lane IN, said when the gate keeper's checklist is saved with `apd_ok` true (also when the seal
  then fails: the APD's own result; `apd_ok` false says nothing). Lane OUT has no checklist.
- `fasilitas_bongkar_siap`: a skid tank (flow RECEIVING) with `facility_check` on, when the facility is known
  ready: ready when the checklist passes, or the Manager marks it ready during the `FACILITY_WAIT` hold
  (`facility()` to OPENING). Not for other flows or with the check off; an override allow out of the wait says nothing.
- Order of a passing checklist: `apd_lengkap`, `fasilitas_bongkar_siap`, `gerbang_terbuka`. Once per attempt, like
  every success clip; a refused checklist (422 `NOTES_REQUIRED`) says nothing.
- "Tes suara" button (panel audio output, Developer only): plays one chosen clip to the output in the dropdown, saved
  or not; the gate speaker through `POST /speaker/test {clip}` (204 queued, 422 `UNKNOWN_CLIP`, 409 `SPEAKER_OFF`).

### Addendum 2026-12-17 (Abel): `wajah_tidak_cocok`, rescans, trimmed clips

- Clip `wajah_tidak_cocok` ("Wajah tidak cocok."), under `voice_face`: a face matched to a registered crew that is
  not this truck's (with `crew_check` on) says it instead of `wajah_valid`, then HOLD `CREW_SUBSTITUTE`. 14 named
  clips in all.
- "Scan ulang Face ID" (`retry-face`) may say `wajah_tidak_terdaftar` and `wajah_tidak_cocok` again; "Baca plat lagi"
  (`reread-plate`) may say the identity failure clips again (`plat_tidak_terbaca` also when it read nothing).
- All 14 word clips trimmed to 0.05 s of silence before and 0.15 s after the speech (about 1 s shorter each), so
  queued clips (one at a time on both players) follow the event at once. Detail: SPEC-EDGE §4.5.

### Addendum 2026-12-18 (Abel, tablet test): no clip cut, a slower voice

- Both players: the next clip waits for the playing one to end, then a 0.2 s gap (back to back the tight clips ran
  together); a word clip already waiting is not queued again (`eja_*` may repeat). Queue cap 24 and 20 s stay.
- Setelan Gate "Kecepatan suara di tablet": kolom `speed` di `audio_output`, 75 | 85 | 100 percent (migration `0023`, default
  85), in the snapshot as `voice_speed`; the tablet plays at `playbackRate` speed / 100 with `preservesPitch`, "Tes
  suara" too. The gate speaker stays 1x: `aplay` cannot change tempo without sox or ffmpeg (not added).

## Non-goals

- No speech synthesis in the browser, no online TTS at run time.
- No per-tablet output choice. No volume setting (the device's own volume).
- No new clips beyond the twelve (the addenda add 38 plate-spelling ones and `wajah_tidak_cocok`).

## Anti-goals (a failure even if it "works")

- A clip that plays twice for one event (poll, reconnect, reload, React StrictMode, action response + poll).
- A clip played for something that did not happen (a "valid" clip when the step passed only in warn mode
  with a flag, or a face step that moved on with `crew === null`).
- Old events replayed when the tablet page loads mid-visit.
- Overlapping clips, or a clip blocking the lane state machine or an HTTP response.
- A missing speaker, a failing `aplay` or a blocked browser autoplay crashing or stalling anything.

## Design (one source of truth: the edge)

The edge knows each transition exactly; the browser does not (DOC_CHECK and OPENING are never seen by the
1 s poll). So the **edge emits voice events**, and both players only play them.

1. **Edge events** (`edge/spbe_edge/orchestrator/`): at each transition the lane appends
   `{seq, clip}` to a per-lane event list in the snapshot field `voice` (attempt-scoped: `attempt_id` + `seq`,
   `seq` increasing per lane, list capped at the last 40 since the 2026-12-17 addendum). Filtered by the voice switches at emit time.
   Mapping:
   - leaving IDENTIFYING with the vehicle identified and no RFID/plate hold or flag → `rfid_valid`, then
     `plat_valid`;
     RFID missing / tag mismatch hold or flag → `rfid_tidak_valid`; plate not read (`ANPR_MISS`) or plate↔RFID
     mismatch → `plat_tidak_terbaca`. (RFID clips under `voice_rfid`, plate clips under `voice_plate`.)
   - document accepted → `dokumen_valid`; a `DOC_*` hold → `dokumen_tidak_valid` (none when `doc_check` off).
   - face MATCH (crew set) → `wajah_valid` (with `crew_check` on and a crew of another company than the truck's, 2026-12-17: `wajah_tidak_cocok`, addendum 2026-12-17); face hold / warn-mode no match → `wajah_tidak_terdaftar`.
   - checklist saved with `apd_ok` true → `apd_lengkap`; a skid tank with the facility ready →
     `fasilitas_bongkar_siap` (addendum).
   - barrier opened (IN: OpenGate → PASSING; OUT: its own open) → `gerbang_terbuka`; barrier back closed /
     lane back to IDLE after passing → `gerbang_tertutup`.
   - Nothing repeats on its own: a poll, a re-applied event or a repeated ANPR read never says a clip again.
     Only an explicit retry by the gate keeper may say that step's failure clip again: a document number
     retyped (`dokumen_tidak_valid`), retry-face (`wajah_tidak_terdaftar`, `wajah_tidak_cocok`), a typed plate,
     a truck photo or reread-plate (`rfid_tidak_valid`, `plat_tidak_terbaca`, `plat_tidak_terdaftar`). A success clip is said at most once per attempt; an override
     allow says nothing.
   - The snapshot also carries `voice_epoch`: a uuid4 hex made once per edge process start, the same for all
     lanes. On an epoch change the tablet resets its per-lane last seq and plays the events in the new list.
2. **Gate speaker** (`edge/spbe_edge/devices/speaker.py`): when `audio_output` is `gate` or `both`, the
   controller hands each emitted clip to a speaker with one background worker and a bounded queue of 24 (8 before the 2026-12-17 addendum)
   (drop the oldest when full; skip clips queued over 20 s), `aplay -q -D <device> <wav>` with a 10 s
   timeout; a killed aplay (timeout or the edge stopping) is waited for at most 2 s. Device from edge config
   (the `device` key under `speaker`, e.g. `plughw:CARD=Device`; empty = default; a `sim` driver logs each
   clip as a WARNING, `off` plays nothing and warns once a minute when the output asks for the gate). Any
   failure logs once per minute and never raises.
3. **Tablet player** (`apps/web`): `GateView` reads the lane snapshot's `voice` from the 1 s poll and plays each event not yet
   played (the highest `seq` seen per lane, reset on a `voice_epoch` change), only when `audio_output` is
   `tablet` or `both`. On first snapshot after
   mount (and after a lane switch) every event already present is marked played, so nothing old replays. One
   `HTMLAudioElement` queue (at most 24, 8 before the 2026-12-17 addendum), one clip at a time, clips queued over 20 s dropped. If `play()`
   rejects with NotAllowedError, show an "Aktifkan suara" button; one tap unlocks and the queue goes on.
4. **Settings**: migration `0015` widens `ck_gate_settings_key` with the five keys and seeds them `true`
   (like 0007 + 0009), and stores `audio_output` (own small table or row, like `barrier_rules`, default
   `tablet`). The edge reads both with the other switches (`_take_switches`); the browser gets `audio_output`
   through the lane snapshot (so the tablet and the edge agree on one value).

## Left to the builder

Exact field names inside the snapshot beyond `voice`/`audio_output`, the queue sizes and timeouts, test layout.
