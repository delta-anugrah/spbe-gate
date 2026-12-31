# SPBE Gate

Gate otomatis untuk SPBE (Stasiun Pengisian Bulk Elpiji). Setiap truk yang masuk atau keluar dicek otomatis:
**plat nomor (ANPR), tag RFID, wajah awak, dan dokumen**. Semua kejadian tercatat sebagai logbook digital, lalu
dikirim ke cloud BPT (PERTA PAS).

Sistem ini jalan di **PC SPBE** (mini PC di lokasi), jadi gate tetap bekerja walaupun internet putus. Gate keeper
memakainya dari **tablet** (Samsung Galaxy Tab A11) sebagai aplikasi web.

![Cara kerja SPBE Gate](docs/img/cara-kerja.drawio.svg)

## Daftar isi

- [Fitur](#fitur)
- [Arsitektur singkat](#arsitektur-singkat)
- [Mulai cepat](#mulai-cepat)
- [Perintah sehari-hari](#perintah-sehari-hari)
- [Struktur repo](#struktur-repo)
- [Tes dan cek kualitas](#tes-dan-cek-kualitas)
- [Pasang di PC SPBE](#pasang-di-pc-spbe)
- [Dokumentasi](#dokumentasi)
- [Kontribusi](#kontribusi)
- [Keamanan](#keamanan)

## Fitur

| Fitur             | Isi                                                                                                                                                                                       |
| ----------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Gate masuk/keluar | Truk dikenali dari tag RFID dan plat, palang dibuka otomatis kalau cocok, HOLD kalau ada yang salah                                                                                       |
| Face ID awak      | Wajah AMT dicocokkan ke semua awak aktif terdaftar (1:N), hanya awak PT kendaraan itu yang lolos, dengan cek wajah asli (anti foto/video)                                                 |
| Logbook digital   | Setiap kunjungan (jam masuk, keluar, riwayat langkah) tercatat dan bisa dicari                                                                                                            |
| Data master       | Perusahaan, kendaraan, tag RFID, dokumen SPA/LO, awak, petugas; Daftar Baru di tablet (agen, truk + tag, driver + Face ID, SPA/LO) kalau cloud mengizinkan                                |
| Hak akses         | Peran dan fitur per petugas diatur dari web (Developer > Peran & Akses)                                                                                                                   |
| Setelan Gate      | Pemeriksaan tambahan (dokumen, muatan, KIR, cek keluar, cek plat di gate keluar, plat dari RFID), suara gate dan pencatatan semua kejadian gate dinyalakan atau dimatikan tanpa ubah kode |
| Sinkron ke cloud  | Perubahan data masuk antrian (outbox) dan dikirim ke cloud BPT oleh agen-lokasi; kejadian gate (bila saklarnya nyala) dikirim terpisah                                                    |
| Jalan tanpa alat  | Semua perangkat (RFID, kamera, palang) punya versi simulasi, jadi bisa dikembangkan di laptop                                                                                             |

Status lengkap per fitur: [docs/STATUS.md](docs/STATUS.md).

## Arsitektur singkat

| Lapis     | Isi                                                                                                                                                                                                   |
| --------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Lapangan  | Kamera plat (RTSP + foto ISAPI), reader RFID UHF, loop detector dan palang (modul IO Modbus TCP, relay USB HID untuk palang saja, atau ESP32 WiFi untuk palang dan loop opsional), tablet gate keeper |
| PC SPBE   | `edge/` (Python, proses gate), `apps/web` (Next.js, tampilan tablet), PostgreSQL lokal, agen-lokasi                                                                                                   |
| Cloud BPT | bptauto menerima data dari agen-lokasi; `central/` di repo ini baru kerangka                                                                                                                          |

Tech stack: Next.js 16 + TypeScript (web), Python 3.11 + FastAPI + SQLAlchemy 2 + Alembic (edge), PostgreSQL,
model ONNX (YuNet, SFace, MiniFASNet) untuk wajah. Penjelasan lengkap dan alasan desainnya:
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Alur di palang langkah demi langkah: [docs/FLOW-GATE.md](docs/FLOW-GATE.md).

## Mulai cepat

### Prasyarat

| Alat                 | Versi                                                |
| -------------------- | ---------------------------------------------------- |
| Node.js              | 26.12.1 (lihat `.nvmrc`)                             |
| pnpm                 | 12.15.0 (`npm i -g pnpm@12.15.0`)                    |
| Python + uv          | Python 3.11 untuk edge                               |
| Docker, gh, gitleaks | untuk `make ci`, GitHub, dan cek rahasia saat commit |

`make doctor` mengecek semua alat dan versinya.

### Jalankan di laptop

```bash
make setup      # sekali: pasang dependensi web, edge, dan model ONNX
make up         # nyalakan web + edge + PostgreSQL lokal di background
make developer  # sekali: buat akun Developer pertama (isi nama dan PIN)
```

Buka **http://localhost:8010**, lalu masuk dengan kode Developer (misal `DEV-001`) dan PIN tadi. Kamera wajah
memakai kamera laptop, perangkat lain disimulasikan dari halaman Gate.

Matikan dengan `make down`. Datanya tetap tersimpan di folder .devdata.

## Perintah sehari-hari

| Perintah        | Fungsi                                                              |
| --------------- | ------------------------------------------------------------------- |
| `make up`       | Nyalakan semua di background (web pakai build produksi)             |
| `make up DEV=1` | Sama, tapi web reload otomatis saat kode diubah                     |
| `make dev`      | Semua di foreground untuk ngoding (Ctrl+C untuk berhenti)           |
| `make status`   | Lihat apa saja yang sedang jalan                                    |
| `make logs`     | Ikuti log                                                           |
| `make down`     | Matikan semua; data tetap ada                                       |
| `make reset`    | Matikan lalu hapus .devdata (database lokal, dll.); ditanya dulu    |
| `make check`    | Jalankan semua cek (format, lint, typecheck, tes); wajib sebelum PR |
| `make help`     | Daftar semua perintah                                               |

Setelah mengubah kode web, jalankan `make down` lalu `make up` lagi (atau pakai `make up DEV=1`).

## Struktur repo

```text
apps/web/      Aplikasi web Next.js untuk tablet gate keeper (halaman + route data)
edge/          Service Python per SPBE: perangkat, vision (plat, wajah), state machine lajur, API
  migrations/    Skema database (Alembic)
  tests/         pytest; tests/scenarios/*.yaml = skenario gate lewat simulator
central/api/   API pusat (kerangka, belum dipakai)
packages/      Kode bersama TypeScript dari project-template
deploy/        Installer PC SPBE (deploy/pc-spbe) dan docker-compose
tools/         Runner dev (make up/down), simulator skenario, skrip model
e2e/           Tes end-to-end Playwright
docs/          Spesifikasi, status, keputusan desain (ADR)
```

Peta yang lebih rinci per folder: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Tes dan cek kualitas

| Perintah           | Yang dites                                                                         |
| ------------------ | ---------------------------------------------------------------------------------- |
| `make check`       | Semua cek TypeScript: format, lint, typecheck, unit test, cek docs                 |
| `make test-edge`   | Edge: ruff, mypy, pytest (termasuk skenario gate)                                  |
| `make test-web-db` | Route data web terhadap PostgreSQL asli                                            |
| `make e2e`         | Playwright di desktop dan tablet (sekali: `pnpm exec playwright install chromium`) |

Putar satu skenario gate di simulator (setelah `make setup`):

```bash
edge/.venv/bin/python tools/sim.py run edge/tests/scenarios/receiving_happy.yaml
```

## Pasang di PC SPBE

PC SPBE produksi dipasang dengan satu berkas installer, `sudo bash setup-pc-spbe.run`. Installer menanyakan lajur
dan perangkat, memasang agen-lokasi, jaringan alat (10.43.0.x) dan hotspot tablet, menyalakan service-nya, lalu
mengunci PC (firewall, SSH, sandi GRUB). Di modem tidak ada yang perlu disetel. Langkah lengkap, HTTPS untuk kamera tablet, dan
cek modul IO: [deploy/pc-spbe/README.md](deploy/pc-spbe/README.md).

## Dokumentasi

| Baca ini                                         | Kalau mau tahu                                        |
| ------------------------------------------------ | ----------------------------------------------------- |
| [docs/STATUS.md](docs/STATUS.md)                 | Apa yang sudah jalan dan belum                        |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)     | Komponen sistem dan aliran datanya                    |
| [docs/FLOW-GATE.md](docs/FLOW-GATE.md)           | Urutan pemeriksaan di gate masuk dan keluar           |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)       | Detail teknis: config, port, web, e2e, service Python |
| [docs/SPEC-EDGE.md](docs/SPEC-EDGE.md)           | Spesifikasi edge: perangkat, API, skenario            |
| [docs/SPEC-DATA.md](docs/SPEC-DATA.md)           | Skema database                                        |
| [docs/SPEC-SYNC-BPT.md](docs/SPEC-SYNC-BPT.md)   | Kontrak kirim data ke cloud BPT                       |
| [docs/GLOSSARY.md](docs/GLOSSARY.md)             | Arti istilah (SPA, LO, GR/GI, lane, dll.)             |
| [docs/adr/](docs/adr/)                           | Keputusan desain dan alasannya                        |
| [docs/TODO.md](docs/TODO.md)                     | Pekerjaan yang belum selesai                          |
| [docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md) | Pertanyaan yang masih menunggu jawaban                |

## Kontribusi

- Buat branch dari `dev` dengan nama `<tipe>/<deskripsi>` (misal fix/tablet-menu), lalu PR ke `dev`.
- Pesan commit pakai format Conventional Commits, bahasa Inggris.
- Jalankan `make check` sebelum membuka PR, dan perbarui docs yang terkait ([docs/DOCS-MAP.md](docs/DOCS-MAP.md)).

Aturan lengkap: [CONTRIBUTING.md](CONTRIBUTING.md).

## Keamanan

Jangan laporkan celah keamanan lewat issue publik. Caranya ada di [SECURITY.md](SECURITY.md).
