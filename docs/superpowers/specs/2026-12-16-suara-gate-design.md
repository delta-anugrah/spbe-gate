# Gate voice prompts (suara gate): design

Approved by Abel 2026-12-16. Branch feat/suara-gate from `dev`.

## Intent

The gate keeper hears each identification step's result without looking at the screen: a short Indonesian
clip when RFID, plate, document and Face ID pass or fail, and when the barrier opens and closes. A truck never
waits for a clip.

## Goals

- 10 clips (Abel's own files, edge-tts voice id-ID-ArdiNeural, used as they are for now):
  `rfid_valid`, `rfid_tidak_valid`, `plat_valid`, `plat_tidak_terbaca`, `dokumen_valid`, `dokumen_tidak_valid`,
  `wajah_valid`, `wajah_tidak_terdaftar`, `gerbang_terbuka`, `gerbang_tertutup`.
  - Tablet copy: `apps/web/public/suara/<clip>.mp3`.
  - Mini PC copy: `edge/spbe_edge/assets/suara/<clip>.wav` (mono, 22.05 kHz, 16-bit, for `aplay`).
- Setelan Gate: five switches, default on, each covers its step's pass and fail clip:
  `voice_rfid`, `voice_plate`, `voice_doc`, `voice_face`, `voice_gate`.
- Setelan Gate: audio output `audio_output` = `tablet` | `gate` | `both`, default `tablet`.
  `gate` = a speaker on the mini PC (USB audio, ALSA `aplay`); the tablet can't pick its own speaker
  (Chrome Android has no setSinkId; Android routes to a paired Bluetooth speaker by itself).

## Non-goals

- No speech synthesis in the browser, no online TTS at run time.
- No per-tablet output choice. No volume setting (the device's own volume).
- No new clips beyond the ten.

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
   `seq` increasing per lane, list capped at the last ~20). Filtered by the five switches at emit time.
   Mapping:
   - leaving IDENTIFYING with the vehicle identified and no RFID/plate hold or flag → `rfid_valid`, then
     `plat_valid`;
     RFID missing / tag mismatch hold or flag → `rfid_tidak_valid`; plate not read (`ANPR_MISS`) or plate↔RFID
     mismatch → `plat_tidak_terbaca`. (RFID clips under `voice_rfid`, plate clips under `voice_plate`.)
   - document accepted → `dokumen_valid`; a `DOC_*` hold → `dokumen_tidak_valid` (none when `doc_check` off).
   - face MATCH (crew set) → `wajah_valid`; face hold / warn-mode no match → `wajah_tidak_terdaftar`.
   - barrier opened (IN: OpenGate → PASSING; OUT: its own open) → `gerbang_terbuka`; barrier back closed /
     lane back to IDLE after passing → `gerbang_tertutup`.
   - Nothing repeats on its own: a poll, a re-applied event or a repeated ANPR read never says a clip again.
     Only an explicit retry by the gate keeper may say that step's failure clip again: a document number
     retyped (`dokumen_tidak_valid`), retry-face (`wajah_tidak_terdaftar`), a typed plate or a truck photo
     (`rfid_tidak_valid`, `plat_tidak_terbaca`). A success clip is said at most once per attempt; an override
     allow says nothing.
   - The snapshot also carries `voice_epoch`: a uuid4 hex made once per edge process start, the same for all
     lanes. On an epoch change the tablet resets its per-lane last seq and plays the events in the new list.
2. **Gate speaker** (`edge/spbe_edge/devices/speaker.py`): when `audio_output` is `gate` or `both`, the
   controller hands each emitted clip to a speaker with one background worker and a bounded queue of 8
   (drop the oldest when full; skip clips queued over 15 s), `aplay -q -D <device> <wav>` with a 10 s
   timeout; a killed aplay (timeout or the edge stopping) is waited for at most 2 s. Device from edge config
   (the `device` key under `speaker`, e.g. `plughw:CARD=Device`; empty = default; a `sim` driver logs each
   clip as a WARNING, `off` plays nothing and warns once a minute when the output asks for the gate). Any
   failure logs once per minute and never raises.
3. **Tablet player** (`apps/web`): `GateView` reads the lane snapshot's `voice` from the 1 s poll and plays each event not yet
   played (the highest `seq` seen per lane, reset on a `voice_epoch` change), only when `audio_output` is
   `tablet` or `both`. On first snapshot after
   mount (and after a lane switch) every event already present is marked played, so nothing old replays. One
   `HTMLAudioElement` queue (at most 8), one clip at a time, clips queued over 15 s dropped. If `play()`
   rejects with NotAllowedError, show an "Aktifkan suara" button; one tap unlocks and the queue goes on.
4. **Settings**: migration `0015` widens `ck_gate_settings_key` with the five keys and seeds them `true`
   (like 0007 + 0009), and stores `audio_output` (own small table or row, like `barrier_rules`, default
   `tablet`). The edge reads both with the other switches (`_take_switches`); the browser gets `audio_output`
   through the lane snapshot (so the tablet and the edge agree on one value).

## Left to the builder

Exact field names inside the snapshot beyond `voice`/`audio_output`, the queue sizes and timeouts, test layout.
