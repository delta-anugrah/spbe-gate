# TODO — SPBE Gate

Per **4 November 2026**. Urutan dan definisi selesai (DoD) tiap milestone tetap di
[docs/TASKS.md](docs/TASKS.md); yang sudah jalan ada di [progress.md](progress.md).

## Perlu keputusan dulu

- [ ] **Absen dicatat sebagai apa?** Halaman Absen sekarang hanya menampilkan hasil cek, belum
  menyimpan riwayat. Usul: catat setiap cek sebagai kejadian (attempt/gate_event, SPEC-DATA) supaya
  ikut tersinkron ke pusat.
- [ ] **Wajah ganda saat daftar** (OQ #12): tolak (`DUPLICATE_FACE`) atau cukup peringatan? Sekarang
  satu orang bisa terdaftar dua kali, dan cek 1:N bisa memilih crew yang salah.
- [ ] **Integrasi kode:** repo sudah ada di [delta-anugrah/spbe-gate](https://github.com/delta-anugrah/spbe-gate)
  (private), tapi `main` baru berisi blueprint. Perbarui `main` dari `dev` (PR) saat siap.
- [ ] **RFID di gate:** kapan mulai membaca tag dari reader di lajur (M2 `rfid_sim`, M7 Chainway UR4)?
  Kode tag sudah bisa didaftarkan di halaman Kendaraan.
- [ ] Open questions #1–#11 di [docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md): protokol Chainway
  UR4, format dokumen SPA/LO dari ERP, jumlah lajur, auto-close palang, retensi foto, hosting pusat,
  dan lainnya.

## Lanjutan dari pekerjaan terakhir

- [ ] **Gate keluar (lane OUT, langkah 3 dari slide):** penerimaan → parameter bongkar awal/akhir
  (level, tekanan, suhu) lalu Good Received; penyaluran → QC sampling + tanda tangan agen dan
  jumlah tabung isi sesuai LO lalu Good Issue; visit selesai, dokumen jadi `CONSUMED`.
- [ ] **Halaman Logbook (langkah 4):** riwayat visit dan tiap tahap gate (`gate_events`),
  pengganti logbook manual.
- [ ] Gate masuk: foto segel wajib untuk penerimaan (SPEC-EDGE §4.1) belum ada; mode
  `enforcement: block` baru diuji di test, belum di tablet; status lajur masih polling 1 detik
  (WebSocket nanti, M4).

- [ ] Uji alur Daftar → Absen dengan webcam asli dan beberapa orang (alur lengkap baru diuji dengan
  foto uji).
- [ ] Preview kamera tetap mengalir di tab browser yang tidak terlihat, jadi webcam tetap menyala
  selama halaman Absen/Daftar terbuka di tab mana pun. Hentikan preview saat tab disembunyikan.
- [ ] Cek wajah lebih stabil saat laptop sibuk: uji detektor wajah (YuNet) dengan 4 thread,
  sekarang 16.
- [ ] Kalibrasi quality gate wajah (ketajaman diukur di 112 px, OQ #11) dengan kamera gate asli.
- [ ] Ukur akurasi plat dengan data berlabel, lalu siapkan model deteksi plat YOLOX
  (`edge/models/plate_det.onnx`) lewat `tools/anpr/collect.py` dan `tools/anpr/TRAINING.md`.
- [ ] Plat kuning di video uji ("N 9951 U…") sering terbaca sebagian.
- [ ] Halaman Kendaraan: belum ada blokir/aktifkan kendaraan, kapasitas, dan masa berlaku KIR (kolomnya
  sudah ada di database).
- [ ] Makefile: target `tablet-install` dan `test-tablet` (disebut di `CLAUDE.md`) baru ada di
  `.PHONY`, isinya belum dibuat.

## Milestone tersisa (ringkas dari TASKS.md)

- [ ] **M0:** `deploy/docker-compose.dev.yml`, GitHub Actions (lint + test).
- [ ] **M2:** `bus.py`, `rfid_sim`, `io_sim`, aturan RFID, safety palang di driver IO, `Clock`.
- [ ] **M3:** lane IN sudah (state machine + service). Sisa: lane OUT, 16 skenario YAML +
  `tools/sim.py`, outbox dalam transaksi yang sama.
- [ ] **M4:** login PIN/JWT, Idempotency-Key, WebSocket, lane board + panel aksi, test semua endpoint
  tulis.
- [ ] **M5:** service face lewat bus.
- [ ] **M6:** publish `anpr` ke bus, mode `camera_http`.
- [ ] **M7:** driver RTSP, Modbus TCP, Chainway UR4, `/api/health` per device.
- [ ] **M8:** sync edge ↔ pusat (outbox uplink, downlink master dan dokumen).
- [ ] **M9:** API pusat (sync, admin, KPI, RBAC, ERP mock).
- [ ] **M10:** dashboard + data demo 7 hari.
- [ ] **M11:** hardening & deploy (compose prod, backup, TLS, metrics, runbook).
- [ ] **Fase 3:** kolektor ATG Modbus, counter tabung otomatis, ERP asli.
