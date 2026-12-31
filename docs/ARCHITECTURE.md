# Architecture

Dokumen ini menjawab "sistemnya terdiri dari apa dan datanya mengalir ke mana". Langkah demi langkah di palang:
`docs/FLOW-GATE.md`. Diagram `docs/img/*.drawio.svg` bisa diedit langsung di draw.io.

## Tiga lapis

![Cara kerja SPBE Gate](img/cara-kerja.drawio.svg)

| Lapis     | Isi                                                                                                                                                                                                                                                            |
| --------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Lapangan  | Kamera ANPR (RTSP + foto ISAPI), kamera wajah = kamera tablet (lewat web), reader RFID UHF, loop detector dan palang lewat modul IO Modbus TCP (atau relay USB HID untuk palang saja, ESP32 WiFi untuk palang dan loop opsional), tablet gate keeper (browser) |
| PC SPBE   | `edge/` (devices → vision → event bus → orchestrator per lajur), PostgreSQL lokal + outbox, `apps/web` (tablet), agen-lokasi (repo terpisah) yang mengirim ke cloud                                                                                            |
| Cloud BPT | bptauto menerima lewat spbe.kirim (SPEC-SYNC-BPT); dibuka di Data Kendaraan dan SPBE Live. `central/` di repo ini baru kerangka (M0), belum dipakai                                                                                                            |

## Keputusan desain

| Keputusan                                                                                                                         | Alasan                                                                                                                                                                                                                                    |
| --------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Edge↔pusat pakai **HTTPS batch**                                                                                                  | Lebih mudah retry, auth, dan lewat VPN/firewall; idempotent via `event_id`                                                                                                                                                                |
| Event bus edge **in-process** (asyncio), tanpa broker MQTT                                                                        | Semua bagian gate di edge satu proses (`spbe-edge`); hanya perekam kamera plat dan pekerja buktinya di proses lain (`spbe-rekam`), terhubung lewat database saja. Interface bus.py tetap, bisa diganti MQTT kalau komponen dipisah proses |
| Orchestrator = state machine eksplisit per lane                                                                                   | Bisa dites deterministik dengan skenario, mudah diaudit                                                                                                                                                                                   |
| Identitas di-klaim dulu oleh RFID/plat → wajah dibandingkan ke semua awak terdaftar, RFID/plat menentukan siapa yang boleh        | Akurasi tinggi dengan model ringan & lisensi aman (SFace)                                                                                                                                                                                 |
| Semua device punya implementasi **sim**                                                                                           | Dev & CI tanpa hardware                                                                                                                                                                                                                   |
| Face engine di balik interface `FaceEmbedder`                                                                                     | Bisa ganti SFace → ArcFace/FaceMe berlisensi tanpa ubah orchestrator                                                                                                                                                                      |
| Tablet di-serve dari edge                                                                                                         | Gate tetap jalan saat internet putus                                                                                                                                                                                                      |
| Kamera wajah = **kamera tablet** (browser kirim frame ke edge)                                                                    | Satu tablet di gate untuk awak dan petugas; edge tetap yang menganalisis wajah. Kamera IR gate menyusul terpisah ([ADR 0002](adr/0002-face-camera-is-the-tablet-camera.md))                                                               |
| `enforcement: warn` atau `block`                                                                                                  | Pilot mulai mode peringatan, baru blokir setelah tuning                                                                                                                                                                                   |
| Pemeriksaan di luar gate (dokumen, muatan, cek keluar, KIR, cek plat di gate keluar) di balik saklar `gate_settings`, mati bawaan | Mas Samuel 2026-12-07: gate fokus ke siapa lewat dan kapan; kode alur lengkap tetap ada, dinyalakan Developer tanpa ubah kode                                                                                                             |
| API pusat = **FastAPI** (Python), sama dengan edge                                                                                | Satu bahasa backend: pusat memakai ulang model SQLAlchemy & modul `edge/spbe_edge/vision/face` edge, tanpa face-worker terpisah                                                                                                           |

## Alur data ringkas

1. Device publish ke event bus in-process, topik `lane/{lane}/{rfid|anpr|face|loop}`.
2. Orchestrator lane subscribe, menjalankan state machine, membaca master data dari DB lokal.
3. Keputusan → barrier/cmd, update `visits`, tulis `gate_events`, kirim state ke tablet via WS.
4. Setiap perubahan pada enam tabel kontrak (visits, overrides, vehicles, companies, documents; sejak migrasi 0028 juga crews sebagai `awak`)
   masuk `outbox` (trigger DB) → `agen-lokasi` mengambilnya lewat serah
   `127.0.0.1:8471` dan mengirim batch ke cloud bpt (SPEC-SYNC-BPT). Di luar outbox, saklar `event_log` membuat
   perekam (`edge/spbe_edge/events.py`) mengisi `site_events` dan `event_photos`; agen-lokasi mengambilnya lewat serah
   yang sama dan mengirimnya ke cloud (SPEC-SYNC-BPT). Di proses `spbe-rekam`, pekerja bukti
   (`edge/spbe_edge/event_evidence.py`) melengkapinya dengan plat dan foto dari rekaman (SPEC-EDGE 3.8).
5. Downlink dokumen: SPA/LO yang dibuat di cloud ditarik `agen-lokasi` per halaman dan diserahkan ke
   `POST /v1/inbox/documents` di serah yang sama (bearer yang sama, maks 2 MB); edge menyimpannya
   (`edge/spbe_edge/sync/inbox_dokumen.py`) tanpa membuat baris outbox. Master data MOR (perusahaan, kendaraan,
   awak, tag RFID) turun lewat `POST /v1/inbox/master` (`edge/spbe_edge/sync/inbox_master.py`, SPEC-SYNC-BPT).
   Agen menarik keduanya tiap 60 detik (2 detik selama `ada_lagi`) dan menyimpan cursornya sendiri; tombol
   "Tarik data" di sidebar, di bawah lampu Cloud (`apps/web/src/components/pull-data.tsx`; `POST /api/v1/documents/pull`
   → agen-lokasi `POST /v1/agent/documents/sync`) menarik dokumen dan master saat itu juga (agen menjawab
   `{done, master}`, pesannya menyebut keduanya), lalu lampu dibaca ulang; daftar Dokumen membaca ulang sendiri
   tiap 5 detik.
6. ERP adapter (GR/GI): belum dibangun.
7. Aktivasi PC: route web `/api/v1/pc/*` memanggil agen-lokasi di loopback (`AGEN_URL`, default 127.0.0.1:8472, bearer dari `AGEN_TOKEN_FILE`), hanya Developer, bukan lewat edge.

## Fase

| Fase             | Isi                                                                                    |
| ---------------- | -------------------------------------------------------------------------------------- |
| 1 Pilot          | ANPR + RFID + palang + tablet + logbook digital + dashboard dasar, `enforcement: warn` |
| 2 Validasi penuh | Face + validasi dokumen + GR/GI otomatis + `enforcement: block`                        |
| 3 Rollout        | ATG (Modbus), counter tabung, multi-SPBE, analitik                                     |

Milestone di `docs/TASKS.md` memetakan ke fase ini.
