# Fase 4.1: complete outbox for the bpt cloud (Implementation Plan)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** every write to the nine contract tables leaves one outbox row in the contract's `data` shape, in the same
transaction, numbered by `seq`, and a localhost endpoint hands those rows to `agen-lokasi`, which posts them to
`bpt.spbe.kirim`.

**Architecture:** the outbox for the nine tables moves from application code into PostgreSQL: one Alembic migration
adds `outbox.seq bigserial`, a SQL function `outbox_data(kind, id)` that builds the contract `data` (display fields
joined, excluded fields never selected, decimals as text, UTC ISO times), an AFTER INSERT OR UPDATE trigger on each
of the nine tables that inserts the outbox row, and a BEFORE trigger that sets `updated_at = clock_timestamp()`. So
the web (TS, raw SQL), the edge controller (`update(Document)`), `face.py` and the seed all enqueue without a call
site to forget. The edge-only kinds (`attempts`, `gate_events`, `checklists`) leave the outbox: their consumer (the
spbe-gate central) is gone, so Python's `enqueue()` and its calls are deleted and the outbox holds only contract
rows. A second, loopback-only FastAPI app (`spbe_edge/serah.py`, 127.0.0.1:8471, served by the same `spbe-edge`
process, never behind the web's `/api` proxy) hands the rows to `agen-lokasi` (hand-off interface fixed by the
Phase 3 plan).

**Tech Stack:** PostgreSQL 16 (pgserver in dev/test), Alembic, SQLAlchemy async, FastAPI, Next.js route handlers +
zod, vitest (`make test-web-db`), pytest (`make test-edge`).

**Spec:** bpt `docs/superpowers/specs/2026-11-14-kontrak-spbe-v1.md` (sections 2, 4, 8, 9: authoritative), mirror
`docs/SPEC-SYNC-BPT.md`; device contract `2026-11-14-kontrak-perangkat-v1.md` section 8 (agent); master plan
bpt `docs/superpowers/plans/2026-11-14-integrasi-lokasi-cloud.md` Task 4.1.

Branch: `feat/outbox-bpt` from `dev` (`git switch -c feat/outbox-bpt dev`). PR to `dev`.

## Global Constraints

- Contract v1 is frozen: key names, required/optional, formats exactly as bpt `kontrak-spbe-v1.md` §4. A JSON copy
  of its §9 schema is the test oracle (`edge/tests/fixtures/spbe-kirim-v1.json`).
- Never in a payload: `face_templates`/`embedding_enc`, `frame_ref`, `photo_ref`, `photo_refs`, `signature_ref`,
  crew `name`, `license_no`, `agent_rep_name`, `pin_hash`, `payload`, `notes`, `site_id` is allowed (ignored by the cloud).
- Decimals (`Numeric(14,3)`) as JSON strings; uuids lowercase; timestamps `YYYY-MM-DDTHH:MM:SS.ffffffZ` (UTC);
  dates `YYYY-MM-DD`.
- `updated_at` on the nine tables = `clock_timestamp()`, never `now()`.
- Hand-off (binding, Phase 3 plan): `GET http://127.0.0.1:8471/serah/v1/ambil?batas=1..500` ->
  `{"baris": [{"event_id", "seq", "kind", "payload"}]}`, unsent rows (`sent_at IS NULL`) by `seq`, `kind` = the
  contract `jenis`, `payload` = the contract `data`; `POST /serah/v1/tandai {"event_ids": [...]}` sets
  `sent_at = now()`, idempotent; `Authorization: Bearer <64 hex>` from a 0600 token file (path configurable); errors
  401, 422, 503 only. Never a seq cursor, never "seq up to" (a bigserial is taken at insert and committed later). The
  agent never touches PostgreSQL.
- Free text typed into a form (company name, document number, QC agent representative, licence number, override
  reason, crew name) refuses `` < > " ' & ` `` with reason `UNSAFE_TEXT`, message "Teks tidak boleh berisi tanda < > " ' & atau `."
- Repo rules: MAINT-7 (docs with code), MAINT-8 (one-line why comments), GIT-1 (Conventional Commits, no AI
  attribution), no hand edit of applied migrations or lockfiles (`uv add --dev` writes `uv.lock`).
- Shell in this plan: one simple command per call, no `$(...)`, backticks, loops, subshells, no `rm -rf`.

## Review Focus

1. Existing rows on a PC that already has data: the migration's one-off fill must enqueue every live and soft-deleted
   row of the nine tables in the contract order (companies first, qc last), or the cloud answers `induk-tidak-ada`
   for children. Test: `test_fill_enqueues_every_row_in_contract_order` (Task 1).
2. Text stored before this branch with `<` or `>` (a company typed earlier): the cloud refuses it permanently
   (`teks-tidak-aman`). The fill must not hide it; `tools/outbox_periksa.py`-style audit is out of scope, but Task 5's
   runbook step lists `SELECT ... WHERE name ~ '[<>]'` per text column before the first agent start.
3. Two transactions updating one document (lane IN marks IN_USE while the web cancels it): the later commit must
   carry the later `updated_at`. Test: `test_updated_at_is_clock_time` (Task 1).
4. A row committed late with a lower `seq` than rows already handed over (a long web transaction): it must still be
   returned by the next `ambil`, since `tandai` names event_ids, never a range. Test:
   `test_late_commit_is_still_handed_over` (Task 4).
5. Crew consent withdrawn: the crew row goes out with `consent_at` null and no face data, and the face templates are
   deleted. Test: `test_consent_withdrawn_goes_out_without_face_data` (Task 2).

## File map

| File                                                                                                                            | Task | Responsibility                                                                                   |
| ------------------------------------------------------------------------------------------------------------------------------- | ---- | ------------------------------------------------------------------------------------------------ |
| `edge/migrations/versions/0003_outbox_bpt.py` (create)                                                                          | 1    | `seq`, `outbox_uuid7`, `outbox_waktu`, `outbox_data`, triggers, `outbox_isi_awal` + its one call |
| `edge/spbe_edge/db/models.py` (modify `Outbox`)                                                                                 | 1    | `seq` column, index on unsent by `seq`                                                           |
| `edge/spbe_edge/db/outbox.py` (delete), `orchestrator/controller.py` (modify: drop every `enqueue`)                             | 1    | the outbox is the triggers' only                                                                 |
| `edge/tests/test_outbox.py` (modify), `edge/tests/fixtures/spbe-kirim-v1.json` (create)                                         | 1, 2 | contract shape per kind                                                                          |
| `edge/spbe_edge/text.py` (create)                                                                                               | 2    | `aman(s)`                                                                                        |
| `edge/spbe_edge/api/lanes.py`, `orchestrator/controller.py`, `api/face.py` (modify)                                             | 2    | override user, unsafe text                                                                       |
| `edge/tests/test_api_lanes.py`, `test_api_face.py`, `test_scenarios.py` (modify)                                                | 2    |                                                                                                  |
| `apps/web/src/server/text.ts` (create), `http.ts`, `companies.ts`, `documents.ts`, `visits.ts`, `crews.ts` (modify)             | 3    | `safeText`, `UNSAFE_TEXT`                                                                        |
| `apps/web/messages/id.json`, `en.json` (modify)                                                                                 | 3    | `errors.UNSAFE_TEXT`                                                                             |
| `apps/web/src/server/outbox.int.test.ts` (create)                                                                               | 3    | one outbox row per web write                                                                     |
| `edge/spbe_edge/serah.py` (create), `main.py`, `config.py`, `config.example.yaml`, `config.dev.yaml`, `tools/stack.py` (modify) | 4    | the hand-off on 127.0.0.1:8471                                                                   |
| `edge/tests/test_serah.py` (create)                                                                                             | 4    |                                                                                                  |
| `edge/spbe_edge/sync/kirim_bpt.py` (create), `edge/tests/test_kirim_bpt.py` (create)                                            | 5    | minimal sender for the e2e proof                                                                 |
| `docs/SPEC-EDGE.md` §8, `docs/SPEC-DATA.md`, `docs/SPEC-SYNC-BPT.md`, `docs/PROGRESS.md`, `docs/TODO.md`, `README.md`           | 6    |                                                                                                  |

---

### Task 1: Outbox in the database (migration 0003)

**Files:**

- Create: `edge/migrations/versions/0003_outbox_bpt.py`, `edge/tests/fixtures/spbe-kirim-v1.json`
- Modify: `edge/spbe_edge/db/models.py` (class `Outbox`), `edge/spbe_edge/orchestrator/controller.py` (delete the
  `enqueue` import and its six calls), `edge/tests/test_outbox.py`, `edge/tests/test_scenarios.py`,
  `edge/pyproject.toml` (dev dependency `jsonschema`, via `uv add --dev jsonschema`)
- Delete: `edge/spbe_edge/db/outbox.py` (`git rm`)

**Interfaces:**

- Produces (SQL, used by every later task and by the agent): `outbox.seq bigint NOT NULL UNIQUE` (bigserial);
  functions `outbox_uuid7() -> uuid`, `outbox_waktu(timestamptz) -> text`, `outbox_data(kind text, id uuid) -> jsonb`,
  `outbox_isi_awal() -> void`; triggers `outbox_jam` (BEFORE INSERT OR UPDATE, sets `updated_at`) and `outbox_tulis`
  (AFTER INSERT OR UPDATE, inserts the outbox row) on `companies, vehicles, crews, documents, visits, transactions,
overrides, unloading_params, qc_samplings`.
- Produces: the outbox holds only the nine contract tables' rows (`kind` = table name, contract §8). The migration
  marks every unsent row of another kind (`attempts`, `gate_events`, `checklists`) `sent_at = now()`: nothing reads
  them since central is gone, and the logbook stays in its own tables. Task 4 maps table name -> jenis with
  `JENIS: dict[str, str]` = `{"visits": "visit", "transactions": "transaksi", "overrides": "override",
"unloading_params": "bongkar", "qc_samplings": "qc", "vehicles": "kendaraan", "companies": "perusahaan",
"documents": "dokumen", "crews": "awak"}`, defined in `spbe_edge/serah.py`.

- [ ] **Step 1: Copy the schema oracle**

Copy the JSON block of bpt `kontrak-spbe-v1.md` §9 verbatim into `edge/tests/fixtures/spbe-kirim-v1.json`. Then:

Run: `uv add --dev jsonschema` (in `edge/`)
Expected: `uv.lock` and `pyproject.toml` updated, exit 0.

- [ ] **Step 2: Write the failing tests in `edge/tests/test_outbox.py`**

Helpers at the top of the file:

```python
SCHEMA = json.loads((Path(__file__).parent / "fixtures" / "spbe-kirim-v1.json").read_text())
EXCLUDED = {"face_templates", "embedding_enc", "frame_ref", "photo_ref", "photo_refs", "signature_ref",
            "license_no", "agent_rep_name", "pin_hash", "payload", "notes"}

def valid(jenis: str, data: dict[str, object]) -> None:
    """One item through the contract's schema (Draft202012Validator, the $defs of the file)."""
    item = {"event_id": "019a8f3e-7c11-7a2b-9d1e-3f5a6b7c8d90", "seq": 1, "jenis": jenis, "data": data}
    jsonschema.Draft202012Validator(SCHEMA).validate({"versi": 1, "kejadian": [item]})

async def sent(s: AsyncSession, kind: str, row_id: uuid.UUID) -> list[m.Outbox]:
    """The outbox rows of one row, oldest seq first."""
```

Tests (each asserts exactly what its name says):

- `test_seed_rows_reach_the_outbox_in_contract_shape`: after the seed (fixture `db`), for every `kind` in `JENIS`
  present (`companies`, `vehicles`, `crews`, `documents`), every outbox row passes `valid(JENIS[kind], payload)`,
  and `EXCLUDED.isdisjoint(payload)`; crews' payloads have no `"name"` key.
- `test_each_kind_matches_the_contract`: insert one row of each of `visits`, `transactions`, `overrides` (with
  `photo_ref="x.jpg"`), `unloading_params`, `qc_samplings` (with `agent_rep_name="Budi"`, `signature_ref="s.png"`,
  `samples=[{"weight_kg": 3.0, "leak_ok": True}]`) through the ORM in one transaction (an attempt first); each newest
  outbox row passes `valid`; the override's payload has `lane_code == "IN-1"`; the visit's has `plate`,
  `company_code`, `document_number` equal to the joined rows'; `Decimal(payload["qty"]) == Decimal("15000")` and
  `isinstance(payload["qty"], str)`.
- `test_seq_increases`: three writes in three transactions; their outbox `seq` strictly increase.
- `test_updated_at_is_clock_time`: in ONE transaction update a company's name twice with `await asyncio.sleep(0.01)`
  between; the two outbox payloads' `updated_at` strictly increase, and the second is later than `SELECT now()` of
  that transaction.
- `test_only_contract_kinds_reach_the_outbox`: after playing `receiving_happy.yaml` (`run_scenario`), every outbox
  row's `kind` is one of the nine tables and there is exactly one `visits` row for the visit's id
  (replaces `test_scenarios.py::test_each_change_reaches_the_outbox_with_its_row`, which is deleted).
- `test_fill_enqueues_every_row_in_contract_order`: `TRUNCATE outbox`, then `SELECT outbox_isi_awal()`; one row per
  live or soft-deleted row of the nine tables, and the kinds in `seq` order are a non-decreasing walk over
  `["companies", "vehicles", "crews", "documents", "visits", "transactions", "overrides", "unloading_params",
"qc_samplings"]`.
- Change `test_no_row_no_event` to a company insert in a transaction that raises: outbox count unchanged.
- Delete `test_a_row_goes_out_as_it_now_stands` (attempts no longer go out); change `test_amounts_go_out_exact` to
  update the seeded SPA and read its newest `documents` outbox row.

- [ ] **Step 3: Run them to see them fail**

Run: `make test-edge`
Expected: FAIL, `UndefinedColumn: column "seq"` / `function outbox_isi_awal() does not exist`.

- [ ] **Step 4: Write migration `0003_outbox_bpt.py`** (`revision = "0003"`, `down_revision = "0002"`)

`upgrade()` runs, with `op.execute`, in this order:

1. `ALTER TABLE outbox ADD COLUMN seq bigserial NOT NULL`, `CREATE UNIQUE INDEX uq_outbox_seq ON outbox (seq)`,
   `DROP INDEX ix_outbox_unsent`, `CREATE INDEX ix_outbox_unsent ON outbox (seq) WHERE sent_at IS NULL`.
2. The functions. Bodies the spec fixes (the key list of each jenis is contract §4; excluded keys are simply never
   selected):

```sql
CREATE FUNCTION outbox_uuid7() RETURNS uuid LANGUAGE sql VOLATILE AS $$
  SELECT encode(set_bit(set_bit(overlay(uuid_send(gen_random_uuid()) PLACING
    substring(int8send(floor(extract(epoch FROM clock_timestamp()) * 1000)::bigint) FROM 3)
    FROM 1 FOR 6), 52, 1), 53, 1), 'hex')::uuid $$;

CREATE FUNCTION outbox_waktu(t timestamptz) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT to_char(t AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"') $$;
```

`outbox_data(kind text, id uuid) RETURNS jsonb LANGUAGE plpgsql STABLE`: a `CASE kind` with one
`SELECT jsonb_build_object(...) INTO d FROM <table> x LEFT JOIN ... WHERE x.id = $2` per kind; every branch starts
with `'id', x.id, 'created_at', outbox_waktu(x.created_at), 'updated_at', outbox_waktu(x.updated_at),
'deleted_at', outbox_waktu(x.deleted_at)`; numerics `x.qty::text`; dates `to_char(d, 'YYYY-MM-DD')`; then per kind:

| kind             | keys after the four common ones (joins)                                                                                                                                                                                                                                                                                                                  |
| ---------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| visits           | `site_id, flow, vehicle_id, crew_id, document_id, in_attempt_id, out_attempt_id, gate_in_at, gate_out_at, state, flags` (`to_jsonb(x.flags)`), `plate` = v.plate_display, `vehicle_type` = v.type, `company_code`/`company_name` = c.code/c.name (c = the vehicle's company), `document_type`/`document_number` = d.type/d.number, `crew_code` = cr.code |
| transactions     | `visit_id, kind, document_id, qty, uom, qty_document, variance, posted_to_erp_at, erp_ref`, `plate` (visit's vehicle), `document_number`                                                                                                                                                                                                                 |
| overrides        | `attempt_id, user_id, hold_code, action, reason`, `lane_code` = l.code (attempt's lane), `plate` (attempt's vehicle, may be null), `user_code` = u.code                                                                                                                                                                                                  |
| unloading_params | `visit_id, phase, level_pct, pressure_kgcm2, temp_c, source, ts, user_id, user_code`                                                                                                                                                                                                                                                                     |
| qc_samplings     | `visit_id, samples` = `(SELECT jsonb_agg(jsonb_build_object('weight_kg', (e->>'weight_kg')::float8, 'leak_ok', (e->>'leak_ok')::boolean)) FROM jsonb_array_elements(x.samples) e)`, `user_id, user_code`                                                                                                                                                 |
| vehicles         | `plate_display, plate_key, type, company_id, capacity_kg, capacity_cylinders, kir_valid_until, status, company_code, company_name`                                                                                                                                                                                                                       |
| companies        | `code, name, kind`                                                                                                                                                                                                                                                                                                                                       |
| documents        | `site_id, type, number, company_id, vehicle_id, qty, uom, product, valid_from, valid_to, status, erp_ref, company_code, company_name, plate`                                                                                                                                                                                                             |
| crews            | `code, role, company_id, license_valid_until, status, consent_at, company_code, company_name`                                                                                                                                                                                                                                                            |

`ELSE RAISE EXCEPTION 'outbox_data: %', kind`.

```sql
CREATE FUNCTION outbox_jam() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at := clock_timestamp(); RETURN NEW; END $$;

CREATE FUNCTION outbox_tulis() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO outbox (event_id, kind, payload)
  VALUES (outbox_uuid7(), TG_TABLE_NAME, outbox_data(TG_TABLE_NAME, NEW.id));
  RETURN NULL;
END $$;
```

3. For each of the nine tables (a Python `for` in the migration, `KIRIM` tuple in contract order):
   `CREATE TRIGGER outbox_jam BEFORE INSERT OR UPDATE ON <t> FOR EACH ROW EXECUTE FUNCTION outbox_jam()` and
   `CREATE TRIGGER outbox_tulis AFTER INSERT OR UPDATE ON <t> FOR EACH ROW EXECUTE FUNCTION outbox_tulis()`.
4. `outbox_isi_awal()`: `FOREACH t IN ARRAY <the nine in contract order> LOOP EXECUTE format('INSERT INTO outbox
(event_id, kind, payload) SELECT outbox_uuid7(), %L, outbox_data(%L, id) FROM %I ORDER BY created_at, id', t, t,
t); END LOOP;`, then `UPDATE outbox SET sent_at = now() WHERE sent_at IS NULL` (rows of the old `_columns` shape
   and the edge-only kinds: never sent), then `SELECT outbox_isi_awal()` once (empty DB: no rows).

`downgrade()`: drop the 18 triggers, the five functions, the index, the column; recreate the old `ix_outbox_unsent`
on `created_at`.

- [ ] **Step 5: Model, controller, delete `enqueue`**

`models.Outbox`: add `seq: Mapped[int] = mapped_column(BigInteger, server_default=text("nextval('outbox_seq_seq'::regclass)"), unique=True)`,
and the `ix_outbox_unsent` Index on `"seq"` (same `postgresql_where`); comment "agen-lokasi takes unsent rows by seq
(serah.py); DB triggers write them (migration 0003)". `git rm edge/spbe_edge/db/outbox.py`; in `controller.py`
remove the import and the six `await enqueue(...)` lines (the `s.add`/`s.flush` around them stay: the rows are still
written). Fix the controller's module docstring ("their outbox events" -> the nine tables' triggers).

- [ ] **Step 6: Run the tests**

Run: `make test-edge`
Expected: PASS (ruff, mypy, pytest all green).

- [ ] **Step 7: Web data tests still green**

Run: `make test-web-db`
Expected: PASS (its schema is migrated with Alembic, so the triggers run under every web test too).

- [ ] **Step 8: Commit**

```bash
git add edge/migrations/versions/0003_outbox_bpt.py edge/spbe_edge/db/models.py edge/spbe_edge/orchestrator/controller.py edge/tests/test_outbox.py edge/tests/test_scenarios.py edge/tests/fixtures/spbe-kirim-v1.json edge/pyproject.toml edge/uv.lock
git commit -m "feat(edge): outbox rows in the bpt contract shape from DB triggers"
```

### Task 2: Edge write paths (override user, crews, documents, unsafe text)

**Files:**

- Create: `edge/spbe_edge/text.py`
- Modify: `edge/spbe_edge/api/lanes.py` (`override`), `edge/spbe_edge/orchestrator/controller.py` (`override`),
  `edge/spbe_edge/api/face.py` (`create_crew`), `edge/tests/test_api_lanes.py`, `edge/tests/test_api_face.py`,
  `edge/tests/test_scenarios.py`

**Interfaces:**

- Consumes: Task 1 triggers, `JENIS`.
- Produces: `spbe_edge.text.TIDAK_AMAN: frozenset[str]` = ``frozenset('<>"\'&`')``, `aman(s: str) -> bool`;
  `LaneController.override(action: str, reason: str, user_id: uuid.UUID | None = None) -> None`; the edge's 422
  body for unsafe text `{"detail": {"reason": "UNSAFE_TEXT"}}` (the `face._problem` shape).

- [ ] **Step 1: Failing tests**

- `test_api_lanes.py::test_override_records_the_gate_keeper`: drive a lane into HOLD as the existing override test
  does, POST `/api/lanes/IN-1/override` with header `x-staff-id: <seeded GATE_KEEPER users.id>`; the `overrides`
  row's `user_id` equals it and its newest outbox payload has `user_code` equal to that user's code.
- `test_api_lanes.py::test_override_unknown_staff_stays_empty`: header with a random uuid -> 200, `user_id` None.
- `test_api_lanes.py::test_override_reason_refuses_unsafe_text`: reason `"Plat tidak <terbaca> sama"` -> 422,
  `detail.reason == "UNSAFE_TEXT"`, no `overrides` row.
- `test_api_face.py::test_crew_writes_reach_the_outbox`: create a crew (consent true), set consent false, delete it:
  three `crews` outbox rows for its id, in that order: `consent_at` set, then null, then `deleted_at` set; no payload
  has `name`, `license_no` or any key with `face`/`embedding`.
- `test_api_face.py::test_consent_withdrawn_goes_out_without_face_data`: an enrolled crew, consent false: zero
  `face_templates` rows for it, newest `crews` payload `consent_at is None`, `EXCLUDED.isdisjoint(payload)`.
- `test_api_face.py::test_crew_name_refuses_unsafe_text`: name `"Budi & Sons"` -> 422 `UNSAFE_TEXT`, no row.
- `test_scenarios.py::test_documents_in_use_and_consumed_reach_the_outbox`: play `receiving_happy.yaml` then
  `exit_receiving_happy.yaml` (or the one scenario that covers in and out); the SPA's `documents` outbox payloads
  include `status` `IN_USE` and later `CONSUMED`, in `seq` order, each passing `valid("dokumen", ...)`.

- [ ] **Step 2: Run, expect FAIL** (`make test-edge`: user_id None, no 422).

- [ ] **Step 3: Implement**

- `text.py` as in Interfaces (docstring: why; the bpt cloud refuses `<` `>`, the forms refuse all six).
- `lanes.override`: add `x_staff_id: Annotated[uuid.UUID | None, Header()] = None`; refuse `not aman(body.reason)`
  with `HTTPException(422, {"reason": "UNSAFE_TEXT"})` before touching the lane; pass `x_staff_id` on. The web proxy
  deletes and re-sets `x-staff-id` from the session (`apps/web/src/proxy.ts`), so the header is the signed-in staff.
- `controller.override(..., user_id=None)`: in `save`, `user = await s.get(User, user_id) if user_id else None`,
  `Override(..., user_id=user.id if user else None)`.
- `face.create_crew`: refuse `not aman(body.name)` with `_problem(422, "UNSAFE_TEXT")` first.
- Nothing else in `controller.py` or `face.py`: the triggers cover `update(Document)`, consent and delete.

- [ ] **Step 4: Run** `make test-edge`. Expected: PASS.

- [ ] **Step 5: Commit** `git commit -m "feat(edge): override keeps its gate keeper, free text refuses HTML characters"` (the five files).

### Task 3: Web writes (unsafe text, one outbox row per write)

**Files:**

- Create: `apps/web/src/server/text.ts`, `apps/web/src/server/outbox.int.test.ts`
- Modify: `apps/web/src/server/http.ts` (`parse`), `companies.ts` (`companyIn.name`), `documents.ts`
  (`documentIn.number`), `visits.ts` (`qcIn.agent_rep_name`), `crews.ts` (`licenseIn.license_no`),
  `apps/web/messages/id.json`, `apps/web/messages/en.json`

**Interfaces:**

- Produces: `export const UNSAFE = /[<>"'&`]/;`and`export function safeText(s: z.ZodString): z.ZodType<string>`(refine with message`"UNSAFE_TEXT"`); `parse()`throws`Problem(HTTP.UNPROCESSABLE, "UNSAFE_TEXT")`when any zod
issue's message is`"UNSAFE_TEXT"`, else `INVALID_INPUT` as today.
- Messages: `errors.UNSAFE_TEXT` id `"Teks tidak boleh berisi tanda < > \" ' & atau `."`, en `"Text must not contain < > \" ' & or `."`.

- [ ] **Step 1: Failing tests in `outbox.int.test.ts`** (pattern of `companies.int.test.ts`; helper
      `outboxOf(id): Promise<{kind: string; seq: string; payload: Record<string, unknown>}[]>` = `SELECT kind, seq,
payload FROM outbox WHERE payload->>'id' = $1 ORDER BY seq`):

  - `createCompany` -> exactly 1 row, kind `companies`, payload keys exactly `id, created_at, updated_at, deleted_at, code, name, kind`.
  - `renameCompany`, `deleteCompany` -> one more row each; the delete's payload has `deleted_at` not null.
  - `createVehicle`, `setDetails`, `deleteVehicle` -> one `vehicles` row each; `capacity_kg` a string or null.
  - `createDocument`, `cancelDocument` -> one `documents` row each, the cancel's `status` `CANCELLED`.
  - `recordUnloading` -> one `unloading_params` row; `recordQc` -> one `qc_samplings` row without `agent_rep_name`,
    `signature_ref`.
  - `setLicense` -> one `crews` row without `license_no`.
  - `createCompany({name: "PT <b>", ...})`, `createDocument` with number `"SPA'1"`, `recordQc` with
    `agent_rep_name: "A & B"`, `setLicense` with `"B`1"`: each `refusal(...)`equals`[422, "UNSAFE_TEXT"]`and`outboxOf`gains nothing. (Call through`parse(schema, input)` the way the route does: the refusal is in parsing.)

- [ ] **Step 2: Run** `make test-web-db`. Expected: FAIL on the four `UNSAFE_TEXT` cases only (the row counts already
      pass from Task 1's triggers; if one fails, that write path misses the nine tables: investigate, do not patch the test).

- [ ] **Step 3: Implement** `text.ts`, `parse`, the four schema fields wrapped in `safeText(...)`, both message files.

- [ ] **Step 4: Run** `make test-web-db` then `make check`. Expected: both PASS (the locale-keys test sees the new key in both files).

- [ ] **Step 5: Commit** `git commit -m "feat(web): free text refuses HTML characters; outbox rows per write tested"`.

### Task 4: The hand-off to agen-lokasi (`/serah/v1`, 127.0.0.1:8471)

**Files:**

- Create: `edge/spbe_edge/serah.py`, `edge/tests/test_serah.py`
- Modify: `edge/spbe_edge/main.py` (serve both apps), `edge/spbe_edge/config.py` (new section),
  `edge/config.example.yaml`, `edge/config.dev.yaml`, `tools/stack.py` (dev token file, if `make up` should serve it)

**Interfaces (binding, fixed by the Phase 3 plan):**

- `spbe_edge.serah.JENIS` (Task 1's table), `create_serah_app(sessions: async_sessionmaker[AsyncSession],
token_file: str | None) -> FastAPI`. `main.py` runs it with a second `uvicorn.Server(uvicorn.Config(app,
host="127.0.0.1", port=cfg.serah.port))` beside the edge's, both under one `asyncio.gather`; the edge app never
  includes its routes (the web's `/api` proxy targets the edge port only).
- `GET /serah/v1/ambil?batas=<1..500, default 500>` -> 200 `{"baris": [{"event_id": "<uuid>", "seq": <int>,
"kind": "<jenis>", "payload": {...}}]}`: `SELECT event_id, seq, kind, payload FROM outbox WHERE sent_at IS NULL
ORDER BY seq LIMIT :batas`, `kind` mapped through `JENIS` (Task 1 leaves only the nine kinds unsent; an unknown
  kind is a server bug: 503 `SERAH_KIND`).
- `POST /serah/v1/tandai` body `{"event_ids": ["<uuid>", ...]}` (1..500 uuids, pydantic) -> 200 `{"ditandai": <n>}`:
  `UPDATE outbox SET sent_at = now() WHERE sent_at IS NULL AND event_id = ANY(:ids)`; a repeat answers `ditandai: 0`.
- Auth: `Authorization: Bearer <64 lowercase hex>`, compared with `hmac.compare_digest` to the token file's stripped
  content, read on every request. Config `serah: {port: 8471, token_file: <path>}` (class `SerahConfig(_Section)`,
  `port: PositiveInt = 8471`, `token_file: str | None = None`). Errors, nothing else: 401 `{"detail": {"reason":
"SERAH_TOKEN"}}` (missing, malformed or wrong header); 422 (bad `batas` or body, FastAPI's own); 503
  `{"detail": {"reason": "SERAH_TOKEN_FILE"}}` (no setting, file missing or unreadable, mode with any group/other bit
  `st_mode & 0o077`, content not 64 hex). Production path and owner: the Phase 3 installer's choice (0600).

- [ ] **Step 1: Failing tests** (`test_serah.py`, `httpx.AsyncClient(transport=ASGITransport(create_serah_app(db,
token_file)))`, a `tmp_path` token file of `secrets.token_hex(32)`, chmod 0o600; `valid` moved from `test_outbox.py`
      to `helpers.py`):
  - `test_ambil_returns_unsent_rows_by_seq`: after the seed, `baris` `seq` ascending, every `kind` in
    `JENIS.values()`, each `valid(b["kind"], b["payload"])`.
  - `test_batas`: `?batas=2` -> 2 rows; `?batas=0` and `?batas=501` -> 422.
  - `test_tandai_is_idempotent`: tandai the first two -> `ditandai == 2`; again -> `0`; the next ambil starts at the
    third row.
  - `test_late_commit_is_still_handed_over`: a second session inserts a company and holds its transaction open;
    the first ambils and tandai's everything visible; the second commits; the next ambil returns that company's row
    (lower `seq` than rows already marked).
  - `test_token_refusals`: no header, `Bearer` + wrong 64 hex, `Basic` scheme -> 401; file 0o640 -> 503; setting None
    -> 503; 63-hex content -> 503.
  - `test_edge_app_has_no_serah`: `create_app(...)` answers 404 on `/serah/v1/ambil` and on `/api/serah/v1/ambil`.

- [ ] **Step 2: Run** `make test-edge`. Expected: FAIL (`ModuleNotFoundError: spbe_edge.serah`).

- [ ] **Step 3: Implement** `serah.py` (module docstring: why loopback, why by event_id), the config section, both
      yaml files (example: `serah: {port: 8471, token_file: null}`; dev: `.devdata/serah-token`), `main.py`.

- [ ] **Step 4: Run** `make test-edge` and `make check`. Expected: PASS.

- [ ] **Step 5: Commit** `git commit -m "feat(edge): loopback hand-off of the outbox for agen-lokasi"`.

### Task 5: Minimal sender and the end-to-end proof

**Files:**

- Create: `edge/spbe_edge/sync/kirim_bpt.py`, `edge/tests/test_kirim_bpt.py`

**Interfaces:**

- Consumes: Task 4's endpoint; bpt `bpt.spbe.kirim` (bpt plan `2026-11-14-fase4-spbe-cloud.md` Task 2) and its dev
  helper `bpt.spbe.siapkan_uji` (bpt Task 3).
- Produces: `python -m spbe_edge.sync.kirim_bpt --serah http://127.0.0.1:8471 --serah-token-file <f> --bpt <url>
--token-file <key:secret file> [--host <site>] [--gerbang-file <f>] [--sertifikat-file <pem>] [--sekali]`.
  Standard library only (`urllib.request`, `json`); a DEV/TEST stand-in for agen-lokasi, not for sites. One round =
  `GET /serah/v1/ambil?batas=500` -> items `{"event_id", "seq", "jenis": kind, "data": payload}` -> POST
  `{"versi": 1, "kejadian": items}` to `<bpt>/api/method/bpt.spbe.kirim` with
  `Authorization: token <key:secret>`, `X-BPT-Gerbang-Mesin` (file content, dev only: nginx sets it in production),
  `X-BPT-Sertifikat` (`urllib.parse.quote` of the PEM, dev only), `Host` -> `POST /serah/v1/tandai` the event_ids
  answered `baru` or `sudah` -> print `baru=<n> sudah=<n> tolak=<n> <alasan counts>`; stops at the first temporary code (`tunda`,
  `batas-harian`, `bentrok`, `waktu-depan`) or non-200 (exit 1). Never prints a token or a payload.
  `satu_putaran(...) -> dict[str, int]` is the testable unit.

- [ ] **Step 1: Failing test** `test_kirim_bpt.py`: two `http.server.ThreadingHTTPServer` fakes on free ports (fake
      serah: two `baris`, records the tandai body; fake bpt: answers `baru` and `tolak`/`field-asing`, records headers);
      `satu_putaran` returns `{"baru": 1, "tolak": 1}`, the ack holds only the first event_id, the fake bpt saw
      `Authorization: token k:s` and no token appears in captured stdout.
- [ ] **Step 2: Run** `make test-edge`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement**, run `make test-edge`. Expected: PASS.
- [ ] **Step 4: End-to-end proof** (after bpt Tasks 2-3 are on `feat/spbe-kirim`; record the output in PROGRESS):
  1. bpt: `bench --site bpt.localhost set-config bpt_mesin_gerbang <48 hex from a 0600 file>` is done by the
     developer (it reads a secret); then `bench --site bpt.localhost execute bpt.spbe.siapkan_uji --kwargs "{'kode': 'SPBE-UJI', 'mor': 'MOR 3', 'keluar': '/abs/scratch/spbe.key'}"`.
     Expected: prints the SPBE name and the Perangkat Lokasi row name, writes the key file 0600.
  2. spbe-gate: `make up`; create a company and a vehicle in the web app (Data master pages).
  3. `uv run python -m spbe_edge.sync.kirim_bpt --serah http://127.0.0.1:8471 --serah-token-file ../.devdata/serah-token --bpt http://127.0.0.1:8001 --host bpt.localhost --token-file /abs/scratch/spbe.key --gerbang-file /abs/scratch/gerbang --sertifikat-file /abs/scratch/spbe.key.sertifikat --sekali`
     (spbe-gate's edge and bpt's bench both default to port 8001 on this Mac: run the edge with
     `EDGE_PROCESS_PORT=8011 make up`; the hand-off stays on 8471).
     Expected: `baru=<seed rows + 2> sudah=0 tolak=0`.
  4. Same command again. Expected: `baru=0 sudah=0 tolak=0` (nothing unsent).
  5. bpt: `bench --site bpt.localhost execute frappe.client.get_count --kwargs "{'doctype': 'Kendaraan SPBE'}"` >= 1.
- [ ] **Step 5: Commit** `git commit -m "feat(edge): dev sender from the outbox to bpt.spbe.kirim"`.

### Task 6: Docs

**Files:** `docs/SPEC-EDGE.md` §8, `docs/SPEC-DATA.md`, `docs/SPEC-SYNC-BPT.md`, `docs/PROGRESS.md`, `docs/TODO.md`,
`README.md` (config `serah`, the sender).

- [ ] **Step 1:** SPEC-EDGE §8: replace the Uplink bullet with "Uplink: `agen-lokasi` takes rows from the loopback
      hand-off `GET /serah/v1/ambil` and marks them `POST /serah/v1/tandai` (127.0.0.1:8471, Task 4), then posts to the
      bpt cloud (`docs/SPEC-SYNC-BPT.md`); the outbox holds only the nine contract tables' rows, written by DB triggers
      (migration 0003); the logbook (attempts, gate_events, checklists) stays local". Mark Downlink "not used: master data
      is entered at the site". Add `/serah/v1` to §7's endpoint list as a separate loopback app.
- [ ] **Step 2:** SPEC-SYNC-BPT "Hand-off" already says `/serah/v1` (updated with the bpt contract, 2026-11-14):
      check it matches Task 4 exactly. SPEC-DATA: `outbox.seq`, the triggers, `updated_at = clock_timestamp()` on the nine
      tables, edge-only kinds no longer enqueued.
- [ ] **Step 3:** PROGRESS entry, TODO.
- [ ] **Step 4:** Run `make check-docs` and `make check`. Expected: PASS.
- [ ] **Step 5:** Pre-PR runbook line in PROGRESS for existing PCs: before the first agent start, list stored text
      with `<` or `>` per text column of the nine tables (Review Focus 2) and fix it in the forms.
- [ ] **Step 6: Commit** `git commit -m "docs: outbox hand-off to agen-lokasi and the bpt contract"`. Then `git log --format=%B dev..HEAD | grep -i co-authored` must print nothing.

## Self-review notes

- Gaps (1)-(6) of the contract author: (1) web writes, (2) crews in face.py, (3) document IN_USE/CONSUMED: all
  through the triggers, proven by Task 1-3 tests; (4) `clock_timestamp()`: Task 1 `outbox_jam`; (5)
  `Override.user_id`: Task 2; (6) `seq`, backfill, Decimal text, full `data`, SPEC-EDGE §8: Tasks 1 and 6.
- Skipped on purpose: a schema check of payloads at runtime (the cloud is the authority; tests use the schema),
  central downlink cleanup, the agent itself (Phase 3). Removed: `enqueue` and the edge-only kinds in the outbox (no
  consumer since central is gone), the web proxy dot-segment guard (the hand-off is on its own port, never proxied).
