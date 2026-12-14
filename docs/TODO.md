# TODO

Open work only. Finished items move to [PROGRESS](PROGRESS.md). Urutan dan definisi selesai (DoD) tiap
milestone tetap di [TASKS](TASKS.md); yang sudah jalan ada di [STATUS](STATUS.md).

## Now

- [ ] T-52 **Installer PC SPBE (T-51):** bpt v0.0.94 (identitas SPBE di jawaban aktivasi) sudah live di cloud dan agen-lokasi #16 sudah di `main` (2026-12-14); install.sh ujung ke ujung lulus di VM `pc-spbe-uji` (aktif sebagai PL-00007, SPBE UJT52). Sisa: bundel setup-pc-spbe.run (versi menu) dicoba sampai aktivasi di VM `pc-spbe-paket`, lalu di PC SPBE asli (uji lapangan Kamis 2026-12-17)
- [ ] T-54 **Dokumen SPA/LO dibuat di cloud (setelah Kamis):** Abel 2026-12-14: SPA/LO dibuat di BPT Auto cloud lalu dikirim ke PC SPBE; tablet cukup gate masuk/keluar dan cek dokumen. Butuh jalur baru cloud ke PC (sekarang dokumen hanya data lokal edge dan cloud cuma menerima salinan lewat spbe.kirim di BPT Auto); saklar `doc_check` kemungkinan nyala bawaan
- [ ] T-55 **Kode aktivasi salah atau kosong** menghentikan installer (uji Abel 2026-12-14: harus jalankan ulang dari awal); tanya ulang kodenya saja. Di terminal agen-lokasi kode kosong berujung traceback, ganti dengan pesan bersih
- [ ] T-53 **Pasang tanpa akun GitHub:** sebagian selesai 2026-12-14: `deploy/pc-spbe/bundle.sh` membuat bundel satu berkas setup-pc-spbe.run (spbe-gate, agen-lokasi cabang main, model ONNX, `SHA256SUMS`) dan sudo bash setup-pc-spbe.run memasang PC SPBE dengan satu perintah (deploy/pc-spbe/README.md). Sisa: bundel diunduh teknisi lewat `curl` dari server kita (sekarang disalin lewat USB/scp), dan tanda tangan bundel (SHA256SUMS hanya mendeteksi rusak, bukan pemalsuan)
- [ ] T-47 **Gate fokus (merged ke `dev` lewat PR #21, 2026-12-08):** tes manual di tablet: login dengan isian otomatis Chrome, Setelan Gate 5 saklar mati (menu Gate langsung tersembunyi), tampilan gate di tablet (langkah ber-ikon, tanpa skor wajah), masuk (RFID + plat, checklist hanya APD, palang buka), keluar (langsung buka), Logbook jam masuk/keluar, saklar KIR (kolom KIR di Kendaraan dan HOLD `KIR_EXPIRED` hanya saat nyala), ubah saklar lalu langkah lajur kosong ikut dalam 5 detik, kolom Dokumen (Logbook, Perusahaan) dan GR/GI (Logbook) hilang saat saklarnya mati, langkah Gerbang hijau saat palang buka, tombol Masuk mati setelah diklik, wajah tidak cocok = langkah Face ID merah plus tombol "Daftarkan wajah driver", OUT tanpa langkah "Cek keluar" (restart `make dev` dulu). Gagal: buka issue/branch perbaikan
- [ ] T-48 Sebelum pilot: putuskan saklar KIR (`kir_check`) dinyalakan atau tidak. Saran: nyala (uji berkala wajib UU LLAJ, HOLD bisa diizinkan dengan alasan); mati sejak 2026-12-07 atas permintaan Abel. Isi tanggal KIR tiap kendaraan bila dinyalakan
- [ ] T-3 Fitur pendaftaran yang belum ada: AMT ↔ skid tank (AMT transportir lain yang boleh membawa skid tank itu; OQ #5 dijawab 2026-12-13: AMT dan driver satu PT sudah boleh membawa kendaraan PT itu mana pun, jadi layar ini hanya untuk pengecualian lintas PT) ([TASKS](TASKS.md))
- [ ] T-4 Laptop dev Windows: python3.exe di PATH (hard link ke python.exe di folder Python312; `make ai-lint` memanggilnya lewat Node, jadi skrip bash tidak cukup), integrasi fnm di `~/.bashrc` (Node 26.12.1 dari `.nvmrc`), `make`, `uv`, `pnpm` dan `gitleaks` di PATH (gitleaks terpasang lewat WinGet tapi foldernya tidak di PATH, jadi hook pre-commit gagal; yang lain tidak ada di bash, cmd maupun PowerShell; sementara pakai perintah target-nya langsung, lihat skill `new-worktree`), Docker untuk `make ci` ([README](../README.md))

## Next

- [ ] T-46 Setelan Gate: saklar lain yang masih di config, bukan di layar (mode `enforcement` warn/block, batas wajah; tukar tag sudah jadi saklar `tag_check` 2026-12-13, nyala bawaan sejak migrasi 0009); pindahkan ke `gate_settings` bila Developer perlu mengubahnya tanpa bongkar config
- [ ] T-41 Aktivasi PC: QR dibaca dari foto (`<input capture>` + `jsqr`) karena web dibuka lewat `http://<IP LAN>` dan browser memblokir kamera langsung di http. Kamera live (`getUserMedia`, `BarcodeDetector`) butuh HTTPS di LAN (sertifikat di mini PC); layak bila foto QR ternyata merepotkan di lapangan (`apps/web/src/app/developer/aktivasi-pc/`, `apps/web/src/lib/kode-aktivasi.ts`)
- [ ] T-42 SUPERVISOR_PIN 123456: ganti per PC atau hapus sebelum produksi (PIN yang sama di semua PC berarti satu bocor, semua terbuka; `apps/web/src/server/sign-in.ts`, `packages/core/src/config/project-schema.ts`)
- [ ] T-44 Catatan rentang yang sama (seperti form bongkar) untuk berat sampel QC (maks 100 kg)
- [ ] T-43 **Alamat mini PC tetap (Abel 2026-11-17):** tablet membuka web app di IP LAN mini PC (mis. `http://192.168.1.50`), jadi IP itu tidak boleh berubah setelah router restart (DHCP reservation atau IP statis). Diatur dari dalam app (menu developer/pengaturan): tampilkan alamat yang dipakai mini PC dan cara tablet menyambung (mis. QR alamat), tanpa script atau setel manual di terminal
- [ ] T-39 Batas login per IP (`apps/web/src/server/sign-in.ts`) dan laporan error browser (`apps/web/src/platform/report-server.ts`) percaya `X-Forwarded-For`; tanpa reverse proxy (M11) header itu buatan klien, jadi batas IP bisa diakali dan junk kode bisa menggusur hitungan kode lain (peta penuh 10.000 kunci). Usul: baca header hanya bila setelan proxy tepercaya ada, dan buang jendela kedaluwarsa dulu sebelum yang aktif
- [ ] T-34 **Track edge:** catat petugas di checklist dan override: layanan proses menerima `x-staff-id` dari proxy web app dan menyimpannya sebagai `user_id` (`edge/spbe_edge/api/lanes.py`)
- [ ] T-31 `make e2e`: halaman memanggil /api, jadi Playwright perlu edge uji (kamera dari foto) di webServer. Sudah: Postgres e2e sendiri (e2e/.pgtest (dibuat saat tes) lewat `tools/dev.py url`, dari `project.mk`) dan masuk sebagai Developer uji (`POST /test-only/developer`); tanpa edge (job e2e template, `.github/workflows/e2e.yml`) `make e2e` melewati spec yang masuk lewat `testIgnore` di `playwright.config.ts` dan mencetak satu baris alasannya; semua spec jalan di job `e2e` milik proyek (`.github/workflows/python.yml`, dengan `make edge-install`). Belum: edge uji untuk halaman yang memanggil layanan proses. Untuk HOLD wajah, edge uji perlu `enforcement: block` (mode warn hanya memberi flag) dan `live_threshold` di bawah 0.68 (foto uji tidak lolos cek wajah asli 0.80)
- [ ] T-5 **Absen dicatat sebagai apa?** Halaman Uji Face ID (dulu Absen) hanya menampilkan hasil cek, belum menyimpan riwayat; pemilik (2026-11-05) menyebut fungsinya untuk menguji Face ID driver, jadi riwayat mungkin tidak perlu. Usul: catat setiap cek sebagai kejadian (attempt/gate_event, SPEC-DATA) supaya ikut tersinkron ke pusat
- [ ] T-6 **Wajah ganda saat daftar** (OQ #12): tolak (`DUPLICATE_FACE`) atau cukup peringatan? Sekarang satu orang bisa terdaftar dua kali, dan cek 1:N bisa memilih crew yang salah ([OPEN_QUESTIONS](OPEN_QUESTIONS.md))
- [ ] T-7 **Integrasi kode:** `main` baru berisi blueprint; perbarui `main` dari `dev` (PR) saat siap
- [ ] T-8 **RFID di gate:** kapan mulai membaca tag dari reader di lajur (M2 `rfid_sim`, M7 Chainway UR4)? Kode tag sudah bisa didaftarkan di halaman Kendaraan
- [ ] T-49 Jawab OQ #19 (teks "tim nexio") dan #20 (sidebar lipat otomatis di tablet) ([OPEN_QUESTIONS](OPEN_QUESTIONS.md))
- [ ] T-9 Open questions #1–#11, #14–#16: protokol Chainway UR4, format dokumen SPA/LO dari ERP, jumlah lajur, auto-close palang, retensi foto, hosting pusat, kg Good Received, penyimpanan tanda tangan QC, aturan kendaraan diblokir/KIR/SIM ([OPEN_QUESTIONS](OPEN_QUESTIONS.md))
- [ ] T-10 **Tanda tangan QC** (OQ #15): belum ikut sync ke pusat, belum ada retensi, belum bisa dilihat ulang di tablet
- [ ] T-11 Logbook: ekspor (CSV/PDF) untuk pengganti logbook kertas, filter per lajur/kendaraan
- [ ] T-12 Gate masuk: foto segel wajib untuk penerimaan (SPEC-EDGE §4.1; hanya berlaku saat saklar `cargo_check` nyala); mode `enforcement: block` baru diuji di test, belum di tablet; status lajur masih polling 1 detik (WebSocket nanti, M4)
- [ ] T-13 Uji alur Daftar Face ID Driver → Uji Face ID dengan webcam asli dan beberapa orang (alur lengkap baru diuji dengan foto uji)
- [ ] T-14 Preview kamera tetap mengalir di tab browser yang tidak terlihat, jadi webcam tetap menyala selama halaman Uji Face ID/Daftar terbuka di tab mana pun. Hentikan preview saat tab disembunyikan
- [ ] T-15 Cek wajah lebih stabil saat laptop sibuk: uji detektor wajah (YuNet) dengan 4 thread, sekarang 16
- [ ] T-16 Kalibrasi quality gate wajah (ketajaman diukur di 112 px, OQ #11) dengan kamera gate asli
- [ ] T-17 Ukur akurasi plat dengan data berlabel, lalu siapkan model deteksi plat YOLOX (plate_det.onnx di `edge/models/`) lewat `tools/anpr/collect.py` dan `tools/anpr/TRAINING.md`
- [ ] T-18 Plat kuning di video uji ("N 9951 U…") sering terbaca sebagian

## Later

- [ ] T-21 **M4:** Idempotency-Key, WebSocket, lane board + panel aksi, test semua endpoint tulis ([TASKS](TASKS.md))
- [ ] T-22 **M6:** mode `camera_http` (ANPR on-camera lewat POST /anpr/hook/{lane}) ([TASKS](TASKS.md))
- [ ] T-23 **M7:** driver RTSP, Chainway UR4, health per device ([TASKS](TASKS.md)). Modbus TCP sudah: lajur dengan IO module `driver: modbus_tcp` baca loop dan buka palang sendiri (`edge/spbe_edge/devices/io_modbus.py`, cek teknisi `python -m spbe_edge.devices.io_check`); belum dites ke alat asli. RFID masih tanpa driver (lajur dapat tag dari POST rfid halaman Gate), dan POST arrive/leave tetap ada sebagai jalur manual; batasi endpoint itu begitu alat asli terpasang
- [ ] T-24 **M8:** sync edge ↔ cloud bpt: sisi spbe-gate (outbox lengkap + serah) sudah jalan; sisa `agen-lokasi` (Fase 3) dan bukti ujung ke ujung dengan bpt.spbe.kirim (langkah 4 Task 5, pengirim dev: python -m spbe_edge.sync.kirim_bpt, setelah bpt punya method itu) ([TASKS](TASKS.md))
- [ ] T-25 **M9:** API pusat (sync, admin, KPI, RBAC, ERP mock) ([TASKS](TASKS.md))
- [ ] T-26 **M10:** dashboard pusat (app kedua di `apps/`, mengikuti `apps/web`) + data demo 7 hari ([TASKS](TASKS.md))
- [ ] T-27 **M11:** hardening & deploy (backup, TLS, metrics, rilis siap pakai tanpa build di PC). Installer produksi PC SPBE sudah ada: `deploy/pc-spbe` (T-51) ([TASKS](TASKS.md))
- [ ] T-28 **Fase 3:** kolektor ATG Modbus, counter tabung otomatis, ERP asli ([TASKS](TASKS.md))
- [ ] T-30 Move to template: di Windows 5 test logger (`packages/core/src/logger/logger.test.ts`, pemisah path Windows) dan 8 hook test (`.claude/hooks/hooklib.py` memanggil os.killpg) gagal, jadi `make check` tidak bisa hijau di Windows
- [ ] T-32 Move to template: bagian umum skill `new-worktree` (session Claude kedua di worktree sendiri, `make setup`, port `WEB_PORT` dan `E2E_WEB_PORT` per session)
- [ ] T-29 Move to template: tempat untuk workflow CI milik proyek (sekarang `.github/workflows/python.yml` ada di folder yang dikelola template) dan dukungan komponen Python (uv, ruff, mypy, pytest) di `make check`
