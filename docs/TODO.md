# TODO

Open work only. Finished items move to [PROGRESS](PROGRESS.md). Urutan dan definisi selesai (DoD) tiap
milestone tetap di [TASKS](TASKS.md); yang sudah jalan ada di [STATUS](STATUS.md).

## Now

- [ ] T-3 Fitur pendaftaran yang belum ada: AMT ↔ skid tank (AMT transportir lain yang boleh membawa skid tank itu, menunggu OQ #5) ([TASKS](TASKS.md))
- [ ] T-4 Laptop dev Windows: python3.exe di PATH (hard link ke python.exe di folder Python312; `make ai-lint` memanggilnya lewat Node, jadi skrip bash tidak cukup), integrasi fnm di `~/.bashrc` (Node 26.12.1 dari `.nvmrc`), `make`, `uv`, `pnpm` dan `gitleaks` di PATH (gitleaks terpasang lewat WinGet tapi foldernya tidak di PATH, jadi hook pre-commit gagal; yang lain tidak ada di bash, cmd maupun PowerShell; sementara pakai perintah target-nya langsung, lihat skill `new-worktree`), Docker untuk `make ci` ([README](../README.md))

## Next

- [ ] T-38 Gate: HOLD `LICENSE_EXPIRED` menampilkan tombol "Ulangi cek wajah" karena `apps/web/src/app/gate/_parts/steps.ts` memasukkannya ke `FACE_HOLDS`, tapi edge menolak dengan `NOT_A_FACE_HOLD` (`FACE_HOLDS` di `edge/spbe_edge/orchestrator/lane_in.py` tanpa `LICENSE_EXPIRED`). Usul: sembunyikan tombol itu untuk `LICENSE_EXPIRED` (wajah sudah cocok, yang bermasalah SIM), tambah test
- [ ] T-36 Docs basi: `docs/STATUS.md` (M0 bilang belum ada GitHub Actions padahal `.github/workflows/ci.yml` dan `.github/workflows/python.yml` jalan di push `dev`; masih menyebut "tablet" dan "edge menyajikan tablet di /"; jumlah halaman 12 lawan 10; bagian Cara menjalankan memakai path Windows dan belum menyebut `SUPERVISOR_PIN` serta langkah torch di `make models`), docstring `tools/dev.py` (port 8000 padahal Makefile 8001, path Windows), CLAUDE.md menyebut logging `structlog` padahal edge memakai `logging` standar
- [ ] T-37 Login: batas 5 percobaan per kode per 5 menit ikut menghitung login yang benar dan hanya per kode (`apps/web/src/server/sign-in.ts`), jadi siapa pun yang tahu kode SPV-001 bisa mengunci supervisor 5 menit. Usul: hitung hanya yang gagal, tambah batas per IP
- [ ] T-34 **Track edge:** catat petugas di checklist dan override: layanan proses menerima `x-staff-id` dari proxy web app dan menyimpannya sebagai `user_id` (`edge/spbe_edge/api/lanes.py`)
- [ ] T-31 `make e2e`: halaman memanggil /api, jadi Playwright perlu edge uji (kamera dari foto, Postgres sementara) di webServer; Chromium Playwright belum terpasang di laptop dev; tes juga perlu masuk dulu (petugas uji)
- [ ] T-5 **Absen dicatat sebagai apa?** Halaman Uji Face ID (dulu Absen) hanya menampilkan hasil cek, belum menyimpan riwayat; pemilik (2026-11-05) menyebut fungsinya untuk menguji Face ID driver, jadi riwayat mungkin tidak perlu. Usul: catat setiap cek sebagai kejadian (attempt/gate_event, SPEC-DATA) supaya ikut tersinkron ke pusat
- [ ] T-6 **Wajah ganda saat daftar** (OQ #12): tolak (`DUPLICATE_FACE`) atau cukup peringatan? Sekarang satu orang bisa terdaftar dua kali, dan cek 1:N bisa memilih crew yang salah ([OPEN_QUESTIONS](OPEN_QUESTIONS.md))
- [ ] T-7 **Integrasi kode:** `main` baru berisi blueprint; perbarui `main` dari `dev` (PR) saat siap
- [ ] T-33 Halaman Proses (web) menulis parameter bongkar dan QC tanpa baris outbox, jadi belum ikut sync ke pusat (M8): tulis outbox di transaksi yang sama, seperti lajur gate (`edge/spbe_edge/db/outbox.py`, SPEC-EDGE §4.3)
- [ ] T-8 **RFID di gate:** kapan mulai membaca tag dari reader di lajur (M2 `rfid_sim`, M7 Chainway UR4)? Kode tag sudah bisa didaftarkan di halaman Kendaraan
- [ ] T-9 Open questions #1–#11, #14–#16: protokol Chainway UR4, format dokumen SPA/LO dari ERP, jumlah lajur, auto-close palang, retensi foto, hosting pusat, kg Good Received, penyimpanan tanda tangan QC, aturan kendaraan diblokir/KIR/SIM ([OPEN_QUESTIONS](OPEN_QUESTIONS.md))
- [ ] T-10 **Tanda tangan QC** (OQ #15): belum ikut sync ke pusat, belum ada retensi, belum bisa dilihat ulang di tablet
- [ ] T-11 Logbook: ekspor (CSV/PDF) untuk pengganti logbook kertas, filter per lajur/kendaraan
- [ ] T-12 Gate masuk: foto segel wajib untuk penerimaan (SPEC-EDGE §4.1); mode `enforcement: block` baru diuji di test, belum di tablet; status lajur masih polling 1 detik (WebSocket nanti, M4)
- [ ] T-13 Uji alur Daftar Face ID Driver → Uji Face ID dengan webcam asli dan beberapa orang (alur lengkap baru diuji dengan foto uji)
- [ ] T-14 Preview kamera tetap mengalir di tab browser yang tidak terlihat, jadi webcam tetap menyala selama halaman Uji Face ID/Daftar terbuka di tab mana pun. Hentikan preview saat tab disembunyikan
- [ ] T-15 Cek wajah lebih stabil saat laptop sibuk: uji detektor wajah (YuNet) dengan 4 thread, sekarang 16
- [ ] T-16 Kalibrasi quality gate wajah (ketajaman diukur di 112 px, OQ #11) dengan kamera gate asli
- [ ] T-17 Ukur akurasi plat dengan data berlabel, lalu siapkan model deteksi plat YOLOX (plate_det.onnx di `edge/models/`) lewat `tools/anpr/collect.py` dan `tools/anpr/TRAINING.md`
- [ ] T-18 Plat kuning di video uji ("N 9951 U…") sering terbaca sebagian

## Later

- [ ] T-21 **M4:** Idempotency-Key, WebSocket, lane board + panel aksi, test semua endpoint tulis ([TASKS](TASKS.md))
- [ ] T-22 **M6:** mode `camera_http` (ANPR on-camera lewat POST /anpr/hook/{lane}) ([TASKS](TASKS.md))
- [ ] T-23 **M7:** driver RTSP, Modbus TCP, Chainway UR4, health per device ([TASKS](TASKS.md)); device sim RFID dan IO belum dipasang saat runtime (lajur digerakkan POST arrive/rfid/plate/leave dari halaman Gate, boleh untuk gate keeper), jadi batasi endpoint itu begitu alat asli terpasang
- [ ] T-24 **M8:** sync edge ↔ pusat (outbox uplink, downlink master dan dokumen) ([TASKS](TASKS.md))
- [ ] T-25 **M9:** API pusat (sync, admin, KPI, RBAC, ERP mock) ([TASKS](TASKS.md))
- [ ] T-26 **M10:** dashboard pusat (app kedua di `apps/`, mengikuti `apps/web`) + data demo 7 hari ([TASKS](TASKS.md))
- [ ] T-27 **M11:** hardening & deploy (compose prod, backup, TLS, metrics, runbook) ([TASKS](TASKS.md))
- [ ] T-28 **Fase 3:** kolektor ATG Modbus, counter tabung otomatis, ERP asli ([TASKS](TASKS.md))
- [ ] T-30 Move to template: di Windows 5 test logger (`packages/core/src/logger/logger.test.ts`, pemisah path Windows) dan 8 hook test (`.claude/hooks/hooklib.py` memanggil os.killpg) gagal, jadi `make check` tidak bisa hijau di Windows
- [ ] T-32 Move to template: bagian umum skill `new-worktree` (session Claude kedua di worktree sendiri, `make setup`, port `WEB_PORT` dan `E2E_WEB_PORT` per session)
- [ ] T-29 Move to template: tempat untuk workflow CI milik proyek (sekarang `.github/workflows/python.yml` ada di folder yang dikelola template) dan dukungan komponen Python (uv, ruff, mypy, pytest) di `make check`
