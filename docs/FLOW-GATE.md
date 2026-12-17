# Alur Gate SPBE (inti)

Gate fokus ke satu pertanyaan: kendaraan dan pengemudi ini sah, boleh lewat? Jam masuk dan jam keluar
tercatat di logbook. Detail teknis (state, timer, kode HOLD): `docs/SPEC-EDGE.md` §3.4 dan §4.
Diagram ada di `docs/img/*.drawio.svg` dan bisa diedit langsung di draw.io (app.diagrams.net atau ekstensi VS
Code Draw.io Integration).

## Palang ganda (Developer > Setelan Gate)

Lajur boleh punya dua palang berdampingan, Palang 1 dan Palang 2 (bukan kiri/kanan: kiri truk masuk adalah kanan truk keluar; tersimpan `left`, `right`). Saat kendaraan lolos, palang yang dibuka mengikuti
jenisnya: Skid Tank dan Truk Agen masing-masing Dua-duanya / Palang 1 saja / Palang 2 saja. Belum diatur atau jenis tidak
dikenal: keduanya.

Di lapangan (relay ESP32 Vicki) gate punya dua portal palang, Palang 1 dan Palang 2, yang dipakai bersama lajur IN dan
OUT. Tiap palang punya relay naik dan relay turun: relay 1 naik palang 1, 2 turun palang 1, 3 naik palang 2, 4 turun palang 2
(`barrier_coils: [1, 3]`, `close_coils: [2, 4]`, sama persis di kedua lajur). Setelah kendaraan yang dibukakan
palang lewat (loop kosong, atau tombol lewat/Selesai di tablet bila lajur tanpa loop), palang diturunkan lagi. Kendaraan yang mundur sebelum palang dibuka tidak
menurunkan palang, supaya truk di lajur sebelah tidak kejatuhan palang. Selama lajur sebelah masih membuka palang itu (truknya
belum lewat) atau loop-nya terisi, palang juga tidak diturunkan: lajur yang terakhir selesai yang menurunkannya
(alert `BARRIER_CLOSE_BLOCKED`).

## Satu jalur masuk dan keluar

Sejak 2026-12-17 (Abel) gate di lapangan adalah satu jalur yang dipakai dua arah. Urutan dari luar ke dalam: antena
RFID IN, palang (dengan satu loop detector di bawahnya, dipakai bersama kedua lajur), antena RFID OUT. Lajur IN dan
OUT di config memakai palang yang sama dan loop yang sama (`loop_input` sama, loop detector ESP32 `inputs`), jadi edge menganggapnya satu gate
(SPEC-EDGE §4.7).

- Masuk tetap lengkap: RFID, plat, Face ID, APD, dan saklar seperti biasa.
- Keluar: tag RFID (+ kunjungan terbuka; plat bila Cek plat di gate keluar nyala), palang buka, truk maju sedikit dan
  berhenti di bawah palang selama petugas mengecek manual (di luar sistem). Palang tetap terbuka selama loop mendeteksi
  kendaraan. Truk jalan, loop kosong, palang turun.
- Satu kendaraan dalam satu waktu: yang terbaca duluan jalan duluan. Truk dari arah lain menunggu, dan panel lajurnya
  di tablet menulis "Menunggu lajur kosong: <plat>". Begitu lajur kosong (lintasan lain selesai dan loop kosong),
  lintasannya mulai sendiri selama tag-nya masih terbaca; tombol Kendaraan datang ditolak selama itu.
- Antena IN dan OUT berdekatan, jadi satu truk bisa terbaca keduanya. Truk yang baru lewat satu arah tidak memulai
  lintasan arah lain sampai tag-nya 10 detik tidak terbaca (`timeouts.crossread_s`), paling lama 6x waktu itu (60 detik) sejak lintasannya selesai, jadi truk yang parkir dekat antena tetap bisa jadi kendaraan biasa lagi: truk yang baru masuk tidak
  membuka gate keluar saat melewati antena OUT.
- Loop yang terisi tidak memulai lintasan sendiri di jalur ini (tag yang memulai). Lintasan baru selesai setelah truk
  benar-benar masuk loop lalu keluar dari loop. Truk yang berhenti sebelum loop: palang tetap terbuka; setelah
  5 menit (`timeouts.pass_wait_s`) tablet memberi peringatan dan tombol Selesai, gate keeper menekan Selesai atau Reset.
- Lintasan yang tidak pernah sampai palang (tag nyasar, truk ditolak, truk putar balik) tidak menahan jalur
  selamanya: bila 2 menit (`timeouts.gate_idle_s`) tidak berubah dan loop kosong, lintasan IDENTIFYING atau REJECTED
  direset sendiri (alasan TIMEOUT, alert `GATE_HELD_TIMEOUT`) dan truk arah lain yang menunggu langsung jalan.
  Lintasan yang menunggu keputusan orang (HOLD, cek dokumen, wajah, checklist, cek keluar) tidak direset: gate keeper
  mendapat alert `GATE_HELD_TIMEOUT` bila ada truk menunggu di arah lain, lalu memutuskan atau menekan Reset.
- Papan loop tidak terbaca (ESP32 mati atau putus): gate dianggap sibuk, lajur lain menunggu dan palang tidak turun
  sampai papan menjawab lagi.
- Selesai atau Reset saat truk masih di loop tidak menurunkan palang ke truk: palang turun begitu loop kosong.

## Saklar (Developer > Setelan Gate)

Pemeriksaan di luar gate tetap ada di kode, masing-masing di balik saklar. Saklar mati berarti alurnya fokus
gate. Lima saklar mati bawaan sejak migrasi 0006 (Mas Samuel, 2026-12-07). Blokir tukar tag RFID (0007) nyala bawaan sejak migrasi 0009 (Abel, 2026-12-14). Cek plat di gate keluar (`exit_plate_check`, migrasi 0018) mati bawaan (Abel, 2026-12-17).

| Saklar                  | Nyala                                                                                                     | Mati (sekarang)                                                          |
| ----------------------- | --------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| Cek dokumen SPA / LO    | Masuk butuh nomor SPA / LO yang diketik gate keeper dan cocok (`DOC_*`); menu Dokumen tampil              | Tanpa dokumen; halaman Dokumen ditutup                                   |
| Cek muatan (checklist)  | Checklist juga menanyakan segel (skid tank) atau jumlah tabung sesuai LO (LO tanpa jumlah: tidak ditanya) | Checklist hanya APD                                                      |
| Cek keluar              | Keluar menunggu data bongkar / QC dan jumlah GR/GI; menu Proses tampil                                    | Keluar langsung, hanya jam keluar dicatat; halaman Proses ditutup        |
| Cek masa berlaku KIR    | KIR lewat tanggal jadi HOLD (bisa diizinkan); KIR tampil di Kendaraan                                     | KIR tidak dicek dan disembunyikan                                        |
| Blokir tukar tag RFID   | (sekarang) Plat dan RFID beda kendaraan (`PLATE_RFID_MISMATCH`) jadi HOLD, juga di mode warn              | Di mode warn hanya dicatat, tidak berhenti                               |
| Cek plat di gate keluar | Keluar membaca RFID + plat, keduanya harus menunjuk kendaraan yang sama                                   | Keluar cukup RFID, langsung (plat tidak ditunggu dan tidak dibandingkan) |
| Alat gate terpasang     | Menu Gate (alat asli) (tanpa simulasi) tampil                                                             | Halaman Gate (alat asli) ditutup (demo)                                  |

Perubahan saklar berlaku untuk kendaraan berikutnya yang tiba di gate; lajur yang kosong ikut dalam 5 detik, jadi langkah di tablet langsung berubah. Data lama tidak dihapus.

Halaman yang ditutup saklar (Dokumen, Proses, Gate (alat asli)) hilang dari menu dan tertutup lewat URL dan API-nya untuk semua role (sejak 2026-12-15), Developer juga (sejak 2026-12-16): Proses dengan form bongkar dan QC tidak dipakai selama cek keluar mati, kodenya tetap ada. Halaman lain bisa dimatikan sendiri di tab Halaman pada Developer > Peran & Akses; yang itu tetap terlihat oleh Developer dengan tanda "Nonaktif".

## Suara gate

Gate keeper mendengar hasil tiap langkah tanpa melihat layar: RFID dan plat (valid / tidak valid / tidak
terbaca), dokumen (valid / tidak valid), wajah (valid / tidak terdaftar / tidak cocok: wajah kru terdaftar yang bukan kru
truk ini, dengan `crew_check` nyala), APD lengkap (begitu gate keeper mencentang
kotak APD di checklist, `POST /lanes/{id}/apd`; tablet lama yang tidak mengirimnya: saat checklist disimpan dengan APD
benar; hapus centang tidak bersuara), fasilitas bongkar siap (skid tank dengan cek fasilitas hidup: begitu Manager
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
dua, tiga, ka, eks, a, dengan jeda pendek antar kelompok), lalu baru suara RFID dan plat. Sekali per truk: bacaan
yang lebih baik sesudahnya tidak dieja lagi; plat yang diketik gate keeper tidak dieja; gate keluar tidak pernah.
Plat yang terbaca tapi tidak ada di daftar kendaraan berbunyi "Plat tidak terdaftar", bukan "Plat tidak terbaca".

## Alur aktif (fokus gate)

### Masuk

![Alur gate masuk](img/gate-masuk.drawio.svg)

1. Truk berhenti di loop, sistem membaca RFID dan plat. Keduanya harus menunjuk kendaraan yang sama. Antena IN dan OUT berdekatan: tag kendaraan yang sudah di dalam tidak memulai lintasan di lajur masuk yang kosong, dan tag kendaraan di luar tidak memulai lintasan di lajur keluar yang kosong. Tag truk yang masih tercatat di dalam memunculkan kotak "masih di dalam" di tablet; kalau kunjungan lama itu salah catat (truk keluar tanpa lewat gate keluar, atau lintasan uji), gate keeper menekan Batalkan kunjungan dengan alasan, lalu tag-nya bisa masuk lagi. Dokumennya tetap terpakai.
2. Pengemudi Face ID + cek wajah asli, dibandingkan hanya ke kru kendaraan itu. Setelah cocok, halaman Gate menampilkan "Face ID driver cocok" dengan `Nama [KODE]` menggantikan kamera (3 detik kemudian).
   Wajah gagal (HOLD wajah, `CREW_SUBSTITUTE`, atau di mode warn lolos ke checklist dengan flag wajah): kamera wajah
   pindah kecil ke baris kamera di samping Kamera plat, dengan tombol **Scan ulang Face ID**. Ditekan: lajur kembali
   ke cek wajah dan kamera besar tampil lagi (flag wajah dihapus, OVERRIDE tetap).
   Plat belum terbaca (HOLD identitas `VEHICLE_UNKNOWN` / `RFID_MISSING` / `PLATE_RFID_MISMATCH`, atau lajur lanjut
   dengan tag saja, flag `ANPR_MISS`, dan masih di dokumen, wajah atau checklist): tombol **Baca plat lagi** di bawah
   Kamera plat membaca kamera plat sekali lagi (paling lama `timeouts.identify_s`). Dari HOLD identitas, hasilnya
   diperiksa seperti saat tiba. Setelah `ANPR_MISS`: plat truk itu sendiri: "Plat valid",
   lajur tetap di langkahnya. Plat tidak terdaftar: "Plat tidak terdaftar", tidak ada yang berubah. Plat kendaraan lain:
   "Plat tidak terbaca" lalu `PLATE_RFID_MISMATCH` (mode warn tanpa Blokir tukar tag: hanya dicatat; selain itu HOLD
   yang kembali ke langkah tempat ia berhenti). Tidak terbaca apa pun: "Plat tidak terbaca" lagi.
3. Gate keeper mencentang APD.
4. Lolos: palang buka, kunjungan dibuka dengan jam masuk.
5. Gagal di langkah 1 atau 2: HOLD, gate keeper pilih Izinkan (wajib alasan) atau Tolak. APD kurang: ditolak.
   Gate yang terpicu tidak sengaja (tag atau loop): tombol Reset di halaman Gate mengosongkan lajur, kapan pun selama ada kendaraan.

### Keluar

![Alur gate keluar](img/gate-keluar.drawio.svg)

1. Baca RFID (bawaan, Cek plat di gate keluar mati: plat tidak ditunggu dan tidak dibandingkan; nyala: RFID + plat harus menunjuk kendaraan yang sama), cari kunjungan yang masih terbuka. Tidak ada: HOLD (`NO_OPEN_VISIT`).
   Tanpa tag yang dikenal (saklar mati): HOLD `RFID_MISSING` bila plat (dari ANPR atau diketik gate keeper) menunjuk kendaraannya, juga di mode warn, gate keeper boleh Izinkan dengan alasan; plat juga tidak dikenal: `VEHICLE_UNKNOWN`.
2. Ada: palang buka, kunjungan ditutup dengan jam keluar.

## Alur lengkap (semua saklar nyala)

![Alur gate masuk lengkap](img/gate-masuk-lengkap.drawio.svg)

![Alur gate keluar lengkap](img/gate-keluar-lengkap.drawio.svg)

## Alur SOP (SOP-OPS-002, migrasi 0016)

Desain: repo bpt, docs/superpowers/specs/2026-12-17-alur-gate-sop-design.md. Lima saklar baru di Setelan Gate, semua mati
bawaan; mati semua: gate seperti di atas. Satu tablet, gate keeper tetap masuk; peran lain bertindak per aksi dengan
kode dan PIN sendiri (batas salah PIN sama dengan login: 5 per kode, 20 per IP per menit). Satu orang boleh memegang
beberapa peran (Petugas > Ganti role > Peran tambahan, Developer saja). Manager SPBE = role `SITE_SUPERVISOR` (nama
tampilnya diganti); role baru Kepala Regu (`KR-`) dan Petugas Administrasi (`PA-`), keduanya Gate VIEW.

| Saklar           | Nyala                                                                                                                                        |
| ---------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| `manager_hold`   | HOLD dijawab Manager SPBE dengan kode + PIN (gate keeper hanya melapor, edge menolak `MANAGER_ONLY`). Tiap HOLD jadi baris `nonconformities` |
| `facility_check` | Skid tank menunggu (`FACILITY_WAIT`) sampai Manager menandai fasilitas bongkar siap (`gate_settings.facility_ready`, unset = belum siap)     |
| `crew_check`     | Wajah cocok dengan kru yang bukan kru terdaftar truk itu (`crew_vehicle_links`): HOLD `CREW_SUBSTITUTE`                                      |
| `sop_exit`       | Keluar skid tank menunggu BAST (Petugas Administrasi: foto atau form manual); truk agen menunggu verifikasi Kepala Regu, hitung tabung, GI   |
| `gi_cloud`       | GI dikirim ke cloud lewat agen-lokasi (POST /v1/agent/gi, 10 detik); mati atau gagal: GI dicatat manual (`gi_state` QUEUED)                  |

- Tablet menampilkan checklist per kendaraan (Lolos hijau, Manual biru + siapa, Menunggu abu-abu, Gagal merah,
  Diizinkan oranye + siapa). Palang buka hanya setelah semua baris tercentang. Baris langsung ikut tiap aksi: APD
  tercentang begitu kotaknya dicentang (hasil APD dikirim saat Buka palang; centangnya langsung memutar "APD lengkap"),
  Fasilitas siap begitu Manager mengonfirmasi (tablet langsung meminta edge melihat ulang, lajur lain paling lambat
  ~2,5 detik), dengan "Fasilitas bongkar siap" saat itu juga.
- Gate keluar skid tank: begitu sampai langkah BAST, form BAST terbuka sendiri (sekali per kunjungan selama halaman tidak dimuat ulang; ditutup:
  tombol BAST membukanya lagi). Foto BAST satu per halaman, paling banyak 10 (Abel 2026-12-17): tiap foto tampil dulu,
  ditambahkan hanya setelah "Pakai foto ini" ("Ulangi" foto lagi), lalu "Tambah foto" untuk halaman berikutnya; tiap
  foto terpakai punya "Hapus foto" sendiri. Tanpa foto sama sekali: form manual (penandatangan + alasan).
- Isian kode atasan (HOLD, Fasilitas, BAST, Verifikasi) menampilkan tombol nama petugas yang memegang peran itu
  plus kolom cari (nama/kode; `GET /api/sop/staff?role=`, butuh sesi gate, hanya nama + kode + peran); ketuk satu,
  tinggal PIN. Belum ada yang memegang peran itu: tertulis "Belum ada petugas dengan peran ..." dan kode tetap bisa
  diketik. PIN atasan salah dijawab 403 `WRONG_PIN` (bukan 401), jadi gate keeper tidak ikut keluar; batas salah
  PIN tetap. Kode yang tidak memegang peran itu dijawab 403 `ROLE_NOT_ALLOWED` plus `roles` (kode peran yang boleh,
  tanpa data petugas); tablet menulis "Kode ini tidak berhak melakukan ini. Yang boleh: Manager SPBE. Hubungi Manager
  SPBE." (teks `ROLE_NOT_ALLOWED` di halaman Petugas tetap).
- Lajur masuk tanpa sensor loop (modul IO bukan Modbus, atau demo): setelah palang buka muncul tombol Selesai di
  samping Reset, yang menutup lintasan seperti sensor (`loop_sensor` di snapshot lajur). Dengan sensor, tombolnya
  hanya tampil bila kendaraan tidak sampai ke loop dalam `pass_wait_s` (`loop_missed`), di lajur mana pun.
- Kendaraan `OWNER` (milik SPBE, dari master cloud): masuk cukup RFID + plat, keluar RFID (+ plat bila Cek plat di gate keluar nyala).
- Tiap buka/tutup palang dicatat sebagai `gate_events` BARRIER dengan `basis` AUTO / OVERRIDE / MANUAL.
- Bon keluar 80 mm (ESC/POS) dicetak PC SPBE ke printer USB (`/dev/usb/lp*`); tanpa printer: `NO_PRINTER`, bon
  tetap bisa dilihat di layar.
- Belum dibangun: tahan truk MOR lain (butuh data MOR dari master cloud), kirim ulang GI otomatis (sekarang tombol
  ditekan lagi), field SOP baru ke cloud (lihat `docs/OPEN_QUESTIONS.md`).

## Aturan penting

- Kendaraan berstatus diblokir tidak bisa masuk. KIR yang habis jadi HOLD (bisa diizinkan) hanya bila saklar KIR nyala.
- Palang tidak bisa menutup selama loop masih terisi (supaya tidak menimpa truk).
- Mode `warn` (masa awal): gagal RFID, plat, atau wajah hanya dicatat, tidak berhenti. Kendaraan tidak dikenal tetap HOLD. Plat dan RFID beda kendaraan juga HOLD bila saklar Blokir tukar tag RFID nyala.
- Tetap jalan saat internet putus; data dikirim ke cloud setelah tersambung.
- Semua keputusan manual tercatat (siapa dan alasannya). Foto saat override belum dibangun.
