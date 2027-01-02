# Alur Gate SPBE (inti)

Gate fokus ke satu pertanyaan: kendaraan dan AMT-nya ini sah, boleh lewat? Jam masuk dan jam keluar
tercatat di logbook. Detail teknis (state, timer, kode HOLD): `docs/SPEC-EDGE.md` §3.4 dan §4.
Diagram ada di `docs/img/*.drawio.svg` dan bisa diedit langsung di draw.io (app.diagrams.net atau ekstensi VS
Code Draw.io Integration).

## Palang ganda (Developer > Setelan Gate)

Lajur boleh punya dua palang berdampingan, Palang 1 dan Palang 2 (bukan kiri/kanan: kiri truk masuk adalah kanan truk keluar; tersimpan `left`, `right`). Saat kendaraan lolos, palang yang dibuka mengikuti
jenisnya: Skid Tank dan Truk Agen masing-masing Dua-duanya / Palang 1 saja / Palang 2 saja. Belum diatur atau jenis tidak
dikenal: keduanya.

Di lapangan (relay ESP32 Vicki) gate punya dua portal palang, Palang 1 dan Palang 2, yang dipakai bersama lajur IN dan
OUT. Tiap palang punya relay naik dan relay turun: relay 1 naik palang 1, 2 turun palang 1, 3 naik palang 2, 4 turun palang 2
(`barrier_coils: [1, 3]`, `close_coils: [2, 4]`, sama persis di kedua lajur). Nomor relay bisa diubah dari tab
Palang; satu relay turun boleh dipakai kedua palang (`close_coils: [3, 3]`), jadi menurunkan satu palang menurunkan
keduanya, dan aturan di bawah (tunggu lajur sebelah selesai) tetap berlaku. Setelah kendaraan yang dibukakan
palang lewat, palang diturunkan lagi: loop di bawah palang terisi minimal `timeouts.passing_min_s` (bawaan 3 s, Abel
2027-01-02) lalu kosong. Lebih singkat dari itu (orang, motor): palang tetap naik, lintasan tetap terbuka, dan tablet
menampilkan tombol Selesai. Tanpa loop yang terbaca gate keeper menekan Selesai. Kendaraan yang mundur sebelum palang dibuka tidak
menurunkan palang, supaya truk di lajur sebelah tidak kejatuhan palang. Selama lajur sebelah masih membuka palang itu (truknya
belum lewat) atau loop-nya terisi, palang juga tidak diturunkan: lajur yang terakhir selesai yang menurunkannya
(alert `BARRIER_CLOSE_BLOCKED`).

## Saklar (Developer > Setelan Gate)

Pemeriksaan di luar gate tetap ada di kode, masing-masing di balik saklar. Saklar mati berarti alurnya fokus
gate. Lima saklar mati bawaan sejak migrasi 0006 (Mas Samuel, 2026-12-07). Blokir tukar tag RFID (0007) nyala bawaan sejak migrasi 0009 (Abel, 2026-12-14). Cek plat di gate keluar (`exit_plate_check`, migrasi 0018) mati bawaan (Abel, 2026-12-17).

| Saklar                    | Nyala                                                                                                                                                                                                      | Mati (sekarang)                                                          |
| ------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| Cek dokumen SPA / LO      | Masuk memeriksa nomor SPA / LO yang diketik gate keeper atau dipilih dari daftar dokumen terbuka milik truk (Pakai), harus cocok (`DOC_*`); nomor boleh kosong (lanjut tanpa dokumen); menu Dokumen tampil | Tanpa dokumen; halaman Dokumen ditutup                                   |
| Cek muatan (checklist)    | Checklist juga menanyakan segel (skid tank) atau jumlah tabung sesuai LO (LO tanpa jumlah: tidak ditanya)                                                                                                  | Checklist hanya APD                                                      |
| Cek keluar                | Keluar menunggu data bongkar / QC dan jumlah GR/GI; menu Proses tampil                                                                                                                                     | Keluar langsung, hanya jam keluar dicatat; halaman Proses ditutup        |
| Cek masa berlaku KIR      | KIR lewat tanggal jadi HOLD (bisa diizinkan); KIR tampil di Kendaraan                                                                                                                                      | KIR tidak dicek dan disembunyikan                                        |
| Blokir tukar tag RFID     | (sekarang) Plat dan RFID beda kendaraan (`PLATE_RFID_MISMATCH`) jadi HOLD, juga di mode warn                                                                                                               | Di mode warn hanya dicatat, tidak berhenti                               |
| Cek plat di gate keluar   | Keluar membaca RFID + plat, keduanya harus menunjuk kendaraan yang sama                                                                                                                                    | Keluar cukup RFID, langsung (plat tidak ditunggu dan tidak dibandingkan) |
| Alat gate terpasang       | Menu Gate (alat asli) (tanpa simulasi) tampil                                                                                                                                                              | Halaman Gate (alat asli) ditutup (demo)                                  |
| Plat dari RFID            | (sekarang, sejak 0036) Di gate masuk tag yang dikenal memutuskan, kamera plat diabaikan                                                                                                                    | Kamera ditunggu, tag dan plat harus cocok                                |
| Catat semua kejadian gate | Tag, plat, loop, palang dan kendaraan yang lewat dicatat dan dikirim ke BPT Auto; palang bekerja sama                                                                                                      | (sekarang, bawaan) Tidak dicatat                                         |

Perubahan saklar berlaku untuk kendaraan berikutnya yang tiba di gate; lajur yang kosong ikut dalam 5 detik, jadi langkah di tablet langsung berubah. Data lama tidak dihapus.

Halaman yang ditutup saklar (Dokumen, Proses, Gate (alat asli)) hilang dari menu dan tertutup lewat URL dan API-nya untuk semua role (sejak 2026-12-15), Developer juga (sejak 2026-12-16): Proses dengan form bongkar dan QC tidak dipakai selama cek keluar mati, kodenya tetap ada. Halaman lain bisa dimatikan sendiri di tab Halaman pada Developer > Setelan Gate; yang itu tetap terlihat oleh Developer dengan tanda "Nonaktif". Gate demo kebalikannya: tertutup untuk selain Developer selama "Alat gate sudah terpasang" nyala.

## Suara gate

Gate keeper mendengar hasil tiap langkah tanpa melihat layar: RFID dan plat (valid / tidak valid / tidak
terbaca), dokumen (valid / tidak valid), wajah (valid / tidak terdaftar / tidak cocok: wajah kru terdaftar yang bukan kru
truk ini, dengan `crew_check` nyala), APD lengkap (begitu gate keeper mencentang
kotak APD di checklist, `POST /lanes/{id}/ppe`; tablet lama yang tidak mengirimnya: saat checklist disimpan dengan APD
benar; hapus centang tidak bersuara), fasilitas bongkar siap (skid tank dengan cek fasilitas hidup: begitu gate keeper
menandainya siap selama kendaraan belum sampai palang, atau saat checklist lolos bila fasilitas sudah siap sebelum truk
datang; didengar sebelum palang terbuka), palang terbuka dan tertutup. Edge yang
menentukan klipnya (SPEC-EDGE §4.5), satu kali per lintasan; tidak ada yang terulang sendiri, hanya klip gagal
yang boleh terdengar lagi setelah gate keeper sendiri mencoba ulang (ketik ulang nomor, Scan ulang Face ID, ketik plat,
Baca plat lagi).
Klip kata dipangkas jadi ~0,05 detik hening sebelum dan ~0,15 detik sesudah ucapan (2026-12-17; sebelumnya ~0,25 dan ~1
detik), jadi APD lengkap, fasilitas bongkar siap dan gerbang terbuka terdengar begitu kejadiannya, tidak tertahan klip sebelumnya.
Edge restart terdeteksi tablet lewat `voice_epoch` (id per proses edge), jadi suara tetap jalan sesudahnya. Langkah yang lolos hanya dengan flag (mode warn)
tidak pernah disuarakan "valid", dan izinkan dari HOLD tidak bersuara. Tiap langkah punya saklar suara sendiri
di Setelan Gate (nyala bawaan; APD lengkap `voice_apd` dan fasilitas siap `voice_facility` sejak migrasi 0017). Keluaran suara: tablet (bawaan), speaker di mini PC (gate), atau keduanya. Lajur
keluar hanya menyuarakan RFID, plat dan palang; plat hanya bila Cek plat di gate keluar nyala.

Bacakan plat nomor (gate masuk) (`voice_plate_spell`, migrasi 0021, mati bawaan; Abel 2026-12-17): begitu kamera
pertama kali membaca plat truk di gate masuk, speaker mengejanya huruf demi huruf ("B 9123 KXA": be, sembilan, satu,
dua, tiga, ka, eks, a, dengan jeda pendek antar kelompok), lalu baru suara RFID dan plat (tidak dieja selama "Plat dari RFID" nyala). Sekali per truk: bacaan
yang lebih baik sesudahnya tidak dieja lagi; plat yang diketik gate keeper tidak dieja; gate keluar tidak pernah.
Plat yang terbaca tapi tidak ada di daftar kendaraan berbunyi "Plat tidak terdaftar", bukan "Plat tidak terbaca".

## Mode gate per lajur: Otomatis / Manual (halaman Gate)

Reader RFID sangat peka: tag truk yang cuma lewat di dekat antena ikut terbaca dan memulai lintasan (Abel 2026-12-23).
Di kepala panel lajur ada pilihan **Otomatis** / **Manual** (Gate Keeper dan Developer; tersimpan di PC, tabel
`lane_modes`, migrasi 0037; bawaan Otomatis, jadi lokasi lama tidak berubah). Otomatis: seperti di bawah. Manual: di
lajur yang kosong, tag RFID dan loop tidak memulai lintasan. Gate keeper menekan **Mulai scan**: selama 15 detik
(hitung mundur di tombol, bisa dibatalkan) tag berikutnya (atau loop) memulai lintasan seperti biasa, lalu jendelanya
tertutup dan lintasan jalan sampai selesai. Lewat 15 detik tanpa tag: jendela tertutup diam-diam, lajur tetap kosong.
Lintasan yang sedang jalan tidak terpengaruh ganti mode. Berlaku sama di lajur keluar. Aturan palang tidak berubah.
Selama lajur Manual, spanduk merah di bawah judul lajur selalu tampil (tidak bisa ditutup) dan mengingatkan bahwa tag
diabaikan sampai Mulai scan ditekan. Aman bila gagal: truk yang sudah berdiri di gate saat lajur diubah ke Manual tidak
memulai apa pun sampai Mulai scan; edge restart menutup jendela scan (mode tetap Manual); Mulai scan ditolak selama lajur
lain di palang yang sama masih memegang truk. Catatan: truk yang parkir di dekat antena tetap bisa terbaca saat Mulai scan
ditekan untuk truk lain; kalau lintasan yang salah mulai, gate keeper menekan Reset.

## Alur aktif (fokus gate)

### Masuk

![Alur gate masuk](img/gate-masuk.drawio.svg)

1. Truk berhenti di loop, sistem membaca RFID dan plat. Keduanya harus menunjuk kendaraan yang sama, kecuali saklar Developer Plat dari RFID (`plate_from_rfid`, nyala bawaan sejak migrasi 0036, 2026-12-25) nyala: tag yang dikenal memutuskan (sekitar 2,5 detik setelah terbaca) dan kamera plat diabaikan (tanpa menunggu, tanpa `ANPR_MISS` atau `PLATE_RFID_MISMATCH`), foto kamera plat tetap disimpan sebagai bukti. Sejak tag itu terbaca, halaman Gate tidak menulis apa pun soal kamera plat (Abel 2026-12-30); bila beberapa truk terbaca, gambar kamera dan Baca plat lagi tetap ada untuk memilih. Selisih bacaan kamera dengan plat tag tidak ditampilkan ke gate keeper dan tidak masuk Logbook, hanya ke Developer (Perangkat, tab Cek Kamera Plat). Antena IN dan OUT berdekatan: tag kendaraan yang sudah di dalam tidak memulai lintasan di lajur masuk yang kosong, dan tag kendaraan di luar tidak memulai lintasan di lajur keluar yang kosong. Tag truk yang masih tercatat di dalam memunculkan kotak "masih di dalam" di tablet; kalau kunjungan lama itu salah catat (truk keluar tanpa lewat gate keluar, atau lintasan uji), gate keeper menekan Batalkan kunjungan dengan alasan, lalu tag-nya bisa masuk lagi. Dokumennya tetap terpakai. Satu gate dipakai IN dan OUT: satu truk dalam satu waktu (lajur lain mengabaikan tag selama lajur ini masih memegang truk), truk yang baru lewat palang tidak memulai lintasan lagi di gate itu selama 60 detik (Batalkan kunjungan menghapus jeda ini), dan loop bersama tidak memulai lintasan sendiri: tag yang menentukan lajurnya. Halaman Gate di tablet pindah sendiri ke lajur yang baru kedatangan truk, hanya selama lajur yang tampil kosong. Untuk tes gate keluar dengan truk yang tidak lewat gate masuk: Developer > Uji Gate, tab Gate Keluar Saja, tekan "Mulai gate keluar", truk tertahan `NO_OPEN_VISIT`, lalu Izinkan dengan alasan.
   Antrean rapat (Abel 2026-12-23): hanya tag terdaftar yang memulai atau mengganti truk; tag asing diabaikan dan hanya
   ditulis di layar lajur kosong. Beberapa truk terdaftar terbaca sekaligus dan kamera tidak membaca plat salah satunya
   (tidak terbaca, atau terbaca plat truk lain): gate keeper memilih platnya di tablet, lalu mengonfirmasi. Hanya plat
   yang diketik gate keeper dan bukan milik tag-tag itu yang jadi HOLD `PLATE_RFID_MISMATCH`. Truk yang pergi tanpa lewat palang dibatalkan otomatis setelah 5 menit tag-nya
   hilang dan loop kosong. Kemungkinan truk kedua ikut lewat: kotak peringatan 2 menit dan baris di Logbook.
2. AMT Face ID + cek wajah asli, dibandingkan ke semua kru aktif terdaftar; hanya kru PT kendaraan itu yang lolos. Setelah cocok, halaman Gate menampilkan "Face ID AMT cocok" dengan `Nama [KODE]` menggantikan kamera (3 detik kemudian).
   Wajah gagal (HOLD wajah, `CREW_SUBSTITUTE`, atau di mode warn lolos ke checklist dengan flag wajah): kamera wajah
   pindah kecil ke baris kamera di samping Kamera plat, dengan tombol **Scan ulang Face ID**. Ditekan: lajur kembali
   ke cek wajah dan kamera besar tampil lagi (flag wajah dihapus, OVERRIDE tetap).
   Kamera tidak membaca plat tapi tag menunjuk kendaraan: plat dari tag dipakai seolah terbaca, tanpa tanda apa pun
   di tablet (suara "RFID valid, plat valid", kolom Plat terbaca dan Foto plat terisi, baris Kamera plat hilang; Abel 2026-12-23).
   Plat belum terbaca di HOLD identitas `VEHICLE_UNKNOWN` / `RFID_MISSING` / `PLATE_RFID_MISMATCH`: tombol **Baca plat lagi** di bawah
   Kamera plat membaca plat seperti saat tiba (paling lama `timeouts.identify_s`); tekan lagi saat masih membaca ditolak
   ("Plat sedang dibaca ulang, tunggu sebentar"); hasilnya diperiksa seperti saat tiba. Tidak terbaca apa pun: "Plat tidak terbaca" lagi.
3. Gate keeper mencentang APD.
4. Lolos: palang buka, kunjungan dibuka dengan jam masuk.
   Relay palang tidak menjawab: dicoba lagi sendiri selama kira-kira 10 detik, dan berhenti begitu truk pergi, lintasan di-Reset,
   atau palang digerakkan dengan tangan. Tetap gagal: lajur menulis "Palang tidak merespons", buka lewat Palang Darurat atau
   manual. Palang tidak pernah naik sendiri belakangan karena perintah lama. Menurunkan tidak diulang sendiri.
5. Gagal di langkah 1 atau 2: HOLD, gate keeper pilih Izinkan (wajib alasan) atau Tolak. APD kurang: ditolak.
   Kendaraan milik PT yang dinonaktifkan Pertamina (`COMPANY_INACTIVE`, Abel 2027-01-02): ditahan di gate masuk, tidak bisa
   diizinkan, dan tablet menampilkan kotak penjelasan. Gate keluar tetap meloloskannya.
   Gate yang terpicu tidak sengaja (tag atau loop): tombol Reset di halaman Gate mengosongkan lajur, kapan pun selama ada kendaraan.
   Darurat (evakuasi, damkar/ambulans, alat error): tombol merah **Palang Darurat** di kepala halaman Gate, tampil untuk
   yang memegang aksi `barrier_emergency` (Gate Keeper dan Developer). Tanpa alasan: enam tombol, Palang 1 Naik |
   Palang 1 Turun, Palang 2 Naik | Palang 2 Turun, Palang 1 & 2 Naik | Palang 1 & 2 Turun (satu relay turun bersama:
   Palang 1 Naik, Palang 2 Naik, lalu Palang 1 & 2 Naik | Turun; portal satu palang: Naik | Turun), satu konfirmasi. Naik membuat portal
   "Mode darurat aktif": palang tidak turun otomatis sampai Turun atau **Selesai darurat**. Portal tanpa relay turun
   menampilkan "Palang ini menutup sendiri, mode darurat tidak bisa menahannya." dan Naik-nya membuka tanpa menahan.
   Turun ditolak selama loop melihat kendaraan, loop tidak terbaca, atau lajur lain portal itu masih memakai palang.
   Bila salah satu lajur portal itu tanpa loop, Turun (juga dari Perangkat > Palang) meminta konfirmasi kedua
   "Pastikan tidak ada kendaraan di bawah palang", lalu dikirim dengan `confirm_no_loop`. Palang naik lagi saat
   menurunkan: selama `timeouts.barrier_reverse_s` (bawaan 6 s) setelah perintah turun (otomatis, Perangkat, atau
   darurat; juga bila jawaban relay hilang), dan sejak sebelum relay pertama bekerja, loop portal itu terisi langsung
   menghentikan penurunan dan menaikkan palang lagi. Dua palang turun satu per satu: loop dibaca ulang sebelum palang kedua,
   terisi atau tidak terbaca berarti berhenti dan naik lagi. Dicatat dengan alert `BARRIER_REVERSED` dan baris
   `gate_events` BARRIER (basis `REVERSE`, tidak tampil di tabel "Tombol palang manual"; SPEC-EDGE §3.4). Tiap tekan, jalan atau
   ditolak, tampil di Logbook, tabel "Tombol palang manual" (desain
   docs/superpowers/2026-12-22-palang-darurat-design.md).
   "Palang tertutup" hanya tampil setelah perintah turun dijawab. Palang yang masih naik tanpa truk yang diproses (turun
   ditolak, naik lagi karena loop, Reset), yang tidak menjawab, atau yang belum pernah digerakkan sejak PC menyala: baris merah
   di halaman Gate dengan tombol **Turun** (untuk pemegang aksi `barrier_emergency`). Reset melepas portal, jadi Turun tidak ditolak
   karenanya.

### Keluar

![Alur gate keluar](img/gate-keluar.drawio.svg)

1. Baca RFID (bawaan, Cek plat di gate keluar mati: plat tidak ditunggu dan tidak dibandingkan; nyala: RFID + plat harus menunjuk kendaraan yang sama), cari kunjungan yang masih terbuka. Tidak ada: HOLD (`NO_OPEN_VISIT`).
   Tanpa tag yang dikenal (saklar mati): HOLD `RFID_MISSING` bila plat (dari ANPR atau diketik gate keeper) menunjuk kendaraannya, juga di mode warn, gate keeper boleh Izinkan dengan alasan; plat juga tidak dikenal: `VEHICLE_UNKNOWN`.
2. Ada: palang buka, kunjungan ditutup dengan jam keluar. Foto CCTV keluar diambil saat truk sampai di loop, paling lambat 6 detik setelah palang dibuka.

## Alur lengkap (semua saklar nyala)

![Alur gate masuk lengkap](img/gate-masuk-lengkap.drawio.svg)

![Alur gate keluar lengkap](img/gate-keluar-lengkap.drawio.svg)

## Alur SOP (SOP-OPS-002, migrasi 0016)

Desain: repo bpt, docs/superpowers/specs/2026-12-17-alur-gate-sop-design.md. Lima saklar baru di Setelan Gate (`manager_hold` tidak ditawarkan lagi sejak 0022), semua mati
bawaan; mati semua: gate seperti di atas. Satu tablet, satu gate keeper yang masuk menjalankan semua langkah
(migrasi 0022, Abel 2026-12-17): tiap langkah (jawab HOLD, fasilitas, BAST, verifikasi muatan, hitung, GI) tercatat atas
nama petugas yang sedang masuk, tanpa kode + PIN kedua; alasan tetap wajib. Peran hanya dua: Gate Keeper dan Developer.
Karena nama itu dari sesi, hanya Developer yang boleh me-reset PIN, menonaktifkan, atau mengganti role akun lain
(2026-12-18); Gate Keeper hanya melihat dan menambah petugas, dan mengganti PIN sendiri di /akun.
Manager SPBE, Kepala Regu dan Petugas Administrasi dihapus (akunnya jadi Gate Keeper, kodenya tetap). Gate Keeper
memegang semua hak Supervisor lama kecuali Dokumen (tetap Lihat + buat manual); Peran, Hak Akses, Aktivasi PC tetap
Developer.

| Saklar           | Nyala                                                                                                                                                                             |
| ---------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `manager_hold`   | Tidak ditawarkan lagi (0022 menghapus barisnya): Gate Keeper dan Developer menjawab HOLD. Tiap HOLD (kecuali `FACILITY_WAIT` dan `TAG_CHOICE`) tetap jadi baris `nonconformities` |
| `facility_check` | Skid tank menunggu (`FACILITY_WAIT`) sampai gate keeper menandai fasilitas bongkar siap (`gate_settings.facility_ready`, unset = belum siap)                                      |
| `crew_check`     | Wajah cocok dengan kru dari PT lain dari PT truk itu: HOLD `CREW_SUBSTITUTE` dengan namanya. Mati: `FACE_MISMATCH` tanpa nama, HOLD atau di mode warn flag (2026-12-31)           |
| `sop_exit`       | Keluar skid tank menunggu BAST (foto atau form manual); truk agen menunggu verifikasi muatan, hitung tabung, GI                                                                   |
| `gi_cloud`       | GI dikirim ke cloud lewat agen-lokasi (POST /v1/agent/gi, 10 detik); mati atau gagal: GI dicatat manual (`gi_state` QUEUED)                                                       |

- Tablet menampilkan checklist per kendaraan (Lolos hijau, Manual biru + siapa, Menunggu abu-abu, Gagal merah,
  Diizinkan oranye + siapa). Palang buka hanya setelah semua baris tercentang. Baris langsung ikut tiap aksi: APD
  tercentang begitu kotaknya dicentang (hasil APD dikirim saat Buka palang; centangnya langsung memutar "APD lengkap"),
  Fasilitas siap begitu gate keeper mengonfirmasi (tablet langsung meminta edge melihat ulang, lajur lain paling lambat
  ~2,5 detik), dengan "Fasilitas bongkar siap" saat itu juga.
- Gate keluar skid tank: begitu sampai langkah BAST, form BAST terbuka sendiri (sekali per kunjungan selama halaman tidak dimuat ulang; ditutup:
  tombol BAST membukanya lagi). Foto BAST satu per halaman, paling banyak 10 (Abel 2026-12-17): tiap foto tampil dulu,
  ditambahkan hanya setelah "Pakai foto ini" ("Ulangi" foto lagi), lalu "Tambah foto" untuk halaman berikutnya; tiap
  foto terpakai punya "Hapus foto" sendiri. Tanpa foto sama sekali: form manual (penandatangan + alasan).
- Lajur (masuk atau keluar) tanpa sensor loop (usb_hid, esp32_http tanpa `loops`, sim, atau demo): setelah palang buka muncul tombol Selesai di
  samping Reset, yang menutup lintasan seperti sensor (`loop_sensor` di snapshot lajur). Dengan sensor, tombolnya
  tidak tampil, kecuali sensornya tidak terbaca (`loop_lost`) atau terisi terlalu singkat (`loop_short`): lalu Selesai ada di lajur masuk dan keluar, sesudah
  gate keeper memastikan kendaraannya sudah lewat. Palang tetap tidak diturunkan sistem selama loop tidak terbaca:
  turunkan lewat remote sesudah area palang kosong. Kalau sensornya hidup lagi sesudah kendaraan lewat, Selesai tetap
  tampil dan palang turun sendiri karena loop terbaca kosong.
- Kendaraan `OWNER` (tampil "Truk BPT", dari master cloud, dan sejak 2026-12-25 juga bisa didaftarkan di tablet, oleh Gate Keeper juga; pendaftarannya dicatat di audit): masuk lewat RFID, plat, Face ID dan APD seperti kendaraan lain, hanya nomor dokumen yang tidak diminta, KIR tetap diperiksa bila saklarnya nyala (Abel 2026-12-26), jadi AMT-nya harus terdaftar di perusahaan truk itu dengan wajahnya; keluar RFID (+ plat bila Cek plat di gate keluar nyala).
- Tiap buka/tutup palang dicatat sebagai `gate_events` BARRIER dengan `basis` AUTO / OVERRIDE / MANUAL.
- Bon keluar 80 mm (ESC/POS) dicetak PC SPBE ke printer USB (`/dev/usb/lp*`); tanpa printer: `NO_PRINTER`, bon
  tetap bisa dilihat di layar.
- Belum dibangun: tahan truk MOR lain (data MOR dari master cloud sudah turun lewat `POST /v1/inbox/master`; aturan
  gatenya yang belum), kirim ulang GI otomatis (sekarang tombol
  ditekan lagi), field SOP baru ke cloud (lihat `docs/OPEN_QUESTIONS.md`).

## Aturan penting

- Kendaraan berstatus diblokir tidak bisa masuk. KIR yang habis jadi HOLD (bisa diizinkan) hanya bila saklar KIR nyala.
- Palang tidak bisa menutup selama loop masih terisi (supaya tidak menimpa truk).
- Mode `warn` (masa awal): gagal RFID, plat, atau wajah hanya dicatat, tidak berhenti. Kendaraan tidak dikenal tetap HOLD. Plat dan RFID beda kendaraan juga HOLD bila saklar Blokir tukar tag RFID nyala.
- Tetap jalan saat internet putus; data dikirim ke cloud setelah tersambung.
- Semua keputusan manual tercatat (siapa dan alasannya). Foto saat override belum dibangun.
