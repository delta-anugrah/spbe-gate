# Architecture

## Tiga lapis

```
┌──────────── LAPANGAN (per lane) ────────────┐   ┌──────────── EDGE (1 per SPBE) ─────────────┐   ┌────────── PUSAT ──────────┐
│ Kamera ANPR (RTSP)                          │──▶│ devices/camera  → vision/anpr               │   │ central/api (FastAPI)     │
│ Kamera wajah = kamera tablet (via web)      │──▶│ devices/camera  → vision/face               │   │  - /sync/ingest           │
│ Antena RFID ─┐                              │   │ devices/rfid    (Chainway UR4, 4 port)       │   │  - /sync/master, /docs    │
│ Antena RFID ─┴─ Reader UR4 (di gatehouse)   │──▶│        │                                    │   │  - master data CRUD       │
│ Loop detector (DI)                          │──▶│ devices/io (Modbus TCP relay/DI module)     │   │  - KPI                    │
│ Boom barrier  (DO relay pulse)              │◀──│        │                                    │   │  - ERP adapter (mock dulu)│
│ Tablet gate keeper (browser)                │◀─▶│ apps/web (Next.js) ──▶ api proses (FastAPI) │   │ PostgreSQL                │
└─────────────────────────────────────────────┘   │        ▼                                    │   │ apps/dashboard (Next.js)  │
                                                  │ event bus in-process (asyncio)               │   └───────────▲───────────────┘
                                                  │        ▼                                    │               │
                                                  │ orchestrator (state machine per lane)       │   HTTPS (VPN) │
                                                  │        ▼                                    │   batch + poll│
                                                  │ PostgreSQL lokal + outbox ── sync ──────────┼───────────────┘
                                                  └─────────────────────────────────────────────┘
```

## Keputusan desain

| Keputusan                                                                 | Alasan                                                                                                                                                                      |
| ------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Edge↔pusat pakai **HTTPS batch**                                          | Lebih mudah retry, auth, dan lewat VPN/firewall; idempotent via `event_id`                                                                                                  |
| Event bus edge **in-process** (asyncio), tanpa broker MQTT                | Semua komponen edge satu proses; satu service lebih sedikit per SPBE. Interface bus.py tetap, bisa diganti MQTT kalau komponen dipisah proses                               |
| Orchestrator = state machine eksplisit per lane                           | Bisa dites deterministik dengan skenario, mudah diaudit                                                                                                                     |
| Identitas di-klaim dulu oleh RFID/plat → wajah cukup **verifikasi 1:few** | Akurasi tinggi dengan model ringan & lisensi aman (SFace)                                                                                                                   |
| Semua device punya implementasi **sim**                                   | Dev & CI tanpa hardware                                                                                                                                                     |
| Face engine di balik interface `FaceEmbedder`                             | Bisa ganti SFace → ArcFace/FaceMe berlisensi tanpa ubah orchestrator                                                                                                        |
| Tablet di-serve dari edge                                                 | Gate tetap jalan saat internet putus                                                                                                                                        |
| Kamera wajah = **kamera tablet** (browser kirim frame ke edge)            | Satu tablet di gate untuk awak dan petugas; edge tetap yang menganalisis wajah. Kamera IR gate menyusul terpisah ([ADR 0002](adr/0002-face-camera-is-the-tablet-camera.md)) |
| `enforcement: warn                                                        | block`                                                                                                                                                                      | Pilot mulai mode peringatan, baru blokir setelah tuning |
| API pusat = **FastAPI** (Python), sama dengan edge                        | Satu bahasa backend: pusat memakai ulang model SQLAlchemy & modul `edge/spbe_edge/vision/face` edge, tanpa face-worker terpisah                                             |

## Alur data ringkas

1. Device publish ke event bus in-process, topik `lane/{lane}/{rfid|anpr|face|loop}`.
2. Orchestrator lane subscribe, menjalankan state machine, membaca master data dari DB lokal.
3. Keputusan → barrier/cmd, update `visits`, tulis `gate_events`, kirim state ke tablet via WS.
4. Setiap perubahan pada lima tabel kontrak (visits, overrides, vehicles, companies, documents; sejak migrasi 0004)
   masuk `outbox` (trigger DB) → `agen-lokasi` mengambilnya lewat serah
   `127.0.0.1:8471` dan mengirim batch ke cloud bpt (SPEC-SYNC-BPT).
5. Tidak ada downlink: master data dan dokumen dimasukkan di site.
6. Pusat → ERP adapter (GR/GI) dan dashboard.
7. Aktivasi PC: route web `/api/pc/*` memanggil agen-lokasi di loopback (`AGEN_URL`, default 127.0.0.1:8472, bearer dari `AGEN_TOKEN_FILE`), hanya Developer, bukan lewat edge.

## Fase

| Fase             | Isi                                                                                    |
| ---------------- | -------------------------------------------------------------------------------------- |
| 1 Pilot          | ANPR + RFID + palang + tablet + logbook digital + dashboard dasar, `enforcement: warn` |
| 2 Validasi penuh | Face + validasi dokumen + GR/GI otomatis + `enforcement: block`                        |
| 3 Rollout        | ATG (Modbus), counter tabung, multi-SPBE, analitik                                     |

Milestone di `docs/TASKS.md` memetakan ke fase ini.
