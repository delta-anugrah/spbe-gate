# Status: SPBE Gate

Status per **17 Desember 2026**. Checklist milestone resmi tetap di [TASKS](TASKS.md);
yang belum dikerjakan ada di [TODO](TODO.md), riwayat per sesi di [PROGRESS](PROGRESS.md).

## Ringkasan

- **Sudah bisa dicoba di satu laptop:** web app (Next.js, `apps/web`) dengan menu Gate (Gate, Bongkar & QC, Dokumen, Riwayat Kendaraan),
  Data (Daftar Baru hanya selama `tablet_register` nyala, Kendaraan, AMT, Perusahaan), Lainnya (Petugas, Panduan untuk yang memegang gate; untuk Developer juga
  Skid tank, Truk agen dan Plat, bawaan Nonaktif) dan 5 menu Developer: Perangkat (tab Reader RFID, Kamera ANPR, Palang, Loop, Rekaman, Cek Kamera Plat, Wajah Gagal, Riwayat Putus), Setelan Gate (tab Gate dan Halaman), Uji Gate, Peran & Akses, Aktivasi PC; Akun lewat nama petugas; plus halaman Masuk. Edge (FastAPI) hanya menjalankan proses. Kamera wajah = webcam
  laptop, kamera ANPR = video rekaman gate.
- **Palang tidak turun di atas orang atau truk (2027-01-02; belum dipasang di PC, belum dicoba di alat, T-148):** lintasan baru
  selesai setelah loop terisi minimal 3 detik; selama palang turun loop terus dibaca dan palang naik lagi kalau terisi; palang
  yang masih naik tanpa truk tampil sebagai baris merah dengan tombol Turun. Kendaraan dari PT yang dinonaktifkan Pertamina ditahan di
  gate masuk dengan penjelasan, dan tetap boleh keluar ([SPEC-EDGE](SPEC-EDGE.md) §3.4, [FLOW-GATE](FLOW-GATE.md)).
- **Orang di loop bukan truk (2026-12-31; belum dipasang di PC, T-129):** kejadian yang hanya dilihat loop dicocokkan dengan rekaman
  kamera plat. Jalan kosong atau hanya orang: "Tidak ada kendaraan", motor: "Motor", keduanya tidak dihitung di BPT Auto; yang tidak
  pasti (gelap, tanpa rekaman) jadi "Belum pasti", bukan "Tanpa proses". Loop dan pengaman palang tidak berubah ([SPEC-EDGE](SPEC-EDGE.md) §3.8).
- **Pemberitahuan koneksi dan palang dicoba ulang (2026-12-29; belum dipasang di PC, belum dicoba di tablet asli):** di semua halaman
  dan halaman Masuk, satu baris di bawah layar: "Sinyal ke PC lemah" (jawaban lebih dari 3 detik) atau "Tablet terputus dari PC"
  (10 detik tanpa jawaban, atau dua kali gagal). Di halaman Gate juga "Alat palang terputus dari PC" selama relay tidak menjawab, dan label
  lajur "Palang tidak merespons". Masuk menyerah setelah 20 detik. Perintah naik yang gagal diulang sampai 10 detik ([SPEC-EDGE](SPEC-EDGE.md) §3.4).
- **Nama perusahaan di pesan AMT (2026-12-28; belum dilihat di tablet asli):** rekam wajah, hapus wajah, izin dan hapus AMT menyebut
  nama dan perusahaannya, supaya dua AMT bernama sama tidak tertukar; saat merekam dari daftar AMT, baris namanya tetap terlihat.
- **Ikon di tiap tombol (2026-12-25; belum dilihat di tablet asli):** semua tombol berlabel punya ikon garis di sebelah teksnya
  (`apps/web/src/components/button-icon.tsx`; satu ikon satu arti, aturannya di [DEVELOPMENT](DEVELOPMENT.md)). Hanya tampilan.
- **Mode gate Otomatis / Manual per lajur (2026-12-23, migrasi 0037; belum dicoba di tablet):** halaman Gate punya
  pilihan Otomatis / Manual per lajur (tersimpan di PC, bawaan Otomatis). Manual: tag RFID dan loop di lajur kosong
  diabaikan sampai gate keeper menekan Mulai scan (jendela 15 detik, hitung mundur, Batal); spanduk merah tetap tampil
  selama Manual. Lintasan yang sudah jalan tidak terpengaruh; edge restart menutup jendela. Flag lama `ANPR_MISS` tidak
  ditampilkan lagi di halaman Gate dan Logbook (SPEC-EDGE §4.4, FLOW-GATE).
- **Reader RFID Electron, sisi edge (2026-12-22, T-104, migrasi 0035; belum dicoba di perangkat):** driver `electron_tcp`
  boleh di `rfid_readers` dengan setelannya (daya, beep, kanal, scan time, jendela kekuatan); tiap bacaan membawa
  kekuatan 0-100 (dari RSSI, atau persen poll untuk Electron), lajur dipilih dari kekuatan; GET /rfid/readers membawa
  `strength`, `firmware`, `power_dbm`; rute edge relay, beep dan jaringan reader; driver edge (`edge/spbe_edge/devices/rfid_electron.py`, `edge/spbe_edge/devices/rfid_electron_net.py`) dan halaman web ada, sudah tersambung ke reader asli (firmware 3.63) tapi belum dites dengan truk.
- **Sisi tag RFID (2026-12-22, T-102, migrasi 0034):** tiap tag punya sisi truk, Sisi Sopir atau Sisi Kenek (dilihat dari
  truknya sendiri), satu tag aktif per sisi (`TAG_SIDE_TAKEN`, cloud `TAG_CLOUD_SIDE_TAKEN`); tag lama tanpa
  sisi. Sejak 2026-12-25 layar tidak menanyakan sisi (tag pertama Sisi Sopir, kedua Sisi Kenek). Pasang Tag: pilih truk, plus panel Tag terbaca (semua tag yang
  terbaca saat itu dengan kendaraannya, status, KIR, atau "Belum terdaftar").
- **Dua tag RFID per kendaraan (2026-12-22, T-101):** maks. 2 tag aktif per truk, tanpa persetujuan MOR; truk sah
  kalau salah satu tagnya terbaca (gate masuk, keluar, Plat dari RFID); tag ketiga ditolak (`TAG_LIMIT`, cloud
  `TAG_CLOUD_HAS_TAG`). Tag kedua tidak mencabut yang pertama; Tag hilang memilih tag mana (per EPC). Tanpa migrasi.
- **Panduan (dulu Belajar, 2026-12-25, T-62; dicoba di emulator Android 15 seukuran Tab A11, belum di tablet aslinya):** tutorial gate keeper di menu Panduan (`apps/web/src/app/belajar`): daftar misi (Kenalan dengan layar, Truk masuk,
  Truk keluar, Truk tertahan, dan Daftar baru bila menu Daftar Baru terbuka), tiap misi berjalan di layar aslinya dengan sorotan yang harus ditekan. Semua data dibuat di browser:
  tidak ada permintaan latihan yang sampai ke lajur, palang atau database; yang dibaca dari PC hanya siapa yang masuk dan keadaan lajur asli (tiap 2 detik);
  truk yang datang ke lajur yang tadinya kosong menutup latihan lalu membuka Gate. Langkah mengikuti saklar Setelan Gate dan hak petugas. Misi Truk tertahan berlatih mode peringatan (`enforcement: warn`), seperti di lokasi: catatan, Buka palang, Ya, buka palang (2026-12-27). Terbuka sendiri saat Gate Keeper pertama kali
  masuk di tablet itu; sesudahnya lewat menu Panduan. Misi yang selesai dicatat per petugas di tablet itu saja.
- **Menu diringkas (2026-12-25, T-112, migrasi 0038; belum dicoba di Tab A11):** Gate Keeper melihat 9 menu (dulu 12 sampai 14):
  Gate, Dokumen, Riwayat Kendaraan, Daftar Baru, Kendaraan, AMT, Perusahaan, Petugas, Panduan. Skid tank, Truk agen dan Plat dimatikan
  (`disabled_features`; Developer tetap melihatnya dengan tanda "Nonaktif" dan bisa menyalakannya lagi). Gate demo tertutup untuk selain
  Developer selama Gate dengan alat asli nyala, karena tag simulasi di sana membuka palang asli; server juga menolak perintah simulasinya (tag, plat, kendaraan datang) lewat API. Daftar RFID jadi tab Pasang Tag di Kendaraan,
  Face ID jadi menu AMT, Gate Keluar Saja jadi tab di Uji Gate, Halaman pindah ke Setelan Gate. Alamat lama dialihkan.
- **Koreksi layar dari Abel (2026-12-25; belum dicoba di Tab A11):** Gate: status palang di kanan judul lajur, tombol Otomatis dan
  Manual sama lebar dengan penjelasannya; kendaraan belum terdaftar punya tombol untuk mendaftarkannya dengan platnya sudah terisi;
  Palang Darurat menampilkan denah letak Palang 1 dan 2 bila lajur punya dua palang. Daftar Baru: langkahnya lingkaran bernomor,
  dan panduan pasang tag muncul di halaman itu juga, dari reader IN, OUT atau meja. Sisi tag tidak ditanyakan lagi (tag pertama disimpan Sisi Sopir, kedua Sisi
  Kenek). Dokumen: LO (Truk Agen) bawaan, LO (Skid Tank), SPA (Skid Tank), produk 3 kg bawaan, Catatan opsional, saringan status dan
  jenis kendaraan di samping plat; Kendaraan: saringan Sudah / Belum ada RFID, jenis Truk BPT (`OWNER`). Skid tank boleh masuk dengan LO yang menyebutnya.
- **Pasang Tag (dulu Daftar RFID, 2026-12-22, T-100):** tab Pasang Tag di Kendaraan untuk Gate Keeper (fitur `daftar-rfid`, migrasi 0033, tanpa
  saklar). Pilih kendaraan dengan kurang dari 2 tag aktif (sejak 2026-12-28 daftarnya menyebut "Belum ada tag RFID" atau "Sudah 1 tag",
  yang belum punya tag di atas, dan ada kotak cari plat atau PT), semua reader aktif (antena lajur IN/OUT dan meja) dibaca sekaligus; satu tag
  baru yang bebas memunculkan konfirmasi yang menyebut reader dan lajurnya, hanya Ya yang memasang (lewat cloud dulu).
  Dua tag baru sekaligus tidak ditebak; Batal menyisihkan tag itu sampai diangkat. Tag hilang tetap tab Cek Tag (Developer).
- **Wajah dobel, isian tersimpan, kapan dibuat, klip suara (2026-12-27):** wajah yang sudah terdaftar ditolak dengan nama,
  kode dan PT pemiliknya (`FACE_TAKEN`, SPEC-EDGE §6.4). Isian Daftar Baru tetap ada saat pindah halaman atau muat ulang
  (tab itu saja, sampai login berikutnya; wajah yang belum disimpan diminta ulang sesudah 9 menit), dengan tombol Mulai dari awal. Kolom
  Dibuat (WIB) di Kendaraan (kapasitasnya pindah ke bawah Jenis supaya muat di tablet), AMT, Perusahaan dan Petugas, dan di detail Dokumen; data dari BPT Auto: saat masuk PC ini.
  Klip suara (`apps/web/public/suara/`) terbuka tanpa cek peran: sebelumnya tiap klip untuk Gate Keeper dialihkan ke halaman Gate utuh.
- **Daftar Baru (2026-12-22, T-93):** menu Daftar Baru di tablet (Agen, Kendaraan + tag RFID, Driver + Face ID, SPA/LO,
  Ringkasan; tiap langkah bisa cari dan pilih yang sudah ada), hanya muncul selama saklar cloud `tablet_register` nyala.
  Saklar lokal `plate_from_rfid` (Setelan Gate, nyala bawaan sejak migrasi 0036, 2026-12-25) membuat tag RFID memutuskan sendiri (sekitar 2,5 detik) di gate masuk: kamera
  plat diabaikan (tanpa tunggu, tanpa `ANPR_MISS`, plat lain dari kamera hanya tampil ke Developer di Perangkat, tab Cek Kamera Plat), tablet menampilkan plat dari tag,
  tanpa tulisan apa pun soal kamera plat sejak tag pertama terbaca (`plate_by_tag`, 2026-12-30, belum dirilis),
  suara "RFID valid" lalu "Plat valid" tanpa eja (v0.1.33, tag 2026-12-22, draft belum ditandatangani). Saklar mati (2026-12-23): kamera
  ditunggu sampai `identify_s`, lalu kalau tidak terbaca plat dari tag dipakai seolah terbaca: tanpa `ANPR_MISS`, tanpa
  "dari RFID", suara "Plat valid", foto kamera plat tetap diambil.
- **Gestur geser (2026-12-16):** geser satu jari kiri ke kanan = kembali, kanan ke kiri = maju, hanya di riwayat app
  sendiri; tidak jalan dari field, kamera, tanda tangan, tabel lebar, dialog terbuka atau tepi layar (DEVELOPMENT.md, Web).
- **Alur lengkap 4 langkah slide klien jalan:** gate masuk → proses di dalam (bongkar / QC) → gate
  keluar dengan Good Received / Good Issue → logbook.
- **Belum ada:** driver loop dan palang di lapangan (masih simulasi kecuali Modbus TCP, ESP32 WiFi dengan loop, dan relay USB HID untuk palang saja), sinkron ke pusat,
  dashboard.
- **Kode:** repo publik [delta-anugrah/spbe-gate](https://github.com/delta-anugrah/spbe-gate).
  Pekerjaan terbaru di branch `dev`; `main` baru berisi import blueprint.

## Status milestone

| Milestone           | Status   | Catatan                                                                                                                                                                                                                                                                                                                                                                                |
| ------------------- | -------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| M0 Scaffolding      | sebagian | edge, central, web, Makefile, config loader, GitHub Actions (`.github/workflows/ci.yml` dan `.github/workflows/python.yml`, jalan di PR dan push `dev`). Belum: `deploy/docker-compose.dev.yml`. Dev jalan tanpa Docker lewat `make up` (`tools/stack.py`) atau `make dev`.                                                                                                            |
| M1 Data model edge  | selesai  | model SQLAlchemy, migrasi Alembic, repository, enkripsi template wajah, seed YAML; diuji dengan Postgres lokal (pgserver)                                                                                                                                                                                                                                                              |
| M2 Bus & device sim | selesai  | bus in-process bertipe, `Clock` (asli + palsu), reader RFID dan modul IO sim, aturan RFID §3.3, loop + palang per lajur dengan safety §3.4 (32 test, tanpa hardware). Lajur gate belum memakainya (M3)                                                                                                                                                                                 |
| M3 Orchestrator     | selesai  | lajur IN dan OUT di atas bus (`edge/spbe_edge/orchestrator/controller.py`): satu event = satu transaksi dengan outbox; snapshot `state` dan alert di bus; 21 skenario YAML lulus (coverage orchestrator 92%); `tools/sim.py run <skenario>`                                                                                                                                            |
| M4 Edge API + web   | sebagian | API proses edge (wajah, plat, lane gate); data (kendaraan, dokumen, visit bongkar/QC, logbook) dan 18 halaman di web app Next.js; login petugas. Belum: Idempotency-Key, WebSocket, lane board, panel aksi                                                                                                                                                                             |
| M5 Face             | selesai  | termasuk service face lewat bus (face/request, `face`). Latensi 24 ms per frame (batas DoD 150 ms)                                                                                                                                                                                                                                                                                     |
| M6 ANPR             | sebagian | aturan plat Indonesia, OCR, voting multi-frame, baca ulang selama IDENTIFYING lalu publish `anpr` sekali per pass, stream plat dibuka saat start, frame basi ditolak (2 s), baca Claude bersamaan dengan baca lokal 1 frame per percobaan (pilot, mati bawaan, T-90; bacaan lokal yang bukan plat tag dicek Claude dulu, T-113). Belum: mode `camera_http`, model deteksi plat (YOLOX) |
| M7–M11              | belum    | driver hardware, sync, API pusat, dashboard, deploy (M11 sebagian: installer PC SPBE `deploy/pc-spbe`, T-51)                                                                                                                                                                                                                                                                           |

## Yang sudah jalan

### Gate (demo) dan Gate

Nama menu sejak 2026-12-16 (Abel): yang simulasi "Gate" dengan badge "demo", yang dengan alat asli "Gate" (dulu "Gate langsung").

- Gate demo (/gate/; untuk Developer juga di Uji Gate, tab Gate demo): tertutup untuk selain Developer selama `live_gate` nyala (`REPLACED` di `apps/web/src/lib/features.ts`), hilang dari menu untuk semua: tag simulasinya masuk ke lajur asli. Lajur dikerjakan dari halaman Gate, perangkatnya disimulasikan di panel di bawah lajur sampai alat asli
  terpasang (M7).
- Gate (/gate-langsung/): lajur yang sama tanpa panel simulasi, untuk alat asli; gate
  keeper juga bisa membukanya. Halamannya tertutup (menu dan URL, untuk semua role termasuk Developer) sampai saklar "Alat gate sudah terpasang" (`live_gate`) nyala.
- Uji Gate (/developer/uji-gate, Developer saja): tab Gate demo dan tab Gate Keluar Saja (/developer/uji-gate?tab=keluar, 2026-12-22; alamat lama dialihkan): lajur keluar dengan alat asli dan tombol "Mulai gate keluar", untuk tes gate keluar dengan truk yang tidak lewat gate masuk: truk tertahan "Tidak ada catatan kendaraan ini masuk", lalu Izinkan dengan alasan.
- Tab lajur ikut truk (2026-12-22): halaman Gate pindah sendiri ke lajur yang baru kedatangan truk (tag di antena masuk: Gate masuk, di antena keluar: Gate keluar), hanya selama lajur yang tampil kosong; gate keeper yang sedang mengecek truk tidak dipindah.
- Koneksi putus di Gate (2026-12-22): layar lajur tetap tampil saat satu poll gagal (WiFi putus sebentar), tapi tombol aksi lajur ditolak dengan "Koneksi ke PC terputus…" sampai poll berhasil lagi; tap kedua selama aksi berjalan diabaikan.
- Preview kecil kamera plat lajur di atas data kendaraan, di kedua halaman (GET /api/v1/lanes/{lane}/plate.mjpg, 480 px, 2 fps, tanpa analisis). Sejak
  2026-12-25 tampil sendiri hanya saat truk tertahan karena identitasnya (`VEHICLE_UNKNOWN`, `RFID_MISSING`, `PLATE_RFID_MISMATCH`, `TAG_CHOICE`);
  selain itu tombol "Lihat kamera" / "Tutup kamera", berlaku untuk lintasan itu saja. Sejak 2026-12-28 tombol itu hanya ada
  selama plat belum diketahui (dari kamera atau tag), dan tidak ada di gate keluar yang cukup RFID, juga di gate masuk sejak tag memberi platnya (`plate_by_tag`, 2026-12-30).
- Menu tidak lagi tertahan jaringan lambat (2026-12-25): menekan menu langsung menutup gambar kamera dan menandai menu yang
  sedang dibuka, dan halaman tidak bertanya lagi ke PC selama jawaban sebelumnya belum datang (paling lama 10 detik).
- Foto bukti: satu JPEG terkompres dari kamera plat (plat terbaca) dan kamera wajah (wajah cocok) per lintasan, disimpan di PC 90 hari, tampil di halaman Gate (satu baris dengan preview kamera plat) dan Logbook (GET /api/v1/lanes/{lane}/photo/{attempt}/{plate|face}.jpg). Foto wajah perlu DPIA sebelum pilot.
- Dropdown kosong tidak buntu: perusahaan dibuat lewat modal "Buat baru" dari form Kendaraan dan Daftar wajah; kendaraan dan perusahaan kosong di Dokumen dan Tag RFID memberi tautan ke halamannya (T-67).
- Face ID gagal (2026-12-22, T-95): alasan asli tercatat (wajah tidak cocok, dikira foto/layar, tidak ada wajah, waktu habis), tidak lagi selalu "waktu habis"; teks alasan menyebut apa yang harus dilakukan, dan baris "Penyebab: ..." (gelap, silau, buram, terlalu jauh, menoleh, tidak ada wajah) tampil di Gate, detail, kotak HOLD dan tab Uji. Edge menulis satu baris log `face check` per cek (tanpa foto atau identitas).
- Setelah wajah AMT cocok (dan 3 detik), kamera wajah diganti kartu "Face ID AMT cocok" dengan nama dan kode AMT, misal Driver tester [AMT-001].
- Semua teks layar menyebut awak "AMT" (Abel 2026-12-23): peran DRIVER tampil "AMT", di pilihan peran "AMT (skid tank)" dan "AMT (truk agen)"; kode peran `DRIVER` di data, API dan DB tetap.
  Gambar kamera (`Picture`) menyambung ulang sendiri setelah error dan saat layar tablet kembali aktif.
- Langkah Identifikasi menulis jumlah bacaan yang masuk, "Identifikasi 1/2" sampai "2/2" (lajur keluar dengan Cek plat di gate keluar mati, dan gate masuk selama plat dari tag: "1/1", RFID saja). Begitu SPA/LO diminta,
  kolom nomornya langsung aktif (kursor di sana); jenis SPA/LO seperempat lebar, nomornya tiga perempat.
- Wajah cocok: kamera wajah tetap di atas 3 detik dengan centang hijau dan bingkai berdenyut, baru turun lagi.
- Di bawah langkah, hasil identifikasi per bacaan (Abel 2026-12-16): RFID dan Kamera plat masing-masing centang hijau
  begitu terbaca (EPC atau plat tampil), kuning "Menunggu…" selama identifikasi, merah "Tidak terbaca" bila HOLD atau
  sudah lewat tanpa bacaan itu. Baris Kamera plat tidak tampil di lajur keluar bila `exit_plate_check` mati,
  dan di lajur masuk selama tag memberi platnya (`plate_by_tag`).
- Tombol Reset di kepala panel selama lajur tidak kosong: setelah konfirmasi, lintasan selesai seperti loop kosong
  (percobaan ABANDONED, alasan RESET di logbook) dan lajur kosong lagi. Untuk gate yang terpicu tidak sengaja.
- Tombol Selesai di sebelah Reset (lajur masuk dan keluar, palang terbuka, tanpa sensor loop: `loop_sensor` false) menutup
  lintasan seperti loop. Sejak 2026-12-31 juga saat loop tidak terbaca (`loop_lost`, misalnya ESP32 mati), di lajur
  masuk dan keluar, dengan pertanyaan "Kendaraan sudah lewat?". Hanya lintasannya yang ditutup: palang tetap tidak
  turun sendiri selama loop tidak terbaca.
- Tag yang ditolak karena truknya baru lewat (jeda 60 detik) disebut di layar lajur dengan platnya dan hitung mundur
  (`tag_rest`, 2026-12-31); truk lain bisa langsung lewat. "Proses sekarang" melewati jeda itu, sesudah gate keeper
  memastikan truknya ada di depan gate.
- Gate bersama IN dan OUT: tag yang terbaca di lajur kosong selagi lajur lain gate itu masih memegang truk tidak
  dihitung, dan lajur itu menulis "Jalur masuk masih dipakai, tunggu kendaraan masuk selesai lewat.
  Kalau sudah lewat, tekan Selesai atau Reset di jalur masuk." (`portal_busy`).
- Truk keluar yang tidak tercatat masuk (2026-12-26, belum dites dengan truk): bila antena gate keluar membacanya lebih
  dulu, Gate Masuk bertanya "masuk atau keluar?"; "Kendaraan ini keluar" memindahkannya ke Gate Keluar, yang minta alasan
  sebelum palang dibuka (`to_exit`, SPEC-EDGE §3.3).
- Antrean RFID (2026-12-23, T-108, belum dites dengan truk): hanya tag terdaftar yang memulai lintasan; beberapa truk
  terbaca tanpa plat salah satunya (juga bila kamera membaca plat truk lain, 2026-12-25) = gate keeper memilih (`TAG_CHOICE`); lintasan yang ditinggal batal sendiri setelah 5 menit
  (`TAG_GONE`); peringatan truk ikut lewat (`TAILGATE`). SPEC-EDGE §3.3 dan §4.1.
- "Update sekarang" dari cloud langsung mengosongkan lajur (alasan `UPDATE` di logbook, truk mengulang setelah
  pembaruan); truk yang palangnya sedang atau sudah terbuka diselesaikan dulu. Update terjadwal tetap menunggu.
- Tag truk yang kunjungannya masih di dalam terbaca di lajur masuk: lajur tetap kosong, tapi kotak "tercatat masih
  di dalam sejak ..." tampil 30 detik dengan tombol Batalkan kunjungan (alasan minimal 2 huruf). Kunjungan jadi
  Dibatalkan (flag CANCELLED_AT_GATE), dokumennya tetap terpakai.
- Warna lajur: tab dan panel kendaraan lajur masuk hijau, lajur keluar merah (tema terang dan gelap).
- Suara gate (Abel 2026-12-16): klip Indonesia saat RFID, plat, dokumen dan Face ID lolos atau gagal, dan saat
  palang terbuka dan tertutup, "APD lengkap" begitu kotak APD dicentang (tablet lama: saat checklist disimpan; hapus centang diam), dan
  "Fasilitas bongkar siap" untuk skid tank begitu gate keeper menandainya siap (atau saat checklist lolos bila sudah siap
  sebelum truk datang); edge yang memutuskan klipnya (snapshot `voice`), tablet dan speaker mini PC hanya
  memutar. Delapan saklar Suara (tujuh nyala bawaan, termasuk `voice_apd` dan `voice_facility`; `voice_plate_spell` mati bawaan) dan Keluaran suara (Tablet,
  Speaker gate, Keduanya) di Setelan Gate, dengan tombol "Tes suara" (satu klip ke keluaran yang dipilih).
  Browser yang menolak suara memunculkan tombol "Aktifkan suara". Speaker gate perlu `speaker` di config edge.
  Klip tidak saling memotong (2026-12-18): yang berikutnya menunggu yang sedang diputar selesai, lalu jeda 0,2 s;
  klip yang sudah menunggu tidak diantre dua kali. Kecepatan suara di tablet (0,75x / 0,85x bawaan / 1x, migrasi 0023)
  di panel yang sama; speaker gate tetap 1x (`aplay` tidak bisa mengubah tempo).
- Bacakan plat nomor (gate masuk) (`voice_plate_spell`, migrasi 0021, mati bawaan; Abel 2026-12-17): bacaan plat
  pertama dari kamera dieja huruf demi huruf (37 klip `eja_*`, suara Ardi) sebelum suara RFID dan plat, sekali per truk,
  tidak untuk plat yang diketik, gate keluar, atau selama "Plat dari RFID" nyala. Plat terbaca tapi tidak terdaftar: klip baru "Plat tidak terdaftar".
- Buka palang padahal ada pemeriksaan yang tidak lolos (diizinkan gate keeper atau dicatat di mode warn): modal
  konfirmasi dulu, berisi yang tidak lolos dan catatan checklist, tombol Batal dan "Ya, buka palang". Catatannya
  wajib (Abel 2026-12-14): "Buka palang" mati sampai catatan diisi, petunjuk di bawah kolom (merah setelah
  ditinggal kosong), dan edge menolak checklist tanpa catatan dengan 422 `NOTES_REQUIRED`. Kendaraan yang lolos
  semua langsung dibuka tanpa modal, catatan boleh kosong.
- Tampilan lajur: tab lajur selebar halaman, dengan ikon panah dan nama "Gate masuk" / "Gate keluar" (nomor ditambah, mis. "Gate masuk 2", hanya bila satu arah punya lebih dari satu lajur; kunci pesan gate.laneName), kendaraan selebar halaman, langkah satu baris dengan
  ikon (hijau centang selesai, kuning sedang, merah silang tertahan, abu-abu belum; di layar sempit ikon di atas
  nama). Lajur masuk tiga langkah: Identifikasi (RFID dan plat), Face ID AMT, Gerbang (checklist APD dan palang);
  empat bila cek dokumen nyala (Dokumen di antara Identifikasi dan Face ID AMT). Lajur keluar: Identifikasi (tag RFID saja bila `exit_plate_check` mati, bawaan),
  Kunjungan ("Cek data masuk"), Cek keluar (hanya bila `exit_check` nyala), Gerbang ("Palang buka").
  Langkah Face ID AMT hanya hijau bila wajah cocok dengan awak terdaftar; lolos tanpa awak (mode warn) tetap merah.
  Langkah Dokumen juga tetap merah bila lolos dengan nomor SPA/LO yang gagal dicek (diizinkan gate keeper, catatan DOC_*);
  baris Dokumen lalu menampilkan nomor yang diketik plus tag merah alasannya (mis. "Dokumen ini sudah dipakai"), tanpa ditautkan ke kunjungan.
  Nomor SPA/LO boleh dikosongkan (Abel 2026-12-22): tombolnya jadi "Lanjut tanpa dokumen", lajur lanjut tanpa suara dan tanpa
  catatan `DOC_*` (juga dari tahanan `DOC_*`), baris Dokumen "-", langkah Dokumen Manual dengan nama petugas, Logbook "Tanpa dokumen, <kode petugas>".
  Di bawah kolom nomor SPA/LO tampil daftar SPA/LO yang masih terbuka dan berlaku (Abel 2026-12-23): tombol Pakai langsung memeriksa nomornya; truk yang dikenal hanya melihat miliknya, ketikan menyaring nomor, perusahaan atau plat (belum dicoba di tablet).
  Halaman Petugas tidak menampilkan akun Developer kecuali ke Developer sendiri (Abel 2026-12-23).
  Hasil Face ID (kotak merah atau hijau) tampil di bawah kamera wajah, tidak lagi menutupi gambar dan tombol Nyalakan kamera (Abel 2026-12-23).
  Detail kendaraan sebagai kotak dua kolom di samping kamera wajah (bertumpuk di layar sempit): kendaraan, tag RFID, dokumen (bila cek dokumen nyala), awak dan
  catatan selebar kotak, alur dan plat terbaca berdampingan; tanpa awak cocok ada tombol "Daftarkan wajah AMT" ke AMT tab Daftarkan Wajah (/?tab=daftar; hanya bagi peran yang boleh
  membukanya). Form checklist di bawah kolom detail, sejajar kaki kamera; kamera tanpa label LIVE
  dan lajur, berbingkai hijau saat wajah cocok dan merah saat tidak; tombol kamera kecil di pojok kanan atas, ikon
  kamera dicoret saat mati. Panel kendaraan setinggi layar, panel simulasi di bawahnya. Saat lajur dimuat tampil logo PERTA PAS berdenyut (seperti bpt). Baris Dokumen hanya tampil bila cek dokumen nyala. Kotak wajah tanpa angka skor: kuning
  "Mendeteksi..." (atau petunjuk seperti "Mendekat ke kamera"), hijau "Wajah terdeteksi"; hasil cocok tanpa skor.

### Gate masuk (lane IN-1)

- **Foto CCTV gate (2026-12-21, PR #125):** saat palang dibuka, edge mengambil satu frame CCTV (WebP, lebar paling
  besar 960 px, kualitas 70) yang disimpan di `gate_photos` sampai agen-lokasi meng-ack-nya; kamera mati atau lambat
  tidak pernah menahan palang.
- **Fokus gate (2026-12-07, Mas Samuel):** pemeriksaan di luar gate (dokumen, segel / jumlah tabung di checklist,
  cek keluar, masa berlaku KIR) dimatikan lewat saklar di Developer > **Setelan Gate** (`gate_settings`, migrasi 0006; keempatnya mati
  bawaan). Alur aktif: RFID + plat → wajah → APD → palang; keluar: RFID (plat hanya bila saklar Cek plat di gate keluar nyala) → kunjungan terbuka → palang, jam
  masuk dan keluar tercatat. Menu Dokumen dan Proses disembunyikan selama saklarnya mati. Alur lengkap di bawah ini
  tetap ada dan jalan lagi begitu saklarnya dinyalakan (`docs/FLOW-GATE.md`).
- Alur lengkap sesuai SPEC-EDGE §4.1 dan slide usulan klien: kenali kendaraan dari tag RFID + plat →
  cari SPA atau LO (skid tank) atau LO (truk agen) yang aktif → cek wajah awak (kandidat: AMT
  transportir / driver agen) → checklist gate keeper (APD; segel untuk skid tank, jumlah tabung
  sesuai LO untuk truk agen; LO tanpa jumlah: tidak ditanya) → palang terbuka → kendaraan lewat.
- Masalah (kendaraan tidak dikenal, plat ≠ tag, dokumen tidak ada, wajah tidak cocok, …) jadi
  HOLD: gate keeper _Izinkan_ atau _Tolak_ dengan alasan (min. 2 huruf, lewat modal). Mode `enforcement: warn`
  mengubah masalah ringan jadi catatan dan lanjut.
- **Wajah tidak tertukar (2026-12-31):** wajah di gate dibandingkan dengan semua kru terdaftar, bukan hanya kru PT truk
  itu, dan ambang cocok naik 0,363 → 0,45. Kru PT lain ditahan (`crew_check` mati: seperti wajah tidak cocok, mode warn hanya flag). Kru yang belum punya wajah tetap ditolak. Halaman
  AMT, Cek Wajah dan Gate menulis apa yang harus dan tidak boleh dilakukan saat wajah diambil (`FaceTips`).
- **Scan ulang Face ID dan Baca plat lagi (2026-12-17):** wajah gagal (HOLD wajah, `CREW_SUBSTITUTE`, atau flag
  wajah di checklist mode warn): kamera wajah kecil di baris kamera di samping Kamera plat dengan tombol _Scan ulang
  Face ID_ (lajur kembali ke cek wajah, kamera besar tampil lagi; tombol lama _Ulangi cek wajah_ di kotak HOLD dihapus).
  Plat belum terbaca di HOLD identitas (`VEHICLE_UNKNOWN` / `RFID_MISSING` / `PLATE_RFID_MISMATCH`): _Baca plat lagi_ di
  bawah Kamera plat membaca plat seperti saat IDENTIFYING (baca lokal dan cadangan bersamaan, paling lama identify_s; satu per lajur sekaligus, SPEC-EDGE §4.1). Wajah kru truk lain (`crew_check`) berbunyi
  "Wajah tidak cocok"; klip suara dipangkas ~1 detik supaya APD, fasilitas dan palang terdengar saat itu juga.
- Tercatat di database: attempt, visit (`IN_SITE`), dokumen jadi `IN_USE`, checklist, override,
  dan logbook (`gate_events` per tahap).
- **Reader RFID** (menu Developer > Perangkat, tab Reader RFID): reader UHF gate (`driver: uhf_tcp` GRIT, mode TCP Server + Active; atau `electron_tcp` Electron HW-VX6346KL, port 6000, edge mem-poll dalam mode Answer, tanpa RSSI, setelan daya/beep/kanal/scan time/jendela kekuatan per reader, plus tombol relay, tes bunyi dan jaringan) dan
  antenanya diatur di halaman web, bukan di config. Antena diikat ke lajur, atau tanpa lajur = meja
  pendaftaran. Reader wajib punya minimal 1 antena; reader baru langsung terisi Antena 1 di lajur pertama
  (tanpa antena berlajur, tag tidak memicu gate). Edge menyambung, memutus, atau menyambung ulang reader dalam ±5 detik setelah disimpan; status
  dan tag yang terbaca 30 detik terakhir tampil langsung, dengan kolom Plat kendaraan pemiliknya ("Belum terdaftar" bila tidak
  dikenal, "(diblokir)" bila kendaraannya diblokir; daftar kendaraan dimuat sekali saat tab dibuka). Reader `sim` menerima tag ketikan untuk uji.
- **Cek Tag** (Kendaraan, tab Cek Tag, fitur `tag-rfid`, hanya Developer; dulu Tag RFID): tempel tag di depan reader (meja pendaftaran), tag muncul
  dalam ±1 detik, pilih kendaraan, tekan Daftar. Tag yang sudah terpasang di kendaraan menampilkan platnya.
  Panel **Cek tag**: ketik atau scan EPC untuk melihat kendaraan pemilik tag (plat, jenis, perusahaan); jalan tanpa reader.
  Di tab Kendaraan, aksi baris **Pasang tag** / Pasang tag kedua membuka dialog: tag yang terbaca reader mana pun yang aktif (IN, OUT, meja) sebagai daftar ringkas (EPC, antena, kekuatan Lemah/Sedang/Kuat + %, kapan; tombol Pakai, yang dipilih jadi "Dipakai" hijau) atau
  reader USB mode keyboard yang mengetik EPC + Enter ke kolomnya. Form tambah kendaraan tidak lagi punya kolom EPC,
  tetapi punya kapasitas.
  Sejak 2026-12-19 tag lewat cloud dulu dan hanya Developer (fitur `tag-rfid` jadi fitur Developer; Pasang tag dan Tag hilang
  tidak tampil untuk Gate Keeper), kecuali di Daftar Baru selama `tablet_register` nyala (Gate Keeper memasang tag di
  langkah Kendaraan) dan di tab Pasang Tag (fitur `daftar-rfid`, migrasi 0033, tanpa saklar); Tag hilang tetap hanya Developer: Daftar/Simpan meminta agen-lokasi mendaftarkan EPC (tanpa TID) ke cloud, tag disimpan di PC
  hanya bila cloud menerima. Cloud tidak tersambung, tag dipakai truk lain, truk sudah punya tag (lepas dulu di Master SPBE di
  cloud; sejak 2026-12-22: sudah 2 tag), truk belum ada di cloud, atau batas 50 per PC per hari: ditolak dengan pesannya, tidak ada yang berubah. Panel
  **Kirim tag lama ke cloud** mengirim sekali tag yang dibuat sebelum itu dan menampilkan hasil per tag. Butuh agen-lokasi PR #22
  dan bpt v0.0.112.
- **Kamera ANPR** (menu Developer > Perangkat, tab Kamera ANPR, fitur `kamera-anpr`): CCTV plat tiap lajur (Hikvision atau Dahua, RTSP; merek dipilih di form, stream 101
  atau 102) diatur di halaman web; satu kamera per lajur, lajur tanpa kamera tetap memakai config. Baca plat memakai foto
  diam ISAPI resolusi penuh (port HTTP 80, login yang sama) untuk kamera yang punya password, cadangan stream RTSP bila foto
  gagal; tampilan langsung dan frame bukti tetap stream. Password
  diteruskan ke edge dan disimpan terenkripsi di sana (ADR 0004), tercatat di audit, tidak pernah ditampilkan lagi. Status
  (tersambung, belum ada password, tidak ada gambar) dan tampilan langsung kamera ada di halaman itu, dengan plat yang terbaca
  di bawahnya (gambar, plat, conf, terdaftar atau tidak, dan daftar sejak tab dibuka; GET /api/v1/anpr/capture, `usePlateReads` sama dengan halaman Plat) untuk menguji kamera. Di atasnya baris status dari GET /api/v1/anpr/scan tiap detik: "Mendeteksi…" (dengan jumlah tulisan atau plat di frame terakhir) atau "Tidak mendeteksi" bila analisis terakhir lebih dari 5 s. Di bawahnya lajur kamera itu dari GET /api/v1/lanes/{lane} tiap detik: lencana "Claude sedang membaca plat…" selama `plate_reading`, lalu plat terakhir yang dibaca lajur dan siapa yang membacanya ("Dibaca Claude" atau "Dibaca lokal", `plate_source` `backup` atau `local`). Tiap plat di daftar itu punya tombol **Bacakan**: platnya dieja di speaker tablet (tidak pernah speaker gate) dengan klip `eja_*` yang sama dan pengelompokan yang sama dengan edge (`apps/web/src/lib/plate-speech.ts`, fixture bersama `edge/tests/fixtures/eja-plat.json`), pada kecepatan tablet dari Setelan Gate, tidak tergantung saklar `voice_plate_spell`; satu plat sekali jalan, tekan lagi untuk berhenti. **Atur area baca**: tarik kotak di tampilan langsung (atau isi kiri, atas, lebar, tinggi dalam %) ke tempat plat muncul saat truk berhenti; hanya bagian itu yang dibaca plat (jam kamera, tulisan badan truk, papan di luarnya tidak), dan makin sempit areanya makin jelas plat kecil terdeteksi, bagian lain digelapkan, edge memakainya dalam ±5 detik; **Baca seluruh gambar** menghapusnya.
- Loop detector dan palang belum terhubung (kecuali modul Modbus TCP, ESP32 WiFi dengan loop, atau relay USB HID untuk palang saja): diganti tombol simulasi di halaman
  Gate. Kamera ANPR bisa diganti
  **upload foto truk**: platnya dibaca seperti frame kamera (foto tidak disimpan).
- Kamera wajah tampil sejak kendaraan datang sampai checklist, dengan hasil cek wajah di atasnya
  (gate keeper juga melihat APD awak). Cek wajah hanya jalan bila PT kendaraan punya awak aktif dengan
  wajah terdaftar (AMT untuk skid tank, driver untuk lainnya; PR #99); kalau tidak, di mode warn langsung dicatat
  "Belum ada awak terdaftar".
- Kamera wajah bawaan = kamera depan tablet gate keeper (driver `tablet`): web mengirim frame JPEG
  640 px ke edge selama layar tampil, untuk Gate dan tab Daftarkan Wajah di AMT. Butuh HTTPS di LAN
  (`https://10.42.0.1:8443` lewat hotspot PC, sertifikat CA dari `http://10.42.0.1:8009`). Hanya RGB tanpa IR, jadi
  anti-spoofing bergantung pada MiniFASNet saja (T-56).

### Alur SOP-OPS-002 (2026-12-17, di balik 5 saklar Setelan Gate, mati bawaan)

- Checklist per kendaraan di tablet (Lolos, Manual + siapa, Menunggu, Gagal, Diizinkan + siapa); semua langkah
  (jawab HOLD, fasilitas siap, BAST skid tank foto atau manual, verifikasi muatan, hitung tabung, Good Issue manual bila
  cloud belum ada) oleh gate keeper yang masuk, tanpa PIN kedua (migrasi 0022: peran hanya Gate Keeper dan Developer);
  bon 80 mm ke printer USB + layar; kendaraan OWNER. Detail: FLOW-GATE.md, Alur SOP. Belum: tahan truk MOR lain, kirim
  field SOP ke cloud (OQ #24-#26). Form BAST terbuka sendiri.

### Gate keluar (lane OUT-1)

- Satu foto CCTV `keluar` per lintasan (`gate_photos`, tidak pernah menahan palang): sejak 2026-12-25 saat truk sampai di loop, paling lambat 6 detik setelah palang dibuka (dulu saat palang dibuka, fotonya gate kosong).
- Kendaraan dikenali dari tag RFID saja, sekitar 2,5 detik (`exit_plate_check` mati, bawaan); tanpa tag dikenal: HOLD `RFID_MISSING` bila plat menunjuk kendaraan (juga di mode warn, bisa diizinkan dengan alasan), selain itu `VEHICLE_UNKNOWN`. Saklar nyala: seperti gate masuk. Lalu dicari kunjungannya (visit `IN_SITE`).
- Skid tank: parameter bongkar awal dan akhir harus sudah diisi; gate keeper boleh mengisi kg
  yang diterima (kosong = sesuai SPA, OQ #14) → **Good Received** dengan selisih terhadap SPA.
- Truk agen: QC sampling harus sudah dicatat; jumlah tabung isi wajib diisi dan harus sama dengan
  LO → **Good Issue**. Beda jumlah jadi HOLD (juga di mode warn): _Hitung ulang_, _Izinkan_ dengan
  alasan, atau _Tolak_. LO tanpa jumlah (qty 0): jumlah tidak diminta dan tidak dibandingkan, selisih kosong (SPEC-EDGE §4.2).
- Belum lengkap / tidak ada catatan masuk → HOLD dengan tombol _Cek ulang_ dan _Buka Proses_.
- Lewat: visit `COMPLETED`, dokumen jadi `CONSUMED` (selesai), palang terbuka (simulasi).

### Proses (/proses/)

- Tabel kendaraan di dalam SPBE dengan status bongkar/QC; _Isi bongkar_ / _Isi QC_ membuka form-nya di modal.
- Skid tank: parameter awal lalu akhir bongkar (level 0-100 %, tekanan 0-50 kg/cm², suhu -20 sampai
  80 °C), masing-masing sekali, dikonfirmasi lewat modal. Di bawah tiap kolom ada catatan rentang; nilai
  di luar rentang (batas sama dengan edge, `LIMIT` di `apps/web/src/server/visits.ts`) membuat kolom merah dan tombol
  Simpan nonaktif.
- Truk agen: sampel tabung (berat, uji bocor), nama wakil agen, tanda tangan di layar (PNG di
  folder data edge, OQ #15).
- Bongkar dan QC tercatat atas nama petugas yang masuk (`user_id`).

### Logbook (/logbook/)

- Satu baris per kunjungan (visit) yang masuk atau keluar di tanggal itu (WIB): plat, perusahaan, dokumen, awak
  ("-" plus "Tanpa awak terdaftar" bila tanpa awak), jam masuk, jam keluar ("-" selama di dalam), durasi (sampai
  sekarang selama di dalam), GR/GI dengan selisih, status (Di dalam, Selesai, Dibatalkan, atau Menunggu lewat
  selama palang terbuka dan loop belum kosong) dan tanda "Izin manual" bila gate keeper mengizinkan HOLD saat
  masuk atau keluar (Abel 2026-12-14). Judulnya "X kunjungan · Y di dalam · Z selesai". Kolom Dokumen hilang bila
  `doc_check` mati, GR/GI bila `exit_check` mati (`apps/web/src/app/logbook/_parts/log-columns.ts`).
- Urutan "Terbaru" (bawaan) atau "Terlama" di samping tanggal, diurutkan server (`GET /api/v1/logbook?order=newest|oldest`,
  menurut jam masuk kunjungan dan jam mulai attempt). Pilihan tanggal dan urutan tidak disimpan di URL.
- Di bawahnya "Tidak jadi masuk atau keluar": attempt yang tidak membuka atau menutup kunjungan (ditolak, mundur,
  masih di gate) dengan jam, plat, lajur, hasil dan HOLD-nya.
- Lalu "Tombol palang manual" (branch feat/palang-darurat, 2026-12-22,
  `apps/web/src/app/logbook/_parts/press-row.tsx`): tiap tekan tombol palang dari Palang Darurat atau Perangkat hari
  itu, jalan atau ditolak, dengan jam, lajur dan kalimatnya (`apps/web/src/app/logbook/_parts/press.ts`), mis.
  "Palang Darurat: naik oleh Budi" atau "Palang dari Perangkat: turun ditolak, masih ada kendaraan" (tekan darurat
  sebelum 2026-12-22 masih menampilkan alasannya). Alasan ditolak: masih ada kendaraan (`LOOP_OCCUPIED`), loop detector tidak terbaca (`LOOP_UNREADABLE`),
  lajur lain masih memakai palang (`PORTAL_BUSY`), palang tidak merespons (`FAULT`). Nilai yang tidak dikenal build
  ini (edge lebih baru) jadi kata umum ("Palang", "digerakkan", "tidak bisa dijalankan"), tidak pernah kode mentah.
  Sumbernya baris `gate_events` BARRIER tanpa attempt (GET /api/v1/logbook → `presses`). Baris BARRIER yang punya
  `source` di dalam Riwayat sebuah attempt dibaca dengan kalimat yang sama (tanpa nama petugas); edge saat ini selalu
  mencatat tekan di luar attempt.
- Foto plat dan wajah di dialog Riwayat, halaman Gate dan Perangkat bisa ditekan untuk dibesarkan (`apps/web/src/components/photo-zoom.tsx`):
  Perbesar / Perkecil sampai 5x, atau tekan bagian foto yang mau dilihat; geser dengan scroll (Abel 2026-12-26).
- _Riwayat_ membuka dialog berisi tahap lewat masuk lalu keluar, dari `gate_events` (cek dokumen, wajah, HOLD,
  keputusan gate keeper beserta alasannya, palang).
- _Hapus_ (hanya Developer, untuk merapikan data uji, 2026-12-24): menghapus satu kunjungan yang sudah selesai atau
  dibatalkan, atau satu attempt tanpa kunjungan, setelah konfirmasi. Soft delete (`deleted_at`): hilang dari Logbook,
  override-nya ikut, dan BPT Auto ikut menyembunyikannya lewat outbox; tercatat di `audit_akses` (VISIT_DELETED,
  PASS_DELETED). Ditolak selama kendaraan masih di dalam (`VISIT_INSIDE`: selesaikan atau batalkan dulu di gate) atau
  masih diproses lajur (`PASS_RUNNING`); attempt yang terputus karena edge restart bisa dihapus begitu lajurnya sudah
  melayani attempt berikutnya.

### Face ID

- Aplikasi dibuka dan masuk langsung ke **Gate** (/mulai: Gate, atau Gate demo selama saklar Gate alat asli mati; Face ID bila role tanpa gate; 2026-12-16).
- Menu **AMT** (`/`, dulu Face ID) dengan tab Daftarkan Wajah (`daftar-wajah`, /?tab=daftar) dan Cek Wajah (fitur `uji-wajah`, /?tab=uji;
  /daftar dialihkan ke sana); tiap tab tampil hanya bagi peran yang memegang fiturnya, tanpa keduanya tab Daftarkan Wajah.
- **Cek Wajah** (tab Cek Wajah, dulu Uji Wajah dan Absen): untuk menguji pengenalan wajah AMT. Kamera besar, tombol _Cek wajah_, hasil 1:N tampil besar di atas kamera (nama,
  kode, peran, perusahaan; skor, liveness dan jumlah frame hanya untuk peran Developer, `showFaceScores`).
- Kamera wajah (Uji Face ID, Gate, Gate (alat asli)): sudut kotak wajah (hijau = siap, kuning = ada yang perlu dibenahi)
  dan petunjuknya digambar tablet dari posisi wajah yang dikirim edge, jadi teksnya tajam di ukuran apa pun. Saat cek
  berjalan garis scan menyapu kamera, lalu hasilnya berkilat sekitar 1 detik: hijau ✓ cocok, merah ✗ tidak.
- Kedua tab AMT memuat kotak "Supaya wajah tidak salah kenal" dengan dua daftar, Lakukan dan Jangan; di Gate satu baris Lakukan dan
  satu baris Jangan di atas kamera wajah sampai AMT cocok (Abel 2026-12-31).
- **Daftarkan Wajah** (tab Daftarkan Wajah): wajah dulu, lalu data crew.
  1. Centang izin biometrik (UU PDP), tekan _Ambil wajah_, lalu awak mengikuti lingkaran panduan ala
     Face ID (wajahnya dicerminkan seperti kamera depan ponsel): cukup melihat lurus ke kamera, 5 foto diambil
     otomatis (lolos quality gate dan liveness, satu wajah saja; toleh kiri dan kanan dihapus 2026-12-30, T-118).
     Foto goyang atau yang beda sendiri diambil ulang otomatis; orang yang berganti sesudah dua foto atau lebih tetap ditolak (T-124).
     Cincin di sekeliling wajah terisi tiap foto. Selama pengambilan berjalan, garis scan hijau
     menyapu lingkaran dan tulisan "Sedang memindai wajah…" tampil di atas petunjuk.
     Sesudah wajah diambil, kamera dan petunjuknya diganti satu baris "Pengambilan wajah selesai" dan kolom nama
     AMT langsung terlihat (2026-12-31); "Ulangi ambil wajah" memunculkan kamera lagi.
  2. Isi nama, peran, perusahaan, tekan _Simpan crew_.
  - Sebelum disimpan, edge hanya memegang embedding wajah di memori (sekali pakai, maks 10 menit).
    Form ditolak: wajah tidak perlu diambil ulang. Dibatalkan: tidak ada yang tersimpan.
- **Kelola crew** (tabel di tab Daftarkan Wajah di AMT): daftar ulang wajah (lewat lingkaran
  panduan yang sama; halaman menggulir ke sana), hapus wajah, cabut/beri izin (cabut =
  wajah dihapus), SIM tidak ditampilkan dan tidak bisa diubah di web sejak 2026-12-16 (edge tetap menahan `LICENSE_EXPIRED` untuk tanggal yang sudah tersimpan),
  hapus crew (soft delete, template wajah dihapus permanen).
- **Kamera wajah = kamera tablet** (`driver: tablet`, bawaan sejak 2026-12-14, ADR 0002): kamera perangkat yang
  membuka halaman (tablet, atau browser laptop di localhost). Tombol _Nyalakan/Matikan kamera_ dan _Ganti
  kamera_ (depan/belakang) di kedua tab AMT, dan Gate saat cek wajah (di sana di pojok gambar
  kamera); pilihannya disimpan per perangkat. Tablet menampilkan videonya sendiri (kamera depan dicerminkan),
  mengirim sekitar 6 frame/detik ke edge, dan menggambar kotak wajah yang dilihat edge. Satu perangkat per lajur:
  perangkat lain mendapat "Kamera lajur ini sedang dipakai perangkat lain". PC SPBE menyajikan HTTPS untuk tablet
  (`https://10.42.0.1:8443/` lewat hotspot PC); tablet yang mencoba laptop dev lewat Wi-Fi perlu flag Chrome (docs/DEVELOPMENT.md).
- Kamera edge (webcam, `driver: webcam`) hanya menyala selama ada yang membaca frame dan mati 5 detik
  sesudahnya; tombolnya mematikannya langsung di edge, untuk semua halaman.
- **Data biometrik:** hanya embedding terenkripsi AES-256-GCM (id crew sebagai AAD), tanpa foto mentah,
  tidak pernah di-log. Pengecualian: satu foto bukti wajah saat cocok (90 hari) dan satu foto per scan wajah yang gagal (7 hari di PC, hanya Developer; dikirim ke BPT Auto dan disimpan 30 hari di sana untuk peran yang diizinkan System Manager).

### Plat (ANPR)

- Kiri: video/kamera langsung tanpa kotak, tombol putar/jeda untuk video uji.
- Kanan: frame saat plat terbaca, plat hasil normalisasi, conf, teks OCR mentah, dan status
  _Terdaftar/Tidak terdaftar_ dari data kendaraan. Gambar berganti setiap kali satu frame membaca
  plat, salah baca juga (alat uji Developer, tanpa voting); frame tanpa plat membiarkan gambar terakhir.
- Bawah: tabel plat terbaca sejak halaman dibuka (jam, plat, conf, teks OCR, data kendaraan). Edge hanya
  menyimpan bacaan terakhir, jadi tabel mulai kosong lagi setiap halaman dimuat.
- Pipeline: detektor teks PP-OCRv4 + recognizer PP-OCRv6 small (onnxruntime) + aturan plat Indonesia.
  Detektor plat khusus (YOLOX) dipakai otomatis begitu edge/models/plate_det.onnx ada.

### Skid tank (/skid-tank/) dan Truk agen (/truk-agen/)

- Dua halaman di menu Lainnya, bawaan dimatikan (migrasi 0038: hanya Developer, bertanda "Nonaktif"), masing-masing satu gambar ala 3D (SVG, tanpa library 3D).
- Skid tank: digambar seperti skid tank di latar halaman (traktor merah, tangki putih bulat di semi-trailer
  tiga gandar), tulisan LPG dan MUDAH TERBAKAR merah, pelat UN 23/1075, tanda gas mudah terbakar 2.
  Isinya terlihat lewat jendela di tengah tangki, naik sesuai liter yang diatur (dan kapasitasnya).
- Truk agen: digambar seperti truk agen di video gate: kabin merah, bak besi merah dengan kerangkeng tinggi,
  spanduk hijau AGEN LPG 3 KG, tanda gas 2, rel pengaman kuning. Tabung 3 kg yang terlihat dari samping
  bertambah sesuai jumlah yang diisi (maks 560, 4 lapis, dimuat dari sisi kabin).
- Belum terhubung ke data: angkanya diisi di halaman itu. Logo dan nama Pertamina tidak digambar.
- Dibuka oleh role yang punya hak Skid tank / Truk agen (sejak migrasi 0022: Gate Keeper).

### Perusahaan

- Daftar transportir dan agen: kode otomatis per jenis (`TRP-001`, `AGT-001`, …), nama, jenis, dan
  jumlah kendaraan, crew serta dokumen aktif miliknya.
- Tambah (nama + jenis; nama tidak boleh sama dengan perusahaan lain) dan ganti nama (kode dan jenis
  tetap). Hapus: soft delete, hanya bila tidak ada lagi kendaraan, crew, atau dokumen aktif miliknya
  (`COMPANY_IN_USE` menyebut jumlah masing-masing);
  kodenya tidak dipakai lagi.

### Kendaraan

- Daftar kendaraan: plat (spasi bebas dan huruf kecil boleh, jadi kapital saat diketik; harus 1-2 huruf,
  1-4 angka tanpa 0 di depan, 0-3 huruf, paling banyak 11 karakter, kalau tidak kolomnya merah dengan
  penjelasan, dan server menolak `BAD_PLATE`; disimpan dalam format plat Indonesia, sama seperti hasil
  ANPR; aturan yang sama di kolom plat manual panel simulasi Gate, `apps/web/src/lib/plate.ts`), jenis (skid tank / truk agen), perusahaan yang cocok dengan jenisnya, dan kapasitas (kg skid tank / tabung truk agen); tag
  dipasang lewat aksi baris Pasang tag (bacaan reader IN, OUT, meja, atau reader USB; hanya Developer, lewat cloud, kecuali di
  Daftar Baru selama `tablet_register` nyala: Gate Keeper memasang tag di langkah Kendaraan; Tag hilang tetap hanya Developer). Setelah Simpan kendaraan, dialog Pasang
  tag untuk kendaraan baru itu langsung terbuka bagi Developer; Nanti saja menutupnya dan kendaraan tetap tersimpan tanpa tag.
- Ganti tag (dialog Pasang tag): tag lama jadi `REVOKED` dan tidak lagi dikenali gate. Hapus kendaraan: soft delete,
  tagnya dicabut; plat dan tag bisa didaftarkan lagi.
- Ubah data: status (diblokir = ditahan di gate, `VEHICLE_BLOCKED`), KIR berlaku sampai (lewat
  tanggalnya = ditahan, `KIR_EXPIRED`), kapasitas (kg untuk skid tank, tabung utuh untuk truk agen).
  Tabel kendaraan menampilkan KIR habis, berlaku, atau belum diisi. Kolom dan isian KIR hanya tampil bila saklar
  KIR (Setelan Gate) nyala.
- Tag hilang: tag aktif jadi `LOST` dan tidak dikenali gate lagi; isi tag baru sesudahnya.
- Kendaraan yang didaftarkan langsung berstatus _Terdaftar_ di halaman Plat saat platnya terbaca.

### Dokumen

- SPA (penerimaan): milik satu skid tank, perusahaannya ikut kendaraan, LPG curah dalam kg.
- LO (penyaluran): milik agen dan berlaku untuk semua trucknya (atau satu truck), tabung 3/5,5/12/50 kg; LO (Skid Tank): milik satu skid tank, LPG curah dalam kg.
- DO, SPP, BPPK: generik. Nomor unik per jenis, masa berlaku dalam tanggal zona waktu SPBE. Sejak 2026-12-16 form
  Tambah dokumen menawarkan LO (Truk Agen, bawaan), LO (Skid Tank) dan SPA (Skid Tank), Catatan opsional (2026-12-25); API masih menerima kelimanya dan dokumen lama tetap tampil.
- Status di daftar: aktif, belum berlaku, kedaluwarsa, dipakai, selesai, dibatalkan. Ubah hanya untuk
  dokumen yang belum dipakai; Batalkan hanya untuk dokumen buatan gate yang belum dipakai, dengan
  alasan (dokumen dari cloud dibatalkan di BPT Auto). Aturannya sama dengan yang dipakai gate.
- Jumlah boleh kosong (disimpan 0, tampil "Tanpa jumlah"); dokumen begitu dari cloud juga diterima.
- Nomor yang diketik dicek ke cloud lewat agen-lokasi (maks 3,5 detik); langsung dianggap offline, disimpan "Belum dicek cloud" tanpa menunggu, bila agen-lokasi yang sudah aktivasi belum lapor ke cloud dalam 150 s, atau 60 s setelah cek yang tidak menemukan cloud (agen mati atau belum aktivasi tetap ditanya, jawabannya langsung gagal) (`quickCek`, `apps/web/src/server/cloud.ts`, 2026-12-18).
- Mengetuk baris membuka modal Detail dokumen (`apps/web/src/app/dokumen/_parts/document-detail.tsx`) dengan tombol Ubah, Riwayat dan Batalkan di dalamnya.
- Hapus (hanya Developer, untuk merapikan data uji, 2026-12-24; menu baris dan Detail): dokumen buatan gate atau dari
  cloud, status apa pun, setelah konfirmasi. Soft delete, hilang dari daftar dan gate, nomornya bisa dipakai lagi, dan
  dikirim ke BPT Auto; tercatat di `audit_akses` (DOCUMENT_DELETED). Ditolak selama ada truk di dalam yang memakainya
  (`DOCUMENT_IN_USE`). Tarikan data berikutnya tidak menghidupkannya, kecuali dokumennya diubah di cloud sesudah
  dihapus (yang terbaru menang).
- Perusahaan, kendaraan dan awak yang dibuat MOR di BPT Auto tetap milik cloud: dihapus di tablet hanya hilang di
  tablet, dan muncul lagi bila cloud mengirimnya lagi (diubah di sana, atau tarik ulang penuh). Hapus di BPT Auto.
- Tombol "Tarik data" di sidebar, di bawah lampu Cloud (2026-12-18; dulu "Tarik sekarang" di halaman Dokumen, `apps/web/src/components/pull-data.tsx`), menarik SPA/LO dan master data (perusahaan, kendaraan, awak, tag RFID) dari cloud lewat agen-lokasi saat itu juga (`POST /api/v1/documents/pull`, cukup Dokumen Lihat, jadi tombolnya hanya tampil bagi yang boleh membuka Dokumen dan selama saklar `doc_check` nyala; agen menjawab `{done, master}`, pesan sukses menyebut dokumen dan hasil master `ok`/`unsupported`/`failed`; 409/429 tampil teks agen). Sesudahnya lampu dibaca ulang ("tarik terakhir"); sidebar dilipat: tinggal ikonnya. Halaman Dokumen tinggal menampilkan "Data dokumen terakhir diperbarui"; daftar dan jamnya dibaca ulang sendiri tiap 5 detik, halaman lain membaca datanya saat dibuka.

### Login petugas

- Semua halaman wajib masuk dengan kode petugas + PIN (4–8 angka); sesi 8 jam. Gate keeper pertama
  (SPV-001, kode lamanya) dibuat dari `SUPERVISOR_PIN` (default `123456`) selama belum ada Gate Keeper aktif.
- Hak akses per role dari tabel `role_permissions` (fitur di `apps/web/src/lib/features.ts`, Lihat = halaman + baca (+ `refresh`: POST yang cuma menarik data, mis. /api/v1/documents/pull, tombol "Tarik data" di sidebar),
  Ubah = juga tulis; API di luar fitur hanya Developer). Gate keeper (sejak migrasi 0022): semua kecuali menu Developer, Dokumen hanya lihat
  (+ buat manual); Gate (alat asli) dan Proses tertutup selama saklarnya mati. Dicek di server pada setiap request; halaman
  terlarang dialihkan ke halaman pertama yang boleh; petugas yang dinonaktifkan langsung tertolak.
- Login: hanya PIN salah yang dihitung, maksimal 5 per kode dan 20 per IP (alamat terakhir `X-Forwarded-For` dari reverse proxy; tanpa proxy batas IP mati) per 1 menit; PIN benar menghapus hitungan kodenya.
- API Petugas (`apps/web/src/server/staff-admin.ts`): tambah petugas (kode boleh diketik: huruf/angka/`-`, 2-20, unik termasuk akun nonaktif, 409 `STAFF_CODE_TAKEN`; kosong: otomatis dari `roles.code_prefix`: GK-NNN, SPV-NNN, DEV-NNN, ...), ganti PIN,
  nonaktifkan (langsung berlaku, juga untuk sesi yang terbuka; tidak bisa akun sendiri), ganti role (`PUT /api/v1/staff/[id]/role`, hanya Developer).
  Sejak 2026-12-18 ganti PIN akun lain dan nonaktifkan juga hanya Developer (403 `DEVELOPER_ONLY`; proxy sudah menolak
  PIN, nonaktif dan role akun lain karena fitur `petugas` hanya mencakup `POST /api/v1/staff`): Gate Keeper yang bisa me-reset PIN Gate
  Keeper lain bisa masuk sebagai dia dan mencatat keputusan SOP atas namanya. PIN sendiri tetap lewat /akun (`PUT /api/v1/auth/pin`).
  Aturan: role yang diberikan tidak boleh punya hak di atas pemberinya (tiap fitur, `EDIT` > `VIEW` > tidak ada,
  `ROLE_NOT_ALLOWED`); hanya Developer yang boleh membuat Developer; Developer aktif terakhir tidak bisa dinonaktifkan atau diganti rolenya (`LAST_DEVELOPER`,
  dikunci agar dua request bersamaan tidak lolos); role yang tidak ada: `ROLE_UNKNOWN`. Akun Developer dan ganti role masuk `audit_akses`.
- Layar Petugas (/petugas): kolom Peran menampilkan nama role; pilihan role diambil dari tabel `roles` (Developer hanya
  muncul untuk Developer; fitur Petugas boleh membaca `GET /api/v1/roles` untuk pilihan ini). Menu baris (Ganti PIN,
  Nonaktifkan, Ganti role) hanya tampil untuk Developer; Gate Keeper melihat daftar dan menambah petugas saja.
- Menu Developer (hanya Developer): Perangkat, Setelan Gate, Uji Gate (lihat "Gate (demo) dan Gate" di atas), Peran & Akses, Aktivasi PC. **Peran & Akses** (/developer/peran-akses, tab Peran dan Hak Akses; alamat
  lama /developer/peran dan /developer/hak-akses dialihkan ke tabnya). Tab **Hak Akses**: tabel fitur × role, tiap sel Tidak ada / Lihat /
  Ubah, dan untuk Dokumen juga centang per aksi (Buat manual, Ubah, Batalkan; tabel `role_actions`), begitu juga Palang Darurat untuk Gate dan Gate Langsung; kolom Developer dan baris Hak Akses, Peran, Cek Tag RFID, Reader RFID, Kamera ANPR, Palang, Setelan Gate, Uji Gate, Aktivasi PC terkunci (ikon gembok); satu tombol "Simpan N perubahan"
  untuk semua perubahan. Tab **Peran**: daftar role (nama, awalan kode, jenis, jumlah akun), tambah role
  (nama, awalan kode, boleh salin izin dari role lain), ubah nama, hapus (hanya role buatan tanpa akun; bila masih dipakai:
  "Role ini masih dipakai N akun. Pindahkan akunnya dulu.").
- **Rekaman** (Developer > Perangkat, tab Rekaman, fitur `kamera-anpr`, hanya Developer): status rekaman kamera plat per kamera (bawaan: klip 30 detik dengan gerakan dan plat terbaca, mode gerakan; layar menulis mode yang sedang jalan dan panjang filenya)
  (Merekam / Tidak merekam / Mati, klip tersimpan terbaru dan ukurannya, ukuran folder; total GB dari maks dan sisa disk, 1 GB = 1.000.000.000 byte seperti batas perekam), dicek tiap 5 s dari edge `GET /api/v1/recording`
  (sengaja bukan `/api/v1/anpr/*`, yang terbuka untuk fitur `plat`: rekaman memuat wajah pengemudi), dan saklar per kamera `PUT /api/v1/anpr-cameras/{id}/recording`
  (kolom `recording` di tabel `anpr_cameras`, migrasi 0027, audit `ANPR_CAMERA_RECORDING`; perekam mengikutinya dalam ~35 s). Unduh belum ada.
- **Cek Kamera Plat** (Developer > Perangkat, tab Cek Kamera Plat, fitur `kamera-anpr`, hanya Developer, 2026-12-25): per truk yang dikenal
  dari tag, plat tag di sebelah bacaan kamera (Cocok, Beda, Tidak terbaca; "Claude" bila Claude yang membaca), ringkasan sehari, pilih tanggal, foto
  lewat "Lihat foto" (GET /api/v1/plate-checks). Di bawahnya daftar Percobaan baca plat: tiap gambar yang dicoba, dibaca model di PC atau
  Claude, teks mentahnya, hasilnya dibanding tag, fotonya (14 hari), dan ringkasan cocok/beda/tidak terbaca per model. Tidak pernah tampil di Logbook atau layar gate.
- **Wajah Gagal** (Developer > Perangkat, tab Wajah Gagal, fitur `kamera-anpr`, hanya Developer, 2026-12-30; belum dicoba di pc-spbe-01):
  foto dan alasan tiap scan wajah yang gagal (daftar wajah, gate, Cek Wajah), filter jenis scan, cari, urut, halaman (GET /api/v1/face-failures).
  Terhapus sendiri dari PC gate setelah 7 hari, tidak pernah ke log. agen-lokasi 1.8.0 mengirimnya ke BPT Auto (menu Wajah Gagal, 30 hari); belum dicoba di pc-spbe-01.
- **Riwayat Putus** (Developer > Perangkat, tab Riwayat Putus, fitur `reader-rfid`, hanya Developer, 2026-12-25; belum dicoba di pc-spbe-01):
  kapan tiap reader RFID, kamera plat, papan relay dan kamera wajah terputus, tersambung lagi, dan berapa lama; filter jenis dan tanggal
  (bawaan 7 hari terakhir), cari, urut, halaman (GET /api/v1/device-outages). Dicatat edge (`edge/spbe_edge/device_history.py`) dari status yang sama dengan
  lampu di menu, jadi reader sim tidak ikut. Putus di bawah 30 detik tidak dicatat, selama PC atau edge mati tidak ada catatan, disimpan
  90 hari, belum dikirim ke cloud.
- **Loop** (Developer > Perangkat, tab Loop, fitur `palang`, hanya Developer, baca saja): loop detector tiap lajur seperti yang dipakai gate
  (Ada kendaraan / Kosong / Tidak terbaca / Tanpa loop, sejak jam berapa), dicek tiap 500 ms (cepatnya ikut edge: langsung bila ESP32 mengirim perubahan, paling lambat 5 s), plus perubahan terakhir sejak tab dibuka (perubahan loop berjam `since` edge, Tidak terbaca dan pulihnya berjam saat tab melihatnya; `apps/web/src/lib/loops.ts`)
  (GET /api/v1/io/loops). Kendaraan di loop tetap diproses gate, jadi uji saat jalur kosong.
- **Palang** (Developer > Perangkat, tab Palang, fitur `palang`, hanya Developer): relay palang tiap lajur dari config edge
  (modul, driver, relay; lajur dua palang "Palang 1: naik 1, turun 2 · Palang 2: naik 3, turun 4"; IN dan OUT yang berbagi portal satu baris "Gate 1 (masuk & keluar)", lajur lain "Palang 1", "Palang 2" menurut urutan config, tanpa kode lajur; status; relay USB "Tersambung" bila papannya tercolok, ESP32 "Tersambung" bila menjawab plus status relay 1-4, IO sim "Simulasi", modul yang tidak menjawab "Tidak tersambung") dan tombol
  Naik/Turun (lajur dua palang: Palang 1 naik/turun, Palang 2 naik/turun, dan Palang 1 & 2 naik/turun sekaligus, `which=both`, Abel 2026-12-21): satu pulse `barrier_pulse_ms`, dicatat di log edge dengan id petugas dan sejak 2026-12-22 juga di `gate_events` (BARRIER, `source` PERANGKAT; tampil di Logbook, "Tombol palang manual") (GET /api/v1/io/barriers,
  POST /api/v1/io/barriers/{lane}/open?which=both|left|right; 404 `NO_LANE`, 409 `NO_RELAY`, 409 `NO_SUCH_BARRIER`, 502 `RELAY_FAILED`).
  Naik dari Perangkat tidak menahan portal bersama, jadi turun otomatis tetap jalan.
  Relay turun (2026-12-16): POST /api/v1/io/barriers/{lane}/close?which=both|left|right mem-pulse `io.close_coils`
  (lajur tanpa `close_coils`: 409 `NO_CLOSE_RELAY`); sejak 2026-12-22 lewat LaneIo.close, jadi ditolak 409
  `LOOP_OCCUPIED` (loop melihat kendaraan), `LOOP_UNREADABLE` (loop tidak terbaca) atau `PORTAL_BUSY` (lajur lain
  portal itu masih memakai palang), dan `NO_LOOP_CONFIRM` di portal dengan lajur tanpa loop sampai dikonfirmasi
  (`confirm_no_loop`). Turun di portal yang salah satu lajurnya tanpa loop meminta konfirmasi kedua di web ("Pastikan
  tidak ada kendaraan di bawah palang") lalu mengirim `confirm_no_loop`; tanpa itu edge menjawab 409 `NO_LOOP_CONFIRM`.
  GET menambah `close_coils`, `emergency {held, since}` dan `holdable`; portal yang ditahan
  Palang Darurat menampilkan baris "Mode darurat aktif".
  Nomor relay (2026-12-19, migrasi 0025): formulir di bawah tabel mengganti relay naik dan turun tiap palang untuk
  seluruh portal lajur itu (IN dan OUT yang berbagi ikut) lewat PUT /api/v1/io/barriers/{lane}/relays `{coils, close_coils}`;
  dicek seperti config (409 `RELAYS_CLASH`, di luar nomor papan 422 `RELAY_OUT_OF_RANGE`), disimpan di tabel
  `barrier_relays` menimpa config.yaml, langsung dipakai, dipakai lagi saat edge start dan oleh `spbe-gate palang`.
  `close_coils` sama dua kali (`[3, 3]`) = satu relay menurunkan kedua palang: tombolnya jadi Palang 1 naik,
  Palang 2 naik, Palang 1 & 2 naik, Palang 1 & 2 turun.
  **Akses ESP32 dari tablet/laptop** (Abel 2026-12-18, di bawah tabel, hanya bila ada relay `esp32_http`): hotspot
  memisahkan kliennya (`ap_isolate=1`), jadi tombol **Buka akses 60 menit** membuat edge mendengar di
  `http://10.42.0.1:8037/` dan meneruskan ke ESP32 (`edge/spbe_edge/devices/esp32_bridge.py`), mati sendiri setelah
  60 menit, lewat **Tutup akses**, atau saat edge restart; **Perpanjang 60 menit** selama terbuka; selama terbuka tampil langkah lengkapnya (sambung ke Wi-Fi hotspot, buka alamat http-nya, alamat ESP32 asli yang tetap diblokir, X-Key dan OTA lewat USB, jam tutup), saat tertutup alamat ESP32 dan alamat yang dipakai setelah dibuka (GET/POST
  /api/v1/io/esp32-access `{on}`; 409 `NO_ESP32`, 502 `ESP32_ACCESS_FAILED` bila hotspot tidak ada atau port terpakai).
  **Lalu lintas ESP32** (Abel 2026-12-19, di bawah Akses ESP32, hanya bila ada relay `esp32_http`): 50 pesan terakhir
  di memori edge, segar tiap 3 detik. PC → ESP32: tiap perintah (`pulse 2 500`, `on 1`) dan balasan ESP32 atau
  error-nya (cek status 5 detik sekali dicatat hanya saat berubah). ESP32 → PC: **Dengarkan 60 menit** membuka kotak
  masuk HTTP di `http://10.42.0.1:8038/` (metode dan path bebas, dijawab `OK`), pesan mentah dicatat dengan alamat
  pengirim dan apakah X-Key cocok; mati sendiri, lewat **Tutup kotak masuk**, atau saat edge restart
  (`edge/spbe_edge/devices/esp32_traffic.py`, GET /api/v1/io/esp32-traffic, POST /api/v1/io/esp32-traffic/inbox `{on}`).
- **Palang Darurat** (branch feat/palang-darurat, 2026-12-22, Gate Keeper dan Developer): aksi `barrier_emergency` di
  fitur Gate / Gate Langsung (migrasi 0031 memberikannya ke GATE_KEEPER). Tombol merah di kepala halaman Gate, tanpa
  alasan (sejak branch feat/palang-darurat-2, 2026-12-22, v0.1.33, tag 2026-12-22, draft belum ditandatangani), enam tombol: Palang 1 Naik | Palang 1
  Turun, Palang 2 Naik | Palang 2 Turun, Palang 1 & 2 Naik | Palang 1 & 2 Turun (satu relay turun bersama: Palang 1
  Naik, Palang 2 Naik, lalu Palang 1 & 2 Naik | Turun), kapan saja tanpa truk di jalur. Naik menahan portal (turun otomatis `LEFT` dilewati)
  hanya di lajur dengan `close_coils` (`holdable`), sampai Turun darurat menurunkan semua palang portal, "Selesai
  darurat", atau edge restart (palang yang naik tetap naik sampai ada Turun); Turun lewat LaneIo.close, jadi ditolak
  409 `LOOP_OCCUPIED` / `LOOP_UNREADABLE` / `PORTAL_BUSY` / `NO_LOOP_CONFIRM` dengan pesan; tanpa petugas 422
  `NO_STAFF`. Satu gerakan per portal (kunci asyncio bersama, LaneIo.portal_lock). POST
  /api/v1/io/barriers/{lane}/emergency; tiap tekan, juga dari Perangkat, menulis `gate_events` BARRIER. Ke cloud
  lewat kejadian gate (`BARRIER` di `site_events`, saklar `event_log`). Di web: Turun di portal yang salah satu lajurnya tanpa loop meminta
  konfirmasi kedua lalu mengirim `confirm_no_loop`; lajur tanpa relay turun (`holdable` false) menampilkan "Palang ini
  menutup sendiri, mode darurat tidak bisa menahannya." dan Naik-nya tidak menahan. Proxy dan forwarder /api menolak
  segmen path yang memindahkan path (404, lihat `docs/DEVELOPMENT.md`). Tiap tekan, jalan atau ditolak, tampil di
  Logbook, tabel "Tombol palang manual".
- **Palang naik lagi saat menurunkan** (branch feat/palang-darurat-2, 2026-12-22, v0.1.33, tag 2026-12-22, draft belum ditandatangani, belum diuji di
  alat): selama `timeouts.barrier_reverse_s` (bawaan 6 s) setelah pulse turun lewat LaneIo.close (otomatis `LEFT`,
  Perangkat, darurat), loop portal dibaca mentah tiap 20 ms; terisi langsung mem-pulse naik palang yang baru turun,
  alert `BARRIER_REVERSED` (critical) dan baris `gate_events` BARRIER basis `REVERSE`. Lajur tanpa loop: tidak ada (SPEC-EDGE §3.4). Sejak 2026-12-30 juga jalan bila jawaban relay atas
  perintah turun hilang (branch fix/barrier-watch-on-lost-answer, belum diuji di alat, T-119).
- **Loop di ESP32, gate bersama** (branch feat/esp32-loop-gate, 2026-12-20, belum diuji di alat): modul `esp32_http` dengan
  `loops: n` membaca loop lewat `GET /loop` (dibaca ulang tepat sebelum palang turun; makin jarang saat ESP32 mati) dan
  menerima kiriman ESP32 di `http://10.42.0.1:8039/api/devices/loop` (hotspot saja, X-Key; `edge/spbe_edge/devices/esp32_loop.py`). IN dan OUT
  satu gate memakai loop yang sama; RFID: satu truk per gate, jeda 60 detik setelah truk lewat.
- **Palang naik dan turun, dua portal bersama** (relay ESP32 Vicki, 2026-12-16): gate punya dua portal (Palang 1,
  Palang 2; bukan kiri/kanan, karena kiri truk masuk = kanan truk keluar) untuk lajur IN dan OUT; relay 1 naik palang 1, 2 turun palang 1, 3 naik palang 2, 4 turun palang 2 (`barrier_coils: [1, 3]`,
  `close_coils: [2, 4]`, sama persis di kedua lajur; relay lain yang dipakai dua lajur tetap ditolak config). Kendaraan
  yang dibukakan palang lalu lewat (tablet) menurunkan palang (barrier/cmd `close`, reason `LEFT`; dilewati selama Palang Darurat menahan portal); lajur tanpa loop
  tidak lagi menolak `close` dengan `IO_UNREACHABLE`. `io_check --close LAJUR [--which 1|2|keduanya]` (`kiri`/`kanan` tetap diterima; sejak 2026-12-22 membaca loop semua lajur portal dulu dan menolak bila terisi, tidak terbaca atau tanpa loop, kecuali `--force`).
- **Palang per jenis kendaraan** (Developer > Setelan Gate, Abel 2026-12-16): lajur boleh punya dua palang
  berdampingan (`io.barrier_coils: [palang 1, palang 2]` di config edge). Per jenis kendaraan (Skid Tank, Truk Agen) dipilih
  Dua-duanya / Palang 1 saja / Palang 2 saja (tabel `barrier_rules`, migrasi 0014, API GET/PUT /api/v1/barrier-rules, audit
  `BARRIER_RULES`). Belum diatur, jenis tidak dikenal atau aturan gagal dibaca: keduanya dibuka. Lajur satu palang
  selalu membuka palangnya.
- **Setelan Gate** (/developer/setelan-gate, hanya Developer): sembilan saklar yang bisa disimpan, "Cek dokumen SPA / LO" (`doc_check`),
  "Cek muatan di checklist" (`cargo_check`), "Cek keluar (bongkar, QC, jumlah)" (`exit_check`), "Cek masa berlaku
  KIR" (`kir_check`), "Blokir tukar tag RFID" (`tag_check`, tag milik kendaraan lain ditahan walau mode warn), "Cek plat
  di gate keluar" (`exit_plate_check`, migrasi 0018; mati: gate keluar cukup RFID, tanpa tag ditahan `RFID_MISSING`), "Alat gate
  sudah terpasang" (`live_gate`, menampilkan menu Gate (alat asli) dan menutup Gate demo untuk selain Developer), "Plat dari RFID" (`plate_from_rfid`, migrasi 0028, nyala sejak 0036;
  mati: kamera ditunggu sampai `identify_s`, lalu plat tag dipakai seolah terbaca, tanpa tanda; nyala: tag
  memutuskan setelah sekitar 2,5 detik, kamera plat diabaikan, tablet menampilkan plat tag biasa), "Catat semua kejadian gate" (`event_log`,
  migrasi 0039; perekam `edge/spbe_edge/events.py` mengisi `site_events`, `edge/spbe_edge/event_photos.py` foto CCTV-nya, `edge/spbe_edge/event_evidence.py` plat dan fotonya dari rekaman mode `terus`, berhenti selama ada lintasan terbuka (beban diukur 2026-12-30, belum di PC lokasi); web menulis siapa login, salah PIN, keluar, dan mengubah apa di tablet (`apps/web/src/server/staff-events.ts`); pengirimnya agen-lokasi), mati
  bawaan kecuali tukar tag (nyala, migrasi 0009) dan Plat dari RFID (nyala, migrasi 0036); plus satu saklar cloud "Daftar dari tablet" (`tablet_register`, diatur
  di cloud, tampil hanya-baca); API
  GET/PUT /api/v1/gate-settings; perubahan masuk `audit_akses` (`GATE_SETTINGS`) dan berlaku untuk kendaraan berikutnya
  (lajur kosong ikut dalam 5 detik). Saklar yang mati juga menyembunyikan kolomnya: Dokumen di Logbook dan Perusahaan,
  GR/GI di Logbook, KIR di Kendaraan. **Halaman** (2026-12-15, tab di Setelan Gate sejak 2026-12-25; migrasi 0012 `disabled_features`, GET/PUT
  /api/v1/page-settings, audit `PAGE_SETTINGS`): satu saklar per fitur non-Developer (halaman gabungan: satu per tab); halaman yang dimatikan ditolak untuk
  semua role kecuali Developer, juga lewat URL dan API-nya (API yang dipakai halaman lain yang masih aktif tetap jalan).
  Dokumen, Proses, Gate (alat asli) dan Daftar Baru terkunci di situ: ikut saklar `doc_check` / `exit_check` / `live_gate` / `tablet_register`, yang
  kini juga menutup URL dan API-nya, untuk Developer juga (sejak 2026-12-16: menu hilang, URL dialihkan ke halaman pertama yang boleh).
  Gate (demo) terkunci mati selama `live_gate` nyala. Cek Wajah tidak bisa dimatikan (tidak ada di daftar): halamannya `/`, yang selalu terbuka. Halaman yang dimatikan di tab Halaman tetap
  terlihat oleh Developer di menu dengan tanda "Nonaktif".
- **Aktivasi PC** (/developer/aktivasi-pc, hanya Developer; kartu **Pembaruan aplikasi** di bawahnya: versi terpasang dan tujuan dari cloud, langkah/hasil/keterangan pembaru, tombol **Cek pembaruan** yang meminta PC menanyakan cloud sekarang, sekali per 2 menit; selama pembaruan semua layar memasang banner "Sedang pembaruan, tunggu sebentar" dan memuat ulang sendiri saat diam begitu versi berganti; deploy/pc-spbe/README.md "Update from the cloud"): status agen-lokasi di PC ini (Belum diaktivasi / "Aktif sebagai
  PL-00012", server, jenis, sertifikat sampai, lapor terakhir, antrian, alarm; diperbarui tiap 10 detik) lewat
  `GET /api/v1/pc/status`. Selagi belum aktif ada kolom Kode aktivasi (huruf besar/kecil, dengan atau tanpa tanda hubung;
  dirapikan jadi `XXXX-XXXX-XXXX`, 12 huruf/angka, sama dengan kode yang dibuat halaman Bengkel di bpt), tombol **Foto QR** (kamera
  tablet lewat `<input type="file" capture>`, QR dibaca di browser dengan `jsqr` dari salinan foto ≤ 1280 px; isi QR bisa kode
  polos atau tautan `?kode=`) dan tombol **Aktivasi** (`POST /api/v1/pc/activation`). QR gagal: "QR tidak terbaca. Coba foto
  lebih dekat atau ketik kodenya." Pesan gagal memakai teks agen; "Ditolak. ID ..." ditambah "Berikan ID ini ke Tim Perta Solusi Energi."
  Agen mati: "Agen lokasi tidak berjalan di PC ini. Hubungi Tim Perta Solusi Energi." Tes e2e memakai agen palsu (`e2e/fake-agent.ts`) yang juga menggantikan layanan proses edge untuk semua spec (cek plat, kartu pembaruan, rute palang Palang Darurat; jalur lain 502 `PROCESS_DOWN`); cek nomor dokumen ke cloud tetap dijawab "online, nomor bebas" juga saat aktivasi-pc mematikan agen palsu.
- Developer pertama saat setup: `make developer` (`apps/web/tools/developer-pertama.mjs`) menanyakan Nama, PIN, Ulangi PIN
  (tersembunyi, 4-8 angka, hanya dari terminal) lalu membuat `DEV-001` (atau kode berikutnya) dan mencatat `DEVELOPER_CREATED`
  di `audit_akses` (`by` kosong, `via: setup`). Bila sudah ada Developer aktif: "Developer sudah ada. Tambah Developer berikutnya
  dari halaman Petugas." Dua proses bersamaan tidak bisa sama-sama membuat Developer pertama (tabel `users` dikunci).

### Akun dan tampilan

- Akun (/akun/, dibuka dari nama petugas di header): profil (kode, nama, peran), tampilan, dan ganti PIN
  sendiri (PIN lama dicek, PIN baru dua kali; 5 percobaan per 1 menit).
- Isian PIN (masuk, Akun, Tambah petugas dengan Ulangi PIN, Ganti PIN petugas) punya tombol mata Lihat/Sembunyikan
  PIN (`apps/web/src/components/pin-input.tsx`, Abel 2026-12-16).
- Dipasang sebagai aplikasi (PWA) di tablet: layar penuh, splash PERTA PAS sekitar 3 detik saat dibuka, dengan "Versi <APP_VERSION>" kecil di tengah bawah (tidak muncul lagi tiap pindah halaman), latar
  tidak ikut tergulir (`apps/web/src/app/manifest.ts`, `apps/web/src/components/splash.tsx`).
- Mode terang dan gelap: tombol matahari/bulan di header, atau Ikuti sistem / Terang / Gelap di Akun.
  Pilihan disimpan per perangkat (cookie `theme`), jadi halaman langsung tampil dalam mode itu; latar
  skid tank diredupkan di mode gelap.
- Tablet gate (Galaxy Tab A11), utamanya portrait (viewport CSS sekitar 533 x 837): menu samping jadi laci yang
  dibuka tombol hamburger di header (lebar 1100 px ke bawah, potret maupun landscape), menu akun (petugas, Keluar)
  di kaki laci, header satu baris ringkas yang menempel di atas (judul, titik merah dan teks "Perangkat terputus" hanya bila ada alat mati, di ponsel ≤ 600 px hanya titik; jam). Gate menaruh checklist dulu dan kamera wajah
  paling atas saat cek wajah, baris tabel jadi kartu. Landscape (sekitar 1005 x 600 sampai 893 x 533) tetap jalan.
  Tombol di layar sentuh minimal 44 px. Dicek `e2e/tablet.spec.ts` (docs/DEVELOPMENT.md, Target tablet).

### Edge & web

- Alamat /api/v1 di web app dijawab juga di balik HTTPS PC (2026-12-26): v0.1.43 sampai v0.1.46 menjawab 500, jadi
  tablet tidak bisa login; perbaikannya di `apps/web/next.config.ts`, belum dicek di tablet asli.
- Edge: FastAPI proses (kamera, ANPR, wajah dan crew, lajur gate) + SQLAlchemy async + Postgres lokal
  (pgserver). `tools/dev.py` menyiapkan DB, migrasi, seed, lalu menjalankan service proses.
- Foto CCTV gate (`edge/spbe_edge/foto_gate.py`, migrasi 0026, config `cctv.*`): satu frame per lintasan (masuk: palang dibuka; keluar: truk di loop, paling lambat 6 detik; WebP,
  paling besar 960 px, q70) di `gate_photos` sampai agen-lokasi meng-ack-nya lewat GET /v1/outbox/photos; kamera mati
  atau lambat tidak pernah menahan palang.
- Lajur gate berjalan di atas bus in-process: satu controller per lajur; cek wajah dan baca plat adalah service yang
  menjawab lewat bus; timeout memakai jam edge, tidak menunggu halaman polling. Device lajur masih disimulasikan dari halaman Gate.
- Web (`apps/web`): Next.js; data perusahaan, kendaraan, dokumen, Proses dan logbook lewat route handler
  dengan SQL langsung ke Postgres edge (`apps/web/src/server`), sisa /api diteruskan ke FastAPI. Tampilan mengikuti AutoGrade, font ikut
  di-bundle sehingga jalan tanpa internet.
- Kerangka halaman: menu samping per kelompok (Gate, Data, Lainnya, Developer); tiap kelompok bisa dilipat (diingat lewat localStorage `nav-groups-closed`) dan menu bisa
  diciutkan jadi ikon (diingat per perangkat lewat cookie `sidebar`). Lampu status alat ada di puncak menu/laci: satu baris "Semua alat tersambung" selama semua hijau (diketuk: daftarnya), dan begitu satu merah semuanya tampil. Tombol mode gelap/terang di header hanya di desktop (di tablet lewat Akun). Tablet rebah tanpa gambar latar.
  Database, RFID, Kamera plat dan Cloud selalu tampil (Abel 2026-12-16; RFID dan Kamera plat merah "simulasi" bila belum ada alat asli, Cloud merah "Belum aktivasi" sebelum aktivasi), Palang & loop hanya bila ada modul selain sim (modbus_tcp, usb_hid, esp32_http), tanpa lampu kamera wajah (Cloud merah "terputus" bila agen-lokasi mati atau belum lapor ke cloud dalam 150 s (`cloud_online`, ditambah web di `apps/web/src/app/api/health/route.ts`), atau merah "N data belum terkirim" bila data tertua yang belum diambil agen-lokasi sudah 5 menit, dari `outbox`). Lampu yang merah menampilkan kapan terakhir tersambung ("12 dtk lalu", "belum pernah"; lampu hijau tanpa waktu; jam PC lewat `last_ok`, `cloud_sync` dan `checked_at` di health, SPEC-EDGE §7) dan bisa diketuk untuk jam lengkap per alat, atau untuk Cloud lapor terakhir, tarik SPA/LO, tarik data master dan data belum terkirim. Header menempel saat scroll (juga di tablet) dengan titik merah dan teks "Perangkat terputus" bila ada alat mati (Cloud ikut; di ≤ 600 px hanya titik) dan jam WIB dengan tanggal kecil di atasnya (mis. "Rab, 16 Des 2026"; kartu terang di mode terang, plat gelap di mode gelap, Abel 2026-12-19). Judul halaman di header (`.topbar h1`) selalu huruf kapital di semua halaman. Tiap lampu berupa dua baris: titik di tengah, nama (dan jam bila merah) di baris 1, teks keadaan kecil di baris 2. Versi aplikasi (`APP_VERSION`) di bawah Keluar (di desktop menempel di dasar sidebar) dan di splash; tombol kembali ke atas muncul setelah satu layar digulir. Di layar 1100 px ke bawah menu jadi laci hamburger. Link menu memakai navigasi klien Next, tanpa muat ulang penuh.
- Latar halaman: skid tank LPG (traktor merah, tangki putih bertanda Pertamina dan tulisan PERTAMINA di semi-trailer tiga gandar) di
  depan tangki timbun, di tengah bawah area konten (SVG buatan sendiri, ikut di-bundle, jalan offline); panel
  di atasnya semi-transparan seperti kaca dan padat lagi bila sistem meminta transparansi dikurangi.
- Daftar data di semua halaman berupa tabel ringkas (baris sekitar 60 px, aksi per baris di balik tombol ⋯; klik di mana saja pada baris logbook, kendaraan, kamera ANPR, reader RFID, perusahaan dan dokumen membuka detailnya, `apps/web/src/lib/row-open.ts`; klik perusahaan membuka modal berisi kendaraan dan crew-nya; daftar dokumen cuma Jenis, Nomor, Perusahaan, Kendaraan, Jumlah, Status, klik membuka detail semua kolom dengan Riwayat, Batalkan, Ubah; baris yang ditekan berwarna sesaat, tanpa sorotan yang tertinggal di layar sentuh)
  dengan kotak cari, urut per kolom (klik judulnya), halaman, dan pilihan 10/25/50 baris per halaman;
  di ponsel tabel bergulir di dalam panelnya. Form tambah dan
  ubah (data master, Proses) terbuka sebagai modal, pesan gagal simpan tampil di modal pesan sendiri di atas form (`Notice`, tertutup lewat Tutup), pesan sukses menutup sendiri setelah 3 detik. Modal
  form tertutup lewat Batal, tombol X atau Esc saja, klik di luar tidak membuang isian. Semua modal punya kepala yang sama (judul, baris kecil, tombol X; `DialogHead`/`InfoDialog` di `apps/web/src/components/dialog.tsx`), isi panjang bergulir di dalam modal, daftar kosong tampil sebagai kotak ikon + teks redup (`DialogEmpty`), satu tombol sendirian tidak melebar penuh. Tombol modal satu baris
  dibagi rata: Batal merah di kiri, Simpan di kanan (`FormDialog` memegang keduanya); di modal konfirmasi
  yang aksinya merah (hapus, tolak), Batal tetap polos. Semua dropdown memakai panah sendiri yang berjarak
  dari tepi kanan.
  Kepala dan tombol modal menempel, isi yang bergulir memudar di bawahnya tanpa garis; modal pesan gagal berbingkai
  merah. Isian tanggal dan tanggal-jam punya tombol Sekarang. Menu samping terbuka mengunci gulir halaman di
  belakangnya, dan tidak ada halaman yang bisa digeser ke samping.

## Angka terukur (laptop dev, CPU)

| Ukuran                                                                       | Hasil                                                    |
| ---------------------------------------------------------------------------- | -------------------------------------------------------- |
| Analisis 1 frame wajah (deteksi, kualitas, liveness, embedding, banding 1:N) | 24 ms                                                    |
| Cek wajah sampai cocok (wajah jelas, laptop tidak sibuk)                     | 0,22–0,32 s (7 frame, diukur sebelum cocok awal 3 frame) |
| Cek wajah saat laptop sibuk program lain                                     | 1,0–1,5 s                                                |
| Webcam menyala dari mati                                                     | 0,85–1,5 s                                               |
| Daftar wajah, 5 foto lurus                                                   | ±2,4 s                                                   |
| Baca plat (`POST /api/v1/anpr/read`, voting 5 frame)                         | ±1,1–1,3 s                                               |
| Uji plat di video uji (68 jendela voting)                                    | 24 plat lengkap benar, 41 tanpa plat terlihat, 3 lainnya |
| CPU edge tanpa halaman terbuka                                               | ±0% (webcam mati)                                        |
| CPU edge dengan halaman Uji Face ID/Daftar terbuka                           | ±2,6–3,2 core                                            |
| CPU edge dengan halaman Plat terbuka (video jalan)                           | ±3,2 core                                                |

Akurasi wajah dan plat belum diukur dengan data berlabel dari gate asli.

## Tes

| Bagian  | Isi                                                                                                                | Status                                                                                      |
| ------- | ------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------- |
| edge    | ruff, mypy `--strict`, pytest (889 test)                                                                           | hijau                                                                                       |
| web     | eslint, tsc, `make test` (466 test), `make test-web-db` (147 test), `next build`, `make e2e` (59 test, 2026-12-17) | hijau, kecuali 1 test ssrf rebind di `make test` (lama) dan 5 test logger di Windows (T-30) |
| central | baru scaffold M0                                                                                                   | —                                                                                           |

## Cara menjalankan (tanpa Docker)

```bash
make setup     # sekali: dependency web (pnpm), edge (uv) dan model ONNX
make up        # nyala di background; halaman: http://localhost:8010/, proses edge: port 8011
make status    # apa yang sedang jalan; make logs: ikuti log
make down      # matikan web, edge dan Postgres lokal (data di .devdata tetap)
make reset     # down lalu hapus .devdata (DB lokal diisi ulang data contoh saat up berikutnya)
```

- Untuk ngoding: `make dev` (di depan, Ctrl+C), lalu `make down` untuk mematikan Postgres lokal.
- Login pertama: seed tidak punya petugas, jadi masuk sebagai SPV-001 dengan PIN `123456` (default
  `SUPERVISOR_PIN`; isi env untuk PIN lain, kosongkan untuk mematikan jalan pintas ini).
- `make models` juga mengekspor MiniFASNet lewat `torch` (unduhan besar, Python 3.11 via uv); tanpa
  edge/models/minifasnet_fused.onnx edge gagal start.

- Buka halaman lewat `localhost`, bukan 127.0.0.1 (lihat trap di CLAUDE.md). Port 8000 dipakai
  aplikasi lain di laptop dev, jadi web memakai 8010.
- Video uji ANPR (video/anpr/mobilspbejalan.mp4) dan ui-ref/ hanya ada lokal, tidak di git.
- Laptop Windows: `make`, `uv` dan `pnpm` belum ada di PATH (T-4): jalankan perintah target-nya
  langsung, lihat skill `new-worktree`.

## Keputusan yang sudah diambil

- API proses edge dan API pusat: FastAPI (Python); data web: route handler Next.js + pg.
- Tanpa MQTT: event bus in-process (asyncio).
- Dev: Postgres lokal via pgserver, tanpa Docker.
- Demo: webcam laptop = kamera wajah, video `mobilspbejalan` = kamera ANPR.
- RFID ditunda dulu; fokus wajah dan plat.
- Gate fokus ke siapa lewat dan kapan (Mas Samuel, 2026-12-07): dokumen, muatan, cek keluar dan KIR di balik saklar
  Setelan Gate, mati bawaan; kodenya tidak dihapus.
- Daftar wajah: izin dicentang sebelum wajah diambil (UU PDP), nama dan data lain sesudahnya.
- Lisensi: tanpa `ultralytics` dan model pretrained `insightface` di produksi.
