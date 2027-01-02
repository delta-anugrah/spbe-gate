# SPEC: Sync to the bpt cloud (contract v1, mirror)

**Source of truth:** the bpt repo's specs 2026-11-14-kontrak-spbe-v1 (payloads) and
2026-11-14-kontrak-perangkat-v1 (transport, activation, agent), both under docs/superpowers/specs there. This file mirrors the summary and the JSON
Schema for this repo; on any difference the bpt files win. Frozen v1, 2026-11-14; a change is a v2.

This replaces SPEC-EDGE §8's uplink (`POST {central}/sync/ingest`): there is no spbe-gate central. The PC SPBE's
`agen-lokasi` reads this repo's `outbox` and posts to the bpt cloud, `POST
https://perangkat.<domain>/api/method/bpt.spbe.kirim` (`mesin.<domain>` before bpt v0.0.33; a bench reached without
nginx takes the gate secret as `X-BPT-Gerbang-Perangkat`), with its client certificate and token.

**Since 2026-11-17 (bpt contract §11, migration 0004): five kinds.** Only `visits`, `overrides`, `vehicles`,
`companies` and `documents` reach the outbox; a visit carries its crew's name as `driver_name`. `transactions`,
`unloading_params`, `qc_samplings` and `crews` stay on the PC (their unsent rows were marked sent by 0004). Deploy
order: the bpt cloud v0.0.34 first, then 0004 on a PC (an older cloud refuses `driver_name` with `field-asing`).

**Since migration 0028 (2026-12-22, bpt spec `2026-12-22-daftar-tablet-design`, contract C3): six kinds.** `crews`
reach the outbox again as jenis `awak` (create, edit, deactivate), with the cleaned `name` (the `driver_name` rule)
and never `license_no` or a face. Rows stored before 0028 are not queued until they change (or a resend). Deploy order:
the bpt cloud that accepts `awak` again first, then 0028 on a PC.

**Since migration 0040 (2026-12-31):** an `awak` row also carries `face_registered` (this PC holds a face of the crew)
and `face_at` (when the row was written; the cloud keeps the newest per SPBE, apart from the crew's own
`(updated_at, seq)`). A face taken or deleted queues its crew, a crew made on the cloud too. 0040 also queues every live crew once, so the cloud knows who has no face yet. Deploy order: the bpt cloud
v0.0.166 first, then 0040 on a PC (an older cloud refuses the keys with `field-asing`).

## What spbe-gate must do (Task 4.1)

- Every write to `visits`, `overrides`, `vehicles`, `companies`, `documents`, `crews` (0028) adds one `outbox` row **in the same SQL
  transaction** (web and edge alike; before 0004 also `transactions`, `unloading_params`, `qc_samplings`, `crews`): `kind` = the table
  name, `payload` = the row as the schema's `data` for its jenis: excluded keys left out, display fields added,
  decimals (`Numeric`) as JSON strings, uuids lowercase, timestamps ISO 8601 with zone, dates `YYYY-MM-DD`.
- New migration: a bigserial column `seq` on `outbox`, strictly increasing.
- `updated_at` on those writes = `clock_timestamp()`, not `now()` (`func.now()` / SQL `now()` is the transaction
  start; two transactions on one row could store the later write with the earlier time, and the cloud keeps the
  newer `(updated_at, seq)`).
- Free text holding `<`, `>`, a quote, an ampersand or a backtick is refused at the forms; the cloud refuses `<` and
  `>` (`teks-tidak-aman`).
- Never in a payload: `face_templates`/`embedding_enc`, `frame_ref`, `photo_ref(s)`, `signature_ref`, a crew's
  `license_no`, QC `agent_rep_name`, `pin_hash`, `notes` (the cloud answers `field-asing`).
  A crew's name goes only cut to 100 characters with `<`, `>` and control characters removed, null when nothing is
  left: a visit's `driver_name` (0004) and, since 0028, the `awak` row's own `name`.
- Hand-off (the agent never touches PostgreSQL): spbe-edge serves a loopback-only HTTP hand-off on
  `127.0.0.1:8471`, outside the web's /api proxy, `Authorization: Bearer <64 hex>` from a token file (0600, path
  configurable). `GET /v1/outbox/events?limit=1..500` -> `{"events": [{"event_id", "seq", "kind", "payload"}]}`:
  unsent rows (`sent_at IS NULL`) by `seq`, `kind` = the edge table name (`KINDS` in serah.py; the agent maps it to the
  contract `jenis`, table below), `payload` = contract `data`. An unsent row of another kind is refused when written (CHECK `ck_outbox_unsent_kind`, migration 0008); one that is still there makes `ambil` answer 503
  `OUTBOX_KIND`. `POST /v1/outbox/acks {"event_ids": [...]}` (1..500) -> `{"acknowledged": n}`, sets `sent_at = now()`
  (= handed over), idempotent. `POST /v1/outbox/resends` (no body) runs `outbox_isi_awal()` and answers
  201 `{"queued": n}`: every row of the six tables (five before 0028) enqueued again with new event_ids; the agent calls it once per new
  PC identity (re-activation, a replaced PC, another SPBE code), since the cloud never saw what the old identity sent.
  The cloud answers a row it already holds `baru` again (a higher `seq`, same `updated_at`), counted in its daily cap. Errors 401, 422, 503 (a token file that is missing, open to group/other or not 64 hex
  is 503 `OUTBOX_TOKEN_FILE`; a wrong bearer 401 `OUTBOX_TOKEN`; English names since 2026-12-01, serah ambil, tandai and ulang before). `attempts`, `gate_events`, `checklists` are no longer enqueued. Never a seq cursor or
  range: a bigserial is taken at insert and committed later.
- One-off fill of existing rows (`outbox_isi_awal()`), in order: `companies`, `vehicles`, `crews` (since 0028),
  `documents`, `visits`, `overrides`.
- Gate photos (migration 0026, `edge/spbe_edge/foto_gate.py`; bpt spec 2026-12-21-spbe-foto-gate-twin): one gate
  CCTV frame per pass, WebP at most 960 px wide (never enlarged), kept in `gate_photos` and a file until acked; never in the outbox and never
  posted by the edge. Same bearer: `GET /v1/outbox/photos?limit=1..500` (default 50) -> `{"photos": [{"photo_id",
"visit_id", "jenis", "sha256", "size"}]}`, unsent only, oldest first; `visit_id` is the visit's data.id, `jenis`
  `masuk` (taken as the barrier opens) or `keluar` (since 2026-12-25 taken when the truck reaches the loop, at the
  latest 6 s after the barrier opens or when the pass ends), `sha256` 64 lowercase hex of the bytes. `GET /v1/outbox/photos/{photo_id}` -> the bytes,
  image/webp (404 `PHOTO_NOT_FOUND`: unknown, acked or file gone). `POST /v1/outbox/photo-acks {"photo_ids": [...]}`
  (1..500) -> `{"acknowledged": n}`, sets `sent_at = now()` and deletes the file, idempotent. The agent posts each
  photo to bpt `spbe.unggah_foto` once its visit's event was acked and acks it on `ok`, `sudah` or `tolak`. A photo
  still unsent 7 days after it was taken is given up by the list (marked sent, file deleted, a log line naming
  `photo_id` and `visit_id`), so it never holds the head of the list; at most 5000 photos or 500 MB wait unsent.
- Gate events (migration 0039, `edge/spbe_edge/events.py`; wire contract bpt `2026-12-29-kontrak-kejadian-v1`), same bearer, beside
  the outbox and never in it. Barrier moves (`gate_events` BARRIER) reach the cloud here, as code `BARRIER`, not as `palang` items; so does who used the tablet (`SIGN_IN`, `SIGN_OUT`, `STAFF_ACTION`, written by the web app, 2026-12-30). `GET /v1/outbox/site-events?limit=1..500` (default 200) -> `{"events": [{"id",
"revision", "code", "at", "until", "lane", "visit_id", "data"}]}`, unsent only, by `at` then `id`.
  `POST /v1/outbox/site-event-acks {"acks": [{"id", "revision", "result"}]}` (1..500; `result` 1..100 characters, no
  NUL: `baru`, `diperbarui`, `sudah` or `tolak:<alasan>`) -> `{"acked": n}`, sets `sent_at` and `result`; an ack of
  another revision than the row's changes nothing, so a rewritten event is sent again. The agent does not ack `tunda`; one
  that comes anyway is skipped, so the event stays unsent.
  `GET /v1/outbox/event-photos?limit=1..500` (default 50) -> `{"photos": [{"photo_id", "event_id", "kind", "sha256",
"size"}]}`, `kind` `cctv` or `plate` as stored, oldest first, only of an event already acked and not refused; a photo
  of a rewritten event waits until the new revision is acked. `GET /v1/outbox/event-photos/{photo_id}` and
  `POST /v1/outbox/event-photo-acks {"photo_ids": [...]}` work as the visit photos' routes. The list gives up (marked
  sent, file deleted, a log line) a photo of a refused event and one unsent for 7 days.
  A `PASSAGE` `data` may carry `checking: true` (a `NO` only the loop saw, not settled from the recording yet; a later revision
  drops the key), then reason `NO_VEHICLE`, `MOTORCYCLE` or `NOT_SEEN` (SPEC-EDGE 3.8). These need bpt cloud v0.0.165: an older one shows the raw reason.
  Needs agen-lokasi 1.7.0 and bpt cloud v0.0.159 or later; with an older one the events stay on the PC (at most 90 days).
- Failed face scans (2026-12-30, `edge/spbe_edge/face_failures.py`; wire contract bpt `2026-12-30-kontrak-wajah-gagal-v1`), same
  bearer, no table: `GET /v1/outbox/face-failures` -> `{"scans": [{"id", "at", "scan", "reason", "hint"}]}`, oldest first, those
  the cloud has not answered for (at most 1000 are kept); `scan` `register`, `gate` or `test`, `hint` null when there is none.
  `GET /v1/outbox/face-failures/{id}` -> the picture as WebP (404 `PHOTO_NOT_FOUND`: gone). `POST
/v1/outbox/face-failure-acks {"ids": [...]}` (1..500) -> `{"acknowledged": n}`: not listed again; the picture stays its 7 days
  on the PC. One still unsent by then is lost. Never a name, a plate, a crew or a visit. Needs agen-lokasi 1.8.0 and bpt cloud
  v0.0.161 or later; with an older one the pictures stay on the PC.

kind -> jenis: `visits` `visit`, `overrides` `override`, `vehicles` `kendaraan`, `companies` `perusahaan`,
`documents` `dokumen`, `crews` `awak` (0004 to 0026 left crews out; before 0004 also `transactions` `transaksi`,
`unloading_params` `bongkar`, `qc_samplings` `qc`; the cloud answers those `sudah` and stores nothing).

## Wire

`{"versi": 1, "kejadian": [{"event_id": <outbox.event_id>, "seq": <outbox.seq>, "jenis": <jenis>, "data":
<outbox.payload>}]}`, 1..500 items, at most 1 MB. Answer `{"message": {"versi": 1, "id": "<16 hex>", "hasil":
[{"event_id", "hasil": "baru"|"sudah"|"tolak", "alasan"?}]}}`.

The cloud upserts by the id in `data` and keeps the greater `(updated_at, seq)`; equal or older is `sudah`. `site_id` is
ignored (the SPBE comes from the PC's account).
Temporary codes (the agent retries with backoff): `batas-harian`, `bentrok`, `waktu-depan` (never permanent; NTP alarm; `updated_at` or `created_at` more than 5 min ahead of
the cloud: fix NTP), `tunda`. Everything else is permanent (quarantined on the PC, alarm).

### Changes after freeze (bpt contract §11; the wire is unchanged, still v1)

- An item with no usable `seq` sorts first and keeps its permanent code, so it never hides behind a later item.
- `langkah-penuh` is permanent: a visit holds at most 40 child rows (`bongkar` + `qc`); a new one past that is refused
  and quarantined, an update of a held row still applies. 40 is the bpt on-prem copy's own child cap per parent.
- `created_at` ahead of the cloud's clock by more than 5 minutes is `waktu-depan` (temporary), like `updated_at`, for
  every jenis. No lower bound on master rows (`perusahaan`, `kendaraan`, `awak`, `dokumen`: they can be years old).
- `created_at-rentang` is permanent for a `visit`, `transaksi` or `override` whose `created_at` is more than 5 minutes
  after its `updated_at` or older than 10 years: the bpt copy reconciles these per SPBE and day of `created_at`, and a
  row dated outside its windows would never be compared (a PC with a dead clock battery). It is quarantined with an alarm.
- 2026-11-17 (Abel): five jenis, and `visit.driver_name` (optional text 1..100, the text rules). `transaksi`, `bongkar`,
  `qc`, `awak` are retired: the cloud answers an old sender's item `sudah` without checking or storing its `data`, so
  `induk-tidak-ada` and `langkah-penuh` no longer occur. The cloud shows per visit: plate, company, driver, gate in,
  gate out, duration, state.

- 2026-12-15 (SPA/LO from the cloud, bpt §4.8/§4.8a wins on any difference): `dokumen` also carries the optional
  `source` (CLOUD|GATE), `created_by_name`, `reason`, `cloud_checked`. The downlink is the PC's local serah
  `POST /v1/inbox/documents` (same bearer as `/v1/outbox/*`, body cap 2 MB), body
  `{"dokumen": [item...], "waktu_server": iso}`; an item is the `dokumen` data plus `conflict` and up to 20
  `riwayat` rows `{id, at, by_name, origin, reason, changes: [{field, lama, baru}]}`. Answer `200 {"diterima": N}`
  with N the items received (a re-applied page answers the same N); `400` only for a bad envelope (not an object, `dokumen` not a list or over 500, `waktu_server` missing or bad;
  nothing written; an invalid single item, or one with a NUL character, is skipped and logged by id and field
  names, still counted in N, so it never blocks the pull), `413` over
  2 MB; `503 INBOX_RETRY` a database race (the page is rolled back, the agent retries). Per item: unknown id
  inserted; known id changes only when `updated_at` is strictly newer; a stored IN_USE or CONSUMED row keeps every
  field (only its history and `conflict` follow the cloud); status rank OPEN < CANCELLED < IN_USE < CONSUMED as the
  cloud's (contract 4.8): a status is never lowered (a pulled OPEN never reopens a CANCELLED row) and a higher one
  wins even on an older item (only the status moves); a live number clash flags the local GATE row `conflict`
  or makes the CLOUD-made item the conflict. The flagged row's update is queued, but the `documents` payload has no
  `conflict` field: the cloud sees only a newer row and flags clashes itself (`spbe.tandai_bentrok`, by
  `nomor_kunci` across SPBEs). Pulled writes queue no outbox row. A company the PC does not know yet is stored as a
  stub dated 2000-01-01 (never queued by `outbox_isi_awal`, overwritten by the real master row).
- 2026-12-16 (Abel): a `dokumen` may carry no quantity: `qty` `"0.000"` means "tanpa jumlah", both ways (the cloud
  sends it from `tarik_dokumen` and accepts 0 from spbe.kirim). The gate stores 0, shows "Tanpa jumlah", raises no
  `QTY_MISMATCH` against it, and its GR/GI gets `qty_document` and `variance` null.
- 2026-12-18 (master data from the cloud, `bpt.spbe.tarik_master`): agen-lokasi posts each page, minus its cursor
  fields, to the local serah `POST /v1/inbox/master` (same bearer, body cap 2 MB), body
  `{"mor", "perusahaan": [...], "kendaraan": [...], "awak": [...], "tag": [...], "waktu_server"}` with the cloud wire
  rows as they come (`id` = the cloud name, a UUID). Answer `200 {"diterima": {"perusahaan": n, "kendaraan": n,
"awak": n, "tag": n}}`; `400 INBOX_BODY` a bad envelope or over 500 rows in all; `422 INBOX_ROW` any bad row
  (type, length, enum, pattern, NUL): the whole page is refused, nothing written, the agent keeps its cursor;
  `413`; `503 INBOX_RETRY`/`INBOX_NO_SITE` as the documents inbox. Applied in one transaction, parents first,
  upsert by id (rows come in cloud-modified order, so the later wins), no outbox row. Mapping: `nama` → name;
  company `INACTIVE` → `deleted_at` (the edge company has no status; a deleted company is out of the pick lists, and its
  trucks are held at gate IN with `COMPANY_INACTIVE`, never at gate OUT; for a taken-over `<code>~<id>` row the company now
  holding that code decides);
  vehicle `BLOCKED` and crew `INACTIVE` as such; tag `REPLACED` → `REVOKED`, `didaftar_pada` → `issued_at`; a capacity
  of 0 → null; a crew's naive `consent_at` is read in the site's zone,
  and an empty one never overwrites a date given at the gate; plates and company codes that change hands inside one page
  are all released first, so the rows' order does not matter; a cloud crew gets the next local code
  (`AMT-003`, `DRV-003`), kept on later updates; its legacy `vehicle_id` and the tag's `tid` are not stored (the
  gate keys a truck by its ACTIVE tag's EPC). A vehicle or crew whose company is not here gets the stub company as
  above; a tag whose truck is not here is skipped (counted, logged by id). A live cloud row whose `code`,
  `plate_key` or `epc` a local row with another id holds takes it over: every foreign key to the local row moves
  to the cloud id and the local row is retired (soft-deleted, key renamed `<key>~<id12>`, a tag also `REVOKED`);
  a retired row the cloud sends again stays retired. A deleted cloud row never takes a live key: it is stored as
  `<key>#<id12>`. Local rows the cloud does not name stay untouched.
- 2026-12-22 (daftar tablet, contract C2): the master page may carry `"setelan": {"daftar_tablet": bool}`. The inbox
  stores it as `gate_settings` `tablet_register` in the same transaction (only when it changes). A page without
  `setelan` keeps the stored value; a malformed one (not an object, or `daftar_tablet` not a bool) is ignored and
  logged, and never fails the page. On, the tablet shows Daftar Baru to the gate keeper. The reason of a manual
  SPA/LO is optional whatever this switch says (2026-12-25; the web stores "Dibuat manual di tablet": the DB and the cloud need one).

Display fields, per jenis: `visit` `plate`, `vehicle_type`, `company_code`, `company_name`, `document_type`,
`document_number`, `crew_code`, `driver_name`; `override` `lane_code`, `plate`, `user_code`; `kendaraan`/`dokumen`
`company_code`, `company_name` (`dokumen` also `plate`).

## JSON Schema (draft 2020-12, copy of the bpt contract §9)

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://perta-pas.invalid/schema/spbe-kirim-v1.json",
  "title": "bpt.spbe.kirim v1",
  "type": "object",
  "additionalProperties": false,
  "required": ["versi", "kejadian"],
  "properties": {
    "versi": { "const": 1 },
    "kejadian": {
      "type": "array",
      "minItems": 1,
      "maxItems": 500,
      "items": { "$ref": "#/$defs/kejadian" }
    }
  },
  "$defs": {
    "uuid": {
      "type": "string",
      "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
    },
    "uuid_n": { "anyOf": [{ "$ref": "#/$defs/uuid" }, { "type": "null" }] },
    "waktu": {
      "type": "string",
      "maxLength": 40,
      "pattern": "^(20)[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$"
    },
    "waktu_n": { "anyOf": [{ "$ref": "#/$defs/waktu" }, { "type": "null" }] },
    "tanggal_n": {
      "anyOf": [{ "type": "string", "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}$" }, { "type": "null" }]
    },
    "desimal": { "type": "string", "pattern": "^-?[0-9]{1,11}(\\.[0-9]{1,3})?$" },
    "desimal_n": { "anyOf": [{ "$ref": "#/$defs/desimal" }, { "type": "null" }] },
    "aman": { "type": "string", "pattern": "^[^<>\\u0000-\\u001f\\u007f-\\u009f\\u2028\\u2029]*$" },
    "kode": { "type": "string", "pattern": "^[A-Za-z0-9._-]{1,20}$" },
    "kode_n": { "anyOf": [{ "$ref": "#/$defs/kode" }, { "type": "null" }] },
    "plat": { "allOf": [{ "$ref": "#/$defs/aman" }, { "minLength": 1, "maxLength": 20 }] },
    "plat_n": { "anyOf": [{ "$ref": "#/$defs/plat" }, { "type": "null" }] },
    "nama_pt": { "allOf": [{ "$ref": "#/$defs/aman" }, { "minLength": 1, "maxLength": 100 }] },
    "no_dok": { "allOf": [{ "$ref": "#/$defs/aman" }, { "minLength": 1, "maxLength": 50 }] },
    "no_dok_n": { "anyOf": [{ "$ref": "#/$defs/no_dok" }, { "type": "null" }] },
    "erp_n": {
      "anyOf": [
        { "allOf": [{ "$ref": "#/$defs/aman" }, { "minLength": 1, "maxLength": 64 }] },
        { "type": "null" }
      ]
    },
    "baris": {
      "type": "object",
      "required": ["id", "created_at", "updated_at"],
      "properties": {
        "id": { "$ref": "#/$defs/uuid" },
        "created_at": { "$ref": "#/$defs/waktu" },
        "updated_at": { "$ref": "#/$defs/waktu" },
        "deleted_at": { "$ref": "#/$defs/waktu_n" }
      }
    },
    "kejadian": {
      "type": "object",
      "additionalProperties": false,
      "required": ["event_id", "seq", "jenis", "data"],
      "properties": {
        "event_id": { "$ref": "#/$defs/uuid" },
        "seq": { "type": "integer", "minimum": 1, "maximum": 9007199254740991 },
        "jenis": {
          "enum": [
            "visit",
            "transaksi",
            "override",
            "bongkar",
            "qc",
            "kendaraan",
            "perusahaan",
            "dokumen",
            "awak"
          ]
        },
        "data": { "type": "object" }
      },
      "allOf": [
        {
          "if": { "properties": { "jenis": { "const": "visit" } } },
          "then": { "properties": { "data": { "$ref": "#/$defs/visit" } } }
        },
        {
          "if": { "properties": { "jenis": { "const": "transaksi" } } },
          "then": { "properties": { "data": { "$ref": "#/$defs/transaksi" } } }
        },
        {
          "if": { "properties": { "jenis": { "const": "override" } } },
          "then": { "properties": { "data": { "$ref": "#/$defs/override" } } }
        },
        {
          "if": { "properties": { "jenis": { "const": "bongkar" } } },
          "then": { "properties": { "data": { "$ref": "#/$defs/bongkar" } } }
        },
        {
          "if": { "properties": { "jenis": { "const": "qc" } } },
          "then": { "properties": { "data": { "$ref": "#/$defs/qc" } } }
        },
        {
          "if": { "properties": { "jenis": { "const": "kendaraan" } } },
          "then": { "properties": { "data": { "$ref": "#/$defs/kendaraan" } } }
        },
        {
          "if": { "properties": { "jenis": { "const": "perusahaan" } } },
          "then": { "properties": { "data": { "$ref": "#/$defs/perusahaan" } } }
        },
        {
          "if": { "properties": { "jenis": { "const": "dokumen" } } },
          "then": { "properties": { "data": { "$ref": "#/$defs/dokumen" } } }
        },
        {
          "if": { "properties": { "jenis": { "const": "awak" } } },
          "then": { "properties": { "data": { "$ref": "#/$defs/awak" } } }
        }
      ]
    },
    "visit": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": [
        "flow",
        "vehicle_id",
        "in_attempt_id",
        "gate_in_at",
        "state",
        "flags",
        "plate",
        "vehicle_type",
        "company_code",
        "company_name"
      ],
      "properties": {
        "site_id": { "$ref": "#/$defs/uuid_n" },
        "flow": { "enum": ["RECEIVING", "DISPATCH"] },
        "vehicle_id": { "$ref": "#/$defs/uuid" },
        "crew_id": { "$ref": "#/$defs/uuid_n" },
        "document_id": { "$ref": "#/$defs/uuid_n" },
        "in_attempt_id": { "$ref": "#/$defs/uuid" },
        "out_attempt_id": { "$ref": "#/$defs/uuid_n" },
        "gate_in_at": { "$ref": "#/$defs/waktu" },
        "gate_out_at": { "$ref": "#/$defs/waktu_n" },
        "state": { "enum": ["IN_SITE", "COMPLETED", "CANCELLED"] },
        "flags": {
          "type": "array",
          "maxItems": 20,
          "uniqueItems": true,
          "items": { "type": "string", "pattern": "^[A-Z0-9_]{1,40}$" }
        },
        "plate": { "$ref": "#/$defs/plat" },
        "vehicle_type": { "enum": ["SKID_TANK", "AGENT_TRUCK"] },
        "company_code": { "$ref": "#/$defs/kode" },
        "company_name": { "$ref": "#/$defs/nama_pt" },
        "document_type": { "enum": ["SPA", "LO", "DO", "SPP", "BPPK", null] },
        "document_number": { "$ref": "#/$defs/no_dok_n" },
        "crew_code": { "$ref": "#/$defs/kode_n" },
        "driver_name": { "anyOf": [{ "$ref": "#/$defs/nama_pt" }, { "type": "null" }] }
      }
    },
    "transaksi": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": ["visit_id", "kind", "qty", "uom", "plate"],
      "properties": {
        "visit_id": { "$ref": "#/$defs/uuid" },
        "kind": { "enum": ["GR", "GI"] },
        "document_id": { "$ref": "#/$defs/uuid_n" },
        "qty": { "$ref": "#/$defs/desimal" },
        "uom": { "enum": ["KG", "CYL"] },
        "qty_document": { "$ref": "#/$defs/desimal_n" },
        "variance": { "$ref": "#/$defs/desimal_n" },
        "posted_to_erp_at": { "$ref": "#/$defs/waktu_n" },
        "erp_ref": { "$ref": "#/$defs/erp_n" },
        "plate": { "$ref": "#/$defs/plat" },
        "document_number": { "$ref": "#/$defs/no_dok_n" }
      }
    },
    "override": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": ["attempt_id", "hold_code", "action", "reason", "lane_code"],
      "properties": {
        "attempt_id": { "$ref": "#/$defs/uuid" },
        "user_id": { "$ref": "#/$defs/uuid_n" },
        "hold_code": { "type": "string", "pattern": "^[A-Z0-9_]{1,40}$" },
        "action": { "enum": ["ALLOW", "REJECT"] },
        "reason": { "allOf": [{ "$ref": "#/$defs/aman" }, { "minLength": 2, "maxLength": 500 }] },
        "lane_code": { "$ref": "#/$defs/kode" },
        "plate": { "$ref": "#/$defs/plat_n" },
        "user_code": { "$ref": "#/$defs/kode_n" }
      }
    },
    "bongkar": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": ["visit_id", "phase", "level_pct", "pressure_kgcm2", "temp_c", "source", "ts"],
      "properties": {
        "visit_id": { "$ref": "#/$defs/uuid" },
        "phase": { "enum": ["START", "END"] },
        "level_pct": { "type": "number", "minimum": 0, "maximum": 100 },
        "pressure_kgcm2": { "type": "number", "minimum": 0, "maximum": 50 },
        "temp_c": { "type": "number", "minimum": -20, "maximum": 80 },
        "source": { "enum": ["MANUAL", "ATG"] },
        "ts": { "$ref": "#/$defs/waktu" },
        "user_id": { "$ref": "#/$defs/uuid_n" },
        "user_code": { "$ref": "#/$defs/kode_n" }
      }
    },
    "qc": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": ["visit_id", "samples"],
      "properties": {
        "visit_id": { "$ref": "#/$defs/uuid" },
        "samples": {
          "type": "array",
          "minItems": 1,
          "maxItems": 100,
          "items": {
            "type": "object",
            "additionalProperties": false,
            "required": ["weight_kg", "leak_ok"],
            "properties": {
              "weight_kg": { "type": "number", "exclusiveMinimum": 0, "maximum": 100 },
              "leak_ok": { "type": "boolean" }
            }
          }
        },
        "user_id": { "$ref": "#/$defs/uuid_n" },
        "user_code": { "$ref": "#/$defs/kode_n" }
      }
    },
    "kendaraan": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": [
        "plate_display",
        "plate_key",
        "type",
        "company_id",
        "status",
        "company_code",
        "company_name"
      ],
      "properties": {
        "plate_display": { "$ref": "#/$defs/plat" },
        "plate_key": { "type": "string", "pattern": "^[A-Z0-9]{1,15}$" },
        "type": { "enum": ["SKID_TANK", "AGENT_TRUCK"] },
        "company_id": { "$ref": "#/$defs/uuid" },
        "capacity_kg": { "$ref": "#/$defs/desimal_n" },
        "capacity_cylinders": {
          "anyOf": [{ "type": "integer", "minimum": 1, "maximum": 100000 }, { "type": "null" }]
        },
        "kir_valid_until": { "$ref": "#/$defs/tanggal_n" },
        "status": { "enum": ["ACTIVE", "BLOCKED"] },
        "company_code": { "$ref": "#/$defs/kode" },
        "company_name": { "$ref": "#/$defs/nama_pt" }
      }
    },
    "perusahaan": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": ["code", "name", "kind"],
      "properties": {
        "code": { "$ref": "#/$defs/kode" },
        "name": { "$ref": "#/$defs/nama_pt" },
        "kind": { "enum": ["TRANSPORTER", "AGENT"] }
      }
    },
    "dokumen": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": [
        "type",
        "number",
        "company_id",
        "qty",
        "uom",
        "product",
        "valid_from",
        "valid_to",
        "status",
        "company_code",
        "company_name"
      ],
      "properties": {
        "site_id": { "$ref": "#/$defs/uuid_n" },
        "type": { "enum": ["SPA", "LO", "DO", "SPP", "BPPK"] },
        "number": { "$ref": "#/$defs/no_dok" },
        "company_id": { "$ref": "#/$defs/uuid" },
        "vehicle_id": { "$ref": "#/$defs/uuid_n" },
        "qty": { "$ref": "#/$defs/desimal" },
        "uom": { "enum": ["KG", "CYL"] },
        "product": { "enum": ["LPG_BULK", "LPG_3KG", "LPG_5_5KG", "LPG_12KG", "LPG_50KG"] },
        "valid_from": { "$ref": "#/$defs/waktu" },
        "valid_to": { "$ref": "#/$defs/waktu" },
        "status": { "enum": ["OPEN", "IN_USE", "CONSUMED", "CANCELLED"] },
        "erp_ref": { "$ref": "#/$defs/erp_n" },
        "company_code": { "$ref": "#/$defs/kode" },
        "company_name": { "$ref": "#/$defs/nama_pt" },
        "plate": { "$ref": "#/$defs/plat_n" }
      }
    },
    "awak": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": ["code", "role", "company_id", "status", "company_code", "company_name"],
      "properties": {
        "code": { "$ref": "#/$defs/kode" },
        "role": { "enum": ["AMT", "DRIVER"] },
        "company_id": { "$ref": "#/$defs/uuid" },
        "license_valid_until": { "$ref": "#/$defs/tanggal_n" },
        "status": { "enum": ["ACTIVE", "INACTIVE"] },
        "consent_at": { "$ref": "#/$defs/waktu_n" },
        "company_code": { "$ref": "#/$defs/kode" },
        "company_name": { "$ref": "#/$defs/nama_pt" },
        "face_registered": { "type": "boolean" },
        "face_at": { "$ref": "#/$defs/waktu" }
      }
    },
    "jawaban": {
      "type": "object",
      "additionalProperties": false,
      "required": ["versi", "id", "hasil"],
      "properties": {
        "versi": { "const": 1 },
        "id": { "type": "string", "pattern": "^[0-9a-f]{16}$" },
        "kode": { "const": "sibuk" },
        "hasil": {
          "type": "array",
          "items": {
            "type": "object",
            "additionalProperties": false,
            "required": ["event_id", "hasil"],
            "properties": {
              "event_id": { "$ref": "#/$defs/uuid_n" },
              "hasil": { "enum": ["baru", "sudah", "tolak"] },
              "alasan": { "type": "string", "pattern": "^[a-z0-9_-]{1,40}$" }
            }
          }
        }
      }
    }
  }
}
```
