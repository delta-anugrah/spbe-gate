# SPEC — Data Model

Skema inti sama di edge dan pusat (keduanya SQLAlchemy 2 + Alembic). Pusat = sumber kebenaran untuk
**master data & dokumen**; edge = sumber kebenaran untuk **event, visit, checklist, transaksi** (disinkron naik).

Konvensi: PK `id uuid` (UUIDv7), `created_at`, `updated_at` (timestamptz, UTC), soft delete `deleted_at`.
Enum disimpan sebagai `text` + CHECK constraint (kecuali kolom `role` di `users`, FK ke `roles`).
Pengecualian konvensi: `roles` (PK `code` teks), `role_permissions` dan `rfid_antennas` (PK gabungan) `disabled_features` (PK `feature` teks) dan `audit_akses` tidak punya
`updated_at` atau `deleted_at`.

## Master data (pusat → edge)

| Tabel                | Kolom utama                                                                                                                                                             |
| -------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `sites`              | code (unique), name, region, timezone                                                                                                                                   |
| `lanes`              | site_id, code, direction `IN\|OUT`, purpose `RECEIVING\|DISPATCH\|MIXED`                                                                                                |
| `companies`          | code, name, kind `TRANSPORTER\|AGENT`                                                                                                                                   |
| `vehicles`           | plate_display, plate_key (unique, tanpa spasi), type `SKID_TANK\|AGENT_TRUCK`, company_id, capacity_kg?, capacity_cylinders?, kir_valid_until, status `ACTIVE\|BLOCKED` |
| `rfid_tags`          | epc (unique), vehicle_id, status `ACTIVE\|LOST\|REVOKED`, issued_at                                                                                                     |
| `crews`              | code (unique, mis. `AMT-001`), name, role `AMT\|DRIVER`, company_id, license_no, license_valid_until, status, consent_at (persetujuan biometrik)                        |
| `crew_vehicle_links` | crew_id, vehicle_id (untuk AMT yang ter-assign ke skid tank tertentu; opsional)                                                                                         |
| `site_company_links` | site_id, company_id (agent/transportir yang dilayani site → menentukan data yang di-sync)                                                                               |
| `face_templates`     | crew_id, model_name, embedding_enc bytea (AES-256-GCM: nonce‖ciphertext‖tag), quality, created_at                                                                       |
| `users`              | code, name, role FK ke kolom `code` di `roles` (bawaan `DEVELOPER\|SITE_SUPERVISOR\|GATE_KEEPER`), site_id?, pin_hash (argon2)                                          |

## Dokumen (ERP → pusat → edge)

| Tabel       | Kolom utama                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `documents` | type `SPA\|LO\|DO\|SPP\|BPPK`, number (unik lewat `number_key` = type + nomor dilipat, di antara baris hidup tanpa `conflict`, migrasi 0013), site_id, company_id, vehicle_id?, qty (0 = tanpa jumlah: tidak dibandingkan di gerbang, tampil "Tanpa jumlah"), uom `KG\|CYL`, product (mis. `LPG_3KG`, `LPG_BULK`), valid_from, valid_to, status `OPEN\|IN_USE\|CONSUMED\|CANCELLED`, erp_ref, source `CLOUD\|GATE` (GATE wajib `reason` min 10 huruf), created_by?, created_by_name?, reason?, cloud_checked, conflict, number_key (trigger), edited_by?, edited_by_name?, edit_reason?, edited_at?, edited_id? (migrasi 0013; outbox membawa `edited_by_name`, `edit_reason`, `edited_at`, tidak `edited_by`; `edit_id` = `edited_id`, id baris `document_edits` yang ditulis edit/batal di gerbang, dikosongkan trigger pada tulisan lain supaya tidak terkirim ulang) |

## Operasional (edge → pusat)

| Tabel               | Kolom utama                                                                                                                                                                                                                                                                                       |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `attempts`          | lane_id, started_at, ended_at, outcome `PASSED\|REJECTED\|ABANDONED`, vehicle_id?, flags text[]                                                                                                                                                                                                   |
| `visits`            | site_id, flow `RECEIVING\|DISPATCH`, vehicle_id, crew_id?, document_id?, in_attempt_id, out_attempt_id?, gate_in_at, gate_out_at?, state `IN_SITE\|COMPLETED\|CANCELLED`, flags text[] (`CANCELLED_AT_GATE`: dibatalkan gate keeper di lajur IN, alasan di `gate_events` OVERRIDE `cancel_visit`) |
| `gate_events`       | attempt_id, visit_id?, lane_id, type `STATE_CHANGE\|RFID\|ANPR\|FACE\|BARRIER\|ALERT\|OVERRIDE`, payload jsonb, frame_ref?, ts                                                                                                                                                                    |
| `checklists`        | attempt_id, user_id, apd_ok, seal_ok? (skid tank), qty_ok? (truk agen: tabung yang dibawa sesuai LO, lihat OQ #13; kosong untuk LO tanpa jumlah), notes, photo_refs text[]                                                                                                                        |
| `overrides`         | attempt_id, user_id, hold_code, action `ALLOW\|REJECT`, reason, photo_ref                                                                                                                                                                                                                         |
| `unloading_params`  | visit_id, phase `START\|END`, level_pct, pressure_kgcm2, temp_c, source `MANUAL\|ATG`, user_id?, ts                                                                                                                                                                                               |
| `qc_samplings`      | visit_id, samples jsonb `[{weight_kg, leak_ok}]`, agent_rep_name, signature_ref, user_id                                                                                                                                                                                                          |
| `transactions`      | visit_id, kind `GR\|GI`, document_id, qty, uom, qty_document (null bila dokumen tanpa jumlah), variance (null bila qty_document null), posted_to_erp_at?, erp_ref?                                                                                                                                |
| `device_heartbeats` | lane_id?, device_id, status, ts (edge simpan 7 hari, pusat hanya status terakhir)                                                                                                                                                                                                                 |

## Edge-only

| Tabel               | Kolom                                                                                                                                                                                                                                                                                                                                                          |
| ------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `outbox`            | event_id PK, seq bigserial (unique), kind, payload jsonb, created_at, sent_at?, attempts, last_error                                                                                                                                                                                                                                                           |
| `sync_state`        | key PK (`master_cursor`, `docs_cursor`, `docs_pulled_at`), value, updated_at                                                                                                                                                                                                                                                                                   |
| `roles`             | code PK (huruf besar + `_`), name, built_in, code_prefix (unik, awalan kode petugas), created_at                                                                                                                                                                                                                                                               |
| `role_permissions`  | PK (role, feature), role FK kolom `code` di `roles` ON DELETE CASCADE, level `VIEW\|EDIT`                                                                                                                                                                                                                                                                      |
| `role_actions`      | PK (role, feature, action), role FK `roles` ON DELETE CASCADE; aksi di dalam fitur (Dokumen: `buat_manual`, `ubah`, `batal`), hanya selama role punya level fitur itu; bawaan 0013: role `EDIT` Dokumen dan `SITE_SUPERVISOR` ketiganya, `GATE_KEEPER` `buat_manual` (keduanya dapat `VIEW` Dokumen bila belum punya level; level yang sudah ada tidak diubah) |
| `document_edits`    | id, document_id, at, by_staff?, by_name, origin `CLOUD\|GATE`, reason, changes jsonb `[{field, lama, baru}]` (label cloud: Perusahaan, Plat, Jumlah, Berlaku mulai/sampai); migrasi 0013, panel Riwayat di halaman Dokumen                                                                                                                                     |
| `audit_akses`       | id uuid PK, at, by uuid?, action, detail jsonb (perubahan izin dan aksi `GATE_PERMISSIONS`, `BARRIER_RULES`, `AUDIO_OUTPUT`, role, akun Developer, `DOCUMENT_CREATE`/`DOCUMENT_EDIT`/`DOCUMENT_CANCEL`)                                                                                                                                                        |
| `audio_output`      | id PK (selalu 1, satu baris), output (`tablet\|gate\|both`, default `tablet`), updated_at, updated_by uuid?; tidak ada baris = tablet; migrasi 0015, Developer > Setelan Gate (Keluaran suara, API GET/PUT /api/audio-output, audit `AUDIO_OUTPUT`); `gate` = speaker mini PC                                                                                  |
| `gate_settings`     | key PK (`doc_check\|cargo_check\|exit_check\|kir_check\|live_gate\|tag_check\|voice_rfid\|voice_plate\|voice_doc\|voice_face\|voice_gate`), enabled, updated_at, updated_by uuid?; tidak ada baris = mati; migrasi 0009 mengisi `tag_check` hidup, migrasi 0015 mengisi kelima `voice_*` (suara gate per langkah) hidup                                        |
| `barrier_rules`     | vehicle_type PK (`SKID_TANK\|AGENT_TRUCK`), barriers (`both\|left\|right`), updated_at, updated_by uuid?; tidak ada baris = both; migrasi 0014, Developer > Setelan Gate (Palang per jenis kendaraan); edge membacanya saat palang dibuka                                                                                                                      |
| `disabled_features` | feature PK (kode fitur), updated_at, updated_by uuid?; ada baris = halaman mati untuk semua role kecuali Developer (menu, URL, API); migrasi 0012, Developer > Setelan Gate > Halaman                                                                                                                                                                          |
| `rfid_readers`      | id, code (RFID-NNN, unik selama hidup), name, driver `uhf_tcp\|sim`, host, port, enabled, updated_by uuid?, timestamps, deleted_at; migrasi 0010, diatur di Developer > Perangkat, tab Reader RFID (ADR 0003)                                                                                                                                                  |
| `rfid_antennas`     | PK (reader_id FK `rfid_readers` ON DELETE CASCADE, antenna 1–16), lane_id FK `lanes`? (null = meja pendaftaran), min_rssi dBm (default -65); minimal 1 baris per reader (aturan app, bukan constraint DB)                                                                                                                                                      |
| `anpr_cameras`      | id, code (ANPR-NNN), name, lane_id FK `lanes` (satu kamera hidup per lajur), host, port (554), username, password_enc bytea? (AES-256-GCM oleh edge, id baris sebagai AAD), channel `101\|102`, enabled, updated_by uuid?, timestamps, deleted_at; migrasi 0011 (ADR 0004)                                                                                     |

Hak akses (migrasi 0005, 2026-11-18): role bawaan `DEVELOPER` "Developer" `DEV`, `SITE_SUPERVISOR` "Supervisor"
`SPV`, `GATE_KEEPER` "Petugas Gate" `GK`. Tidak ada baris `role_permissions` = tidak ada akses; `DEVELOPER` tidak
punya baris karena haknya (semua fitur) ada di kode. Isi awal meniru perilaku lama: Supervisor `EDIT` di semua
fitur kecuali `hak-akses`, `peran`, `aktivasi-pc` (hanya Developer); Petugas Gate `EDIT` di gate, gate-langsung,
proses, uji-wajah, plat dan `VIEW` di logbook (data kendaraan yang ditampilkan Gate ikut terbaca lewat fitur gate,
`apps/web/src/lib/features.ts`). CHECK `ck_users_role` diganti FK; ADMIN/HQ/REGION dihapus, dan upgrade berhenti tanpa
mengubah apa pun bila masih ada akun dengan role itu. Downgrade mengembalikan CHECK lima nilai lama.

Outbox (migrasi 0003): hanya sembilan tabel kontrak (`companies`, `vehicles`, `crews`, `documents`, `visits`,
`transactions`, `overrides`, `unloading_params`, `qc_samplings`) yang masuk, lewat trigger AFTER INSERT OR UPDATE per
tabel (fungsi `outbox_data(kind, id)` membangun `data` kontrak, `docs/SPEC-SYNC-BPT.md`), jadi web, edge, api/face.py
dan seed ikut tanpa kode tambahan. Trigger BEFORE di sembilan tabel itu mengisi `updated_at = clock_timestamp()`
(bukan `now()`). `kind` = nama tabel; `attempts`, `gate_events`, `checklists` tidak masuk outbox lagi. `seq`
hanya untuk urutan; penanda terkirim per `event_id`. Isi awal (`outbox_isi_awal`) memasukkan baris yang sudah ada
(termasuk yang dihapus lunak) berurutan companies, vehicles, crews, documents, visits, transactions, overrides,
unloading_params, qc_samplings. Fungsi `outbox_waktu` STABLE sejak migrasi 0008 (dulu IMMUTABLE, padahal `to_char`
STABLE; tidak dipakai di indeks atau kolom generated, jadi tidak berdampak).

Sejak migrasi 0004 (2026-11-17, kontrak bpt §11) tinggal lima tabel yang masuk outbox: `companies`, `vehicles`,
`documents`, `visits`, `overrides` (urutan isi awal juga begitu). `crews`, `transactions`, `unloading_params`,
`qc_samplings` tidak lagi punya trigger `outbox_tulis` (trigger `outbox_jam` tetap) dan baris outbox mereka yang belum
terkirim ditandai terkirim, jadi tidak pernah keluar dari PC. `visits` membawa `driver_name` = `crews`.`name` awaknya
(dipotong 100 karakter, `<`, `>` dan karakter kontrol dibuang, null kalau kosong): satu-satunya data awak yang ke cloud.

## Index penting

- `vehicles(plate_key)`, `rfid_tags(epc)`, `documents(site_id, type, status, valid_to)`
- `visits(site_id, state)`, `visits(vehicle_id, state)`, `gate_events(attempt_id, ts)`
- `outbox(seq) WHERE sent_at IS NULL`

## Retensi

- Foto bukti lintasan (plat, wajah) di folder `SPBE_EVIDENCE__DIR` (installer: data/frames): 90 hari (`SPBE_EVIDENCE__RETENTION_DAYS`); tanpa folder tidak disimpan. `gate_events`: 2 tahun di pusat, 90 hari di edge.
- `face_templates`: hapus saat crew `status=INACTIVE` > 30 hari atau consent dicabut.

## Seed dev (`edge/tests/fixtures/seed_basic.yaml`)

1 site `SPBE-DEMO`, lane `IN-1`/`OUT-1`, 1 transporter + 2 skid tank + 2 AMT, 1 agent + 2 truk + 2 driver,
1 SPA OPEN, 1 LO OPEN (560 tabung `LPG_3KG`), tag RFID untuk semua kendaraan, template wajah dummy (vektor acak ter-normalisasi).
