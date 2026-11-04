# SPBE Gate — Project Guide for Claude Code

Sistem gate otomatis untuk SPBE (Stasiun Pengisian Bulk Elpiji). Setiap kendaraan yang masuk/keluar
divalidasi otomatis: **plat (ANPR) + tag RFID + wajah awak + dokumen aktif**. Semua kejadian tercatat
(menggantikan logbook manual), lalu disinkron ke server pusat untuk dashboard dan ERP.

Baca dulu sebelum mengerjakan apa pun:
1. `docs/ARCHITECTURE.md` — gambaran sistem
2. `docs/TASKS.md` — milestone dan task; kerjakan HANYA milestone yang diminta
3. Spec yang relevan: `docs/SPEC-EDGE.md`, `docs/SPEC-DATA.md`, `docs/SPEC-CENTRAL.md`

## Repo map

```
edge/            Python 3.11 — service per SPBE (device, vision, orchestrator, API lokal, sync)
  spbe_edge/
    config.py        load YAML + env
    bus.py           event bus in-process (asyncio, pesan typed pydantic)
    db/              SQLAlchemy 2 models, repo, Alembic migrations
    devices/         rfid, io (palang + loop), camera — masing2 punya implementasi real + sim
    vision/anpr/     deteksi plat + OCR + normalisasi plat Indonesia
    vision/face/     detector, embedder, liveness, verifier, enrollment
    orchestrator/    state machine per lajur + rules
    sync/            outbox uplink + master-data downlink (HTTPS ke pusat)
    api/             FastAPI: endpoint tablet + WebSocket
    main.py
  tests/             pytest; tests/scenarios/*.yaml = skenario end-to-end via simulator
  models/            file ONNX (gitignored) — download via `make models`
tablet/          Next.js (static export) — PWA gate keeper, di-serve oleh edge
central/
  api/             Python 3.11 — FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL (package spbe_central)
  web/             Next.js dashboard (TypeScript, pnpm)
deploy/          docker-compose dev/prod
tools/           sim CLI, skrip benchmark & konversi model
docs/            spec (sumber kebenaran desain)
```

## Commands

```bash
make dev-up          # postgres (docker compose)
make edge-install    # cd edge && uv sync
make test-edge       # ruff + mypy + pytest
make sim S=edge/tests/scenarios/receiving_happy.yaml   # jalankan 1 skenario
make models          # download model ONNX (YuNet, SFace, MiniFASNet)
make central-install # api: uv sync; web: pnpm install
make test-central    # api: ruff + mypy + pytest; web: eslint + tsc + vitest
make tablet-install  # cd tablet && pnpm install
make test-tablet     # eslint + tsc + vitest + next build (static export -> tablet/out, di-serve edge di /)
python tools/dev.py  # tanpa Docker: Postgres lokal (pgserver) + migrate + seed + edge di http://127.0.0.1:8000
```

Kalau Makefile target belum ada, buat sebagai bagian dari M0.

## Conventions

- Python: type hints wajib, `ruff` + `mypy --strict` untuk `orchestrator/`, `vision/`, `sync/`.
  Async di semua I/O. Logging via `structlog` (JSON). Config via pydantic-settings.
- TypeScript (tablet, dashboard): `strict: true`, zod untuk validasi input.
- Semua timestamp UTC ISO-8601 di data; tampilkan WIB di UI.
- Semua event punya `event_id` UUIDv7 (idempotent saat sync).
- Unit: tekanan `kg/cm²`, suhu `°C`, level `%`, berat `kg`.
- Kode & identifier bahasa Inggris; teks UI bahasa Indonesia.
- Setiap device punya interface di `devices/base.py` + implementasi `sim`. Test TIDAK boleh butuh hardware.

## Hard rules

1. **Lisensi** — dependency produksi hanya yang aman komersial:
   - ✅ OpenCV (YuNet, SFace), onnxruntime, MiniFASNet (Silent-Face, Apache-2.0), PaddleOCR, YOLOX
   - ❌ JANGAN masukkan `ultralytics` (AGPL) atau model pretrained `insightface` ke dependency produksi.
     Boleh hanya di `tools/benchmark/` sebagai optional extra `[benchmark]`.
2. **Data wajah** = data biometrik (UU 27/2022 PDP). Simpan **embedding terenkripsi** (AES-256-GCM,
   key dari env `FACE_TEMPLATE_KEY`), bukan foto mentah. Foto enrollment dihapus setelah embedding dibuat
   kecuali `face.keep_enrollment_photos: true`. Jangan log embedding atau foto wajah.
3. **Safety palang**: palang tidak boleh menutup saat loop detector `occupied`. Logic ini ada di
   orchestrator DAN dicek ulang di driver IO.
4. Edge harus **tetap jalan offline** dari pusat (cache master data + outbox).
5. Jangan ubah spec di `docs/` diam-diam. Kalau spec ambigu atau salah, tulis pertanyaan di
   `docs/OPEN_QUESTIONS.md` dan pilih asumsi paling aman, sebutkan di ringkasan.

## Workflow per milestone

1. Baca task milestone di `docs/TASKS.md`.
2. Untuk orchestrator/sync: tulis test/skenario dulu, baru implementasi.
3. Jalankan `make test-edge` / `make test-central` sampai hijau.
4. Centang task yang selesai di `docs/TASKS.md`.
5. Ringkas: apa yang dibuat, asumsi yang diambil, apa yang belum.
6. Branch: kerja di `dev`; `main` hanya diperbarui dari `dev` (lewat PR).

## Glossary

| Istilah | Arti |
|---|---|
| SPBE | Stasiun Pengisian Bulk Elpiji — tempat LPG bulk diisi ke tabung |
| Skid tank | Truk tangki LPG bulk yang mengirim ke SPBE (alur **RECEIVING**) |
| Truk agen | Truk agen LPG yang mengambil tabung terisi (alur **DISPATCH**) |
| AMT | Awak Mobil Tangki (sopir/kru skid tank) |
| SPA | Dokumen surat jalan skid tank (dasar penerimaan) |
| LO | Loading Order — dasar penyaluran ke agen (jumlah tabung) |
| DO, SPP, BPPK | Dokumen lain; ditangani generik sebagai `document_type` |
| APD | Alat Pelindung Diri |
| GR / GI | Good Received / Good Issue — transaksi penerimaan / penyaluran |
| Gate keeper | Petugas pos gate, memakai tablet |
| Visit | Satu sesi kendaraan dari gate-in sampai gate-out |
| Lane | Satu lajur gate (punya kamera, antena RFID, palang, loop sendiri) |
