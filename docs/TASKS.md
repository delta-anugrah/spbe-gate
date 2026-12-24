# TASKS

Kerjakan berurutan di branch `dev` (`main` diperbarui dari `dev`). Centang `[x]` saat selesai.
"DoD" = definition of done; milestone belum selesai sampai semua DoD terpenuhi.

---

## M0 — Scaffolding _(Fase 1)_

- [x] Struktur folder sesuai `CLAUDE.md` (edge, tablet, central, deploy, tools, docs)
- [x] `edge/pyproject.toml` (uv), ruff, mypy, pytest, pytest-asyncio; extra `[benchmark]` terpisah
- [x] `central/api` (uv: ruff, mypy, pytest) + central/web (pnpm, tsconfig strict, eslint, vitest; placeholder, jadi apps/dashboard di M10 sejak adopsi project-template)
- [ ] `deploy/docker-compose.dev.yml`: postgres:16 (db `spbe_edge` + `spbe_central`)
- [x] `Makefile` dengan target di `CLAUDE.md`
- [ ] GitHub Actions: lint + test edge & central
- [x] `edge/config.example.yaml` dari SPEC-EDGE §1, loader pydantic-settings + validasi
      **DoD**: `make dev-up && make test-edge && make test-central` hijau di repo kosong.

## M1 — Data model edge

- [x] SQLAlchemy models semua tabel SPEC-DATA (master, dokumen, operasional, outbox, sync_state)
- [x] Alembic migration awal
- [x] Repository layer async (query yang dipakai orchestrator: vehicle by epc/plate_key, dokumen aktif, kandidat crew, visit IN_SITE)
- [x] Util enkripsi template wajah AES-256-GCM + test
- [x] Loader seed YAML (`edge/tests/fixtures/seed_basic.yaml`)
      **DoD**: test repository dengan Postgres (docker) lulus; seed bisa dimuat ulang idempotent.

## M2 — Bus & device sim

- [x] bus.py: publish/subscribe typed (pydantic) in-process (asyncio), nilai terakhir `state` disimpan
- [x] Interface device (`edge/spbe_edge/devices/base.py`) + `rfid_sim`, `io_sim`, `file_source`
- [x] Aturan RFID (min_rssi, dedup, cross-lane) + test
- [x] Safety palang di driver IO (tolak close saat loop occupied) + test
- [x] `Clock` abstraksi (real + fake) untuk test
      **DoD**: test unit device lulus tanpa hardware.

## M3 — Orchestrator _(inti — test dulu)_

- [x] Tulis 16 skenario YAML di SPEC-EDGE §9 (semua kecuali `offline_then_sync`, itu M8) + fixture `run_scenario`
- [x] `LaneController` IN & OUT sesuai SPEC-EDGE §4.1–4.2 (`edge/spbe_edge/orchestrator/lane_in.py`, lane_out.py, di atas bus: `edge/spbe_edge/orchestrator/controller.py`)
- [x] Mode `enforcement: warn|block`
- [x] Persist attempts, visits, gate_events, transactions + outbox dalam satu transaksi
- [x] Publish snapshot `state` (retained) & `alert`
- [x] `tools/sim.py run <scenario>` untuk demo manual
      **DoD**: semua skenario lulus; coverage `edge/spbe_edge/orchestrator/` ≥ 90%.

## M4 — Edge API + Tablet PWA

- [ ] FastAPI endpoint SPEC-EDGE §7 + JWT PIN + Idempotency-Key
- [ ] WS push snapshot & alert
- [ ] Tablet: login, lane board, panel aksi (checklist, override, plat manual, pilih dokumen, exit qty, bongkar, QC + tanda tangan)
- [x] Edge serve static export tablet di `/`
- [ ] Test API (httpx AsyncClient) untuk semua endpoint tulis
      **DoD**: jalankan sim `receiving_happy` dengan checklist diisi dari tablet di browser → palang "terbuka" di sim.

## M5 — Face module _(Fase 2)_

- [x] `make models`: download YuNet & SFace dari OpenCV Zoo (cek checksum)
- [x] `tools/face/export_minifasnet.py` → ONNX
- [x] yunet.py, sface.py, minifasnet.py, quality.py, verifier.py, enroll.py sesuai SPEC-EDGE §6
- [x] Service face: subscribe face/request, jalankan verifier di executor, publish `face`
- [x] Endpoint enroll + validasi consent crew
- [x] `tools/benchmark/face_bench.py` (FAR/FRR/ROC, embedder pluggable)
- [x] Test: verifier dengan foto sampel publik berlisensi bebas di `edge/tests/assets/faces/` (atau gambar sintetis), test quality gate
      **DoD**: benchmark jalan di dataset sampel; latensi verify 1 frame < 150 ms di CPU laptop dev; tidak ada foto/embedding di log.

## M6 — ANPR module

- [x] Interface `PlateDetector`/`PlateOcr` + `FakeDetector`/`FakeOcr`
- [x] plate_rules.py normalisasi plat Indonesia + ≥ 30 unit test
- [x] Pipeline voting multi-frame + publish `anpr`
- [ ] Mode `camera_http` (hook endpoint)
- [x] YOLOX ONNX detector + PaddleOCR rec loader (aktif jika file model ada)
- [x] `tools/anpr/collect.py` + `tools/anpr/TRAINING.md`
      **DoD**: test pipeline dengan fake lulus; collect.py menyimpan crop dari RTSP/folder.

## M7 — Driver hardware

- [ ] rtsp.py grabber + reconnect + test dengan stream lokal (mediamtx di docker)
- [x] io_modbus.py (klien Modbus TCP asyncio, tanpa pymodbus) + test terhadap server Modbus palsu di 127.0.0.1; dipasang saat runtime untuk lajur dengan IO module `modbus_tcp`
- [x] io_usb.py (papan relay USB HID 16c0:05df lewat hidraw, hanya palang, tanpa loop) + test tanpa papan; udev rule di install.sh
- [x] io_esp32.py (papan relay ESP32 lewat WiFi, HTTP POST /cmd form, hanya palang, tanpa loop) + test HTTP palsu
- [ ] chainway_ur4.py: adapter + TODO protokol; fake socket test. **Berhenti dan tanya** jika SDK/protokol belum ada di vendor/chainway/.
- [x] /api/v1/health menampilkan status per device (IO module selain sim, kamera wajah, reader RFID `rfid` dan kamera plat `anpr`)
      **DoD**: edge bisa start dengan campuran driver real (kamera RTSP lokal) + sim.

## M8 — Sync edge

- [ ] Uplink outbox batch + backoff + upload file
- [x] Downlink master & dokumen dengan cursor (tarikan dan cursor di agen-lokasi; edge menerima di `POST /v1/inbox/documents` dan `POST /v1/inbox/master`)
- [ ] Skenario `offline_then_sync` end-to-end dengan central API mock (respx)
      **DoD**: matikan "pusat" → transaksi tetap jalan → hidupkan → semua event terkirim tanpa duplikat.

## M9 — Central API (FastAPI)

- [ ] SQLAlchemy models dari SPEC-DATA + Alembic migration
- [ ] Endpoint sync (idempotent), admin CRUD, query, KPI sesuai SPEC-CENTRAL §1
- [ ] RBAC + auth JWT
- [ ] `MockErpAdapter` + job post GR/GI
- [ ] Enroll dari upload foto: `central/api` memakai modul face edge (di executor)
      **DoD**: test integrasi edge(sync) ↔ central lulus di docker compose.

## M10 — Dashboard

- [ ] Halaman SPEC-CENTRAL §3
- [ ] Data demo: tools/demo_load.py generate 7 hari visit realistis
      **DoD**: semua halaman tampil dengan data demo, responsif, WIB.

## M11 — Hardening & deploy

- [x] systemd unit + installer PC SPBE: `deploy/pc-spbe` (T-51)
- [ ] Backup Postgres edge harian, rotasi frames
- [x] Secret via env, key wajah tidak pernah di repo (edge.env 0600 di /etc/spbe-gate, T-51)
- [ ] TLS
- [ ] Prometheus metrics (/metrics): latensi tiap state, HOLD rate, outbox lag
- [ ] Runbook docs/RUNBOOK.md (install site baru sudah di `deploy/pc-spbe/README.md`): ganti tag, re-enroll, troubleshooting palang
      **DoD**: install bersih di mesin baru dengan satu skrip (ada: `deploy/pc-spbe/install.sh`, dicoba di VM 2026-12-14; rilis tanpa build di PC belum, T-27); runbook dicoba ulang.

## Fase 3 (nanti)

- [ ] Kolektor ATG Modbus → `unloading_params source=ATG`
- [ ] Counter tabung otomatis
- [ ] ERP adapter asli
