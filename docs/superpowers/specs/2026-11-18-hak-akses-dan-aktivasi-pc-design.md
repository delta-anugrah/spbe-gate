# Desain: Hak akses per role dan layar Aktivasi PC

Tanggal: 2026-11-18. Diminta Abel. Repo: spbe-gate (web app + edge) dan agen-lokasi.

## 1. Maksud dan alasan

Dua hal, dibangun berurutan:

1. **Hak akses yang bisa diatur dari layar.** Sekarang aturan siapa boleh apa ditulis di kode
   (`apps/web/src/server/access.ts`, `lib/pages.ts`): Supervisor boleh semua, Petugas Gate hanya daftar tetap.
   Setiap mengubah akses harus bongkar kode. Abel ingin role **Developer** (tim nexio) yang bisa mengatur akses tiap
   role dari tabel, dan membuat role baru, "biar ga bolak balik bongkar codingan lagi".
2. **Aktivasi PC lewat web.** Mini PC SPBE diaktivasi ke cloud bpt dengan kode sekali pakai dari halaman Bengkel
   ("Tambah PC SPBE"). Sekarang caranya `sudo -u pertapas ... python -m agen aktivasi` di terminal. Abel ingin tim
   nexio melakukannya dari layar web spbe-gate: ketik atau scan kodenya. Lebih mudah, lebih sedikit salah ketik.

Aturan dari Abel untuk keduanya: kesalahan selalu tampil sebagai pesan yang jelas dalam bahasa biasa. Pengguna tidak
pernah melihat detail error kode (stack trace, pesan Python/SQL, kode status mentah).

## 2. Tujuan, bukan tujuan, anti-tujuan

### Tujuan

- Role bawaan: Developer, Supervisor, Petugas Gate. Developer bisa menambah role baru.
- Tabel hak akses: baris = fitur (menu), kolom = role, isi = Tidak ada / Lihat / Ubah. Perubahan berlaku langsung
  tanpa restart dan tanpa logout.
- Menu samping hanya menampilkan fitur yang boleh dilihat role itu.
- Layar Aktivasi PC (default hanya Developer): status agen, kolom kode (ketik atau scan QR), hasil yang jelas.
- Akun Developer pertama dibuat saat setup mini PC dengan PIN yang diketik (tanpa akun bawaan).

### Bukan tujuan (sekarang)

- Hak akses per baris data (misal hanya lajur tertentu). Hanya per fitur.
- Sinkron role atau akun antar mini PC atau dari cloud. Tiap mini PC mengatur sendiri.
- Mengubah alamat LAN mini PC (T-41). Itu fitur terpisah yang nanti menumpang di menu Developer yang sama.
- Mengubah cara kerja cloud bpt. Endpoint aktivasi bpt dipakai apa adanya.

### Anti-tujuan (gagal walau "jalan")

- Ada yang bisa mengunci semua orang keluar (misal mencabut akses Developer terakhir).
- Supervisor atau role lain bisa menaikkan dirinya jadi Developer.
- Kunci rahasia PC keluar dari agen-lokasi atau bisa dibaca proses web.
- Ada akun dengan PIN bawaan yang sama di banyak PC.
- Pengguna melihat pesan error teknis.

## 3. Kondisi sekarang (yang disentuh)

- Login: kode petugas + PIN (argon2) di tabel `users` (`edge/spbe_edge/db/models.py` `User`), dengan constraint
  `role` salah satu dari ADMIN, HQ, REGION, SITE_SUPERVISOR, GATE_KEEPER. Kode petugas berawalan `GK`/`SPV`
  (`staff-admin.ts` `CODE_PREFIX`).
- Setiap request lewat `proxy.ts` → `auth-gate.ts` `authorize()` → `access.ts` `allowed(role, method, path)`.
  Untuk `/api/*` role dibaca ulang dari DB tiap request; untuk halaman dipakai role di cookie sesi.
- `/api/*` tanpa handler Next diteruskan ke edge Python (`app/api/[...path]/route.ts`); edge percaya header staff
  dari proxy, tidak memeriksa role sendiri.
- Menu di `components/shell.tsx`; halaman Petugas (`/petugas`) untuk mengelola akun.
- Migrasi DB: Alembic di `edge/migrations/versions` (terakhir 0005).
- agen-lokasi (PR #5, branch `feat/agen-spbe`): `python -m agen aktivasi` membuat kunci + CSR di `/etc/perta-pas`
  (milik user `pertapas`, 0700), menukar kode ke `https://mesin.<domain>`, menyimpan token dan sertifikat. Layanan
  systemd tidak mau start sebelum ada `/etc/perta-pas/token`. Serah data spbe-gate → agen lewat loopback
  `127.0.0.1:8471` dengan bearer `serah-token` (agen menarik dari edge).

## 4. Pendekatan yang dipertimbangkan

### Hak akses

- **A. Fitur didefinisikan di kode, izin per role di DB (dipilih).** Daftar fitur (nama menu, halaman, pola API
  baca dan ubah) tetap di kode karena halaman dan API memang kode. Tabel DB hanya memetakan role → level per fitur.
  Fitur baru otomatis muncul di tabel. Ini memenuhi "tanpa bongkar kode" untuk semua perubahan akses dan role.
- B. Izin per pola URL di DB. Paling lentur, tapi Developer harus paham URL API; mudah salah dan bisa membuka
  sesuatu tanpa sengaja. Ditolak.
- C. Role tetap di kode, hanya centang per role. Tidak memenuhi "Developer boleh buat role baru". Ditolak.

### Aktivasi PC

- **A. Agen membuka endpoint loopback sendiri, web meneruskan kode (dipilih).** Agen-lokasi berjalan sejak awal
  dalam mode "menunggu aktivasi" dan mendengarkan di `127.0.0.1:8472` (bearer `serah-token`, sama dengan serah).
  Web (server Next) memanggilnya. Hasil langsung (sinkron), kunci tetap dibuat dan disimpan agen.
- B. Web menitipkan kode di edge, agen menariknya lewat jalur serah 8471 lalu melapor hasil. Arah koneksi sama
  dengan sekarang, tapi asinkron: layar harus menunggu dan polling, lebih banyak keadaan antara. Ditolak.
- C. Web melakukan aktivasi sendiri lalu menyerahkan berkas ke agen. Kunci rahasia lewat proses web. Ditolak
  (anti-tujuan).

## 5. Desain hak akses

### 5.1 Data (migrasi Alembic baru)

- `roles`: `code` (PK, huruf besar + garis bawah, misal `DEVELOPER`, `ADMIN_SPBE`), `name` (tampilan),
  `built_in` (bool), `code_prefix` (awalan kode petugas, 2-4 huruf, unik), `created_at`.
  Isi awal: `DEVELOPER` "Developer" `DEV`, `SITE_SUPERVISOR` "Supervisor" `SPV`, `GATE_KEEPER` "Petugas Gate" `GK`.
- `role_permissions`: `role` (FK roles), `feature` (teks, kode fitur), `level` (`VIEW` atau `EDIT`; tidak ada baris =
  tidak ada akses). PK (role, feature).
- `users.role`: constraint lama diganti FK ke `roles.code`. Nilai lama ADMIN/HQ/REGION: builder cek apakah ada baris
  memakainya; kalau tidak ada, cukup tidak dimasukkan ke `roles` (jadi tidak bisa dipakai lagi).
- Isi awal izin meniru perilaku sekarang persis: Supervisor `EDIT` di semua fitur lama; Petugas Gate sesuai
  `GATE_KEEPER_PAGES` dan `GATE_KEEPER_WRITES` hari ini (lihat 5.2). Developer tidak punya baris: haknya tetap di kode.

### 5.2 Daftar fitur (di kode)

Satu berkas registri (menggantikan `lib/pages.ts` dan isi `access.ts`), tiap fitur:
`{ kode, label, menu (path halaman), halaman: [path], baca: [pola API GET], ubah: [pola API tulis] }`.
Contoh fitur: Gate, Gate langsung, Proses, Skid tank, Truk agen, Logbook, Uji Face ID, Daftar Face ID, Plat,
Perusahaan, Kendaraan, Dokumen, Petugas, Hak Akses, Peran, Aktivasi PC. Halaman `/` dan `/akun` (PIN sendiri,
logout) selalu boleh untuk semua yang login.

Level: `Lihat` = halaman + API GET fitur itu; `Ubah` = Lihat + API tulis fitur itu. API yang tidak dimiliki fitur
mana pun ditolak untuk semua kecuali Developer (gagal tertutup).

Catatan perilaku lama yang harus ikut: sekarang Petugas Gate boleh semua GET kecuali `/api/staff`. Dengan registri,
GET hanya boleh untuk fitur yang dilihat. Builder memastikan halaman Petugas Gate tetap jalan (API GET yang
dipakainya masuk fitur yang ia lihat) lewat tes e2e yang ada.

### 5.3 Aturan keamanan

- Developer: semua fitur `EDIT`, di kode, tidak bisa diubah dari tabel. Kolom Developer tampil terkunci.
- Fitur **Hak Akses**, **Peran**, dan **Aktivasi PC** hanya untuk Developer, tidak bisa diberikan ke role lain
  (barisnya terkunci di tabel). Ini menutup jalan role lain menaikkan dirinya.
- Hanya Developer yang bisa membuat akun Developer atau mengubah akun jadi/dari Developer. Petugas dengan `Ubah` di
  fitur Petugas hanya boleh memberi role yang haknya tidak melebihi haknya sendiri (tiap fitur: level role itu ≤
  level dia), jadi tidak bisa membuat akun yang lebih kuat dari dirinya.
- Mengganti role akun yang sudah ada: **hanya Developer** (Abel 2026-11-18). Halaman Petugas mendapat aksi
  "Ganti role" yang hanya tampil untuk Developer. Dipakai juga untuk memindahkan akun sebelum role buatan dihapus.
- Developer tidak bisa menonaktifkan atau menurunkan dirinya sendiri bila ia Developer aktif terakhir.
- Role bawaan tidak bisa dihapus. Role buatan bisa dihapus hanya bila tidak ada akun yang memakainya.
- Setiap perubahan izin, role, dan akun Developer dicatat (siapa, kapan, apa) di log audit yang sudah ada bila ada;
  bila belum ada, tabel kecil `audit_akses`. Builder memilih (5.6).
- Berlaku langsung: `allowed()` membaca izin dari DB. Cache di memori proses dihapus saat izin disimpan (mini PC
  hanya satu proses Next). Untuk halaman, role tetap dari sesi tapi izinnya dari DB, jadi perubahan izin langsung
  berlaku; perubahan role akun berlaku di request API berikutnya dan di halaman setelah login ulang (seperti
  sekarang).

### 5.4 Layar

Menu baru **Developer** (hanya tampil untuk Developer), berisi:

- **Hak Akses**: tabel fitur × role. Tiap sel pilihan Tidak ada / Lihat / Ubah. Tombol Simpan sekali untuk semua
  perubahan, dengan ringkasan "3 perubahan" sebelum simpan.

```text
Hak Akses                                          [Simpan 2 perubahan]
Fitur            Developer   Supervisor   Petugas Gate   Admin SPBE
Gate             Ubah 🔒     [Ubah   v]   [Ubah   v]     [Lihat  v]
Logbook          Ubah 🔒     [Ubah   v]   [Lihat  v]     [Tidak  v]
Petugas          Ubah 🔒     [Ubah   v]   [Tidak  v]     [Ubah   v]
Hak Akses        Ubah 🔒     Tidak 🔒     Tidak 🔒       Tidak 🔒
```

- **Peran**: daftar role (nama, awalan kode, jumlah akun). Tambah role (nama + awalan kode; boleh "salin izin
  dari" role lain), ubah nama, hapus (hanya buatan dan tanpa akun).
- **Aktivasi PC**: bagian 6.

Halaman Petugas: pilihan role diambil dari tabel `roles` (Developer hanya muncul untuk Developer). Kode petugas
baru memakai `code_prefix` role-nya.

### 5.5 Pesan

Semua penolakan dan kesalahan memakai pola yang sudah ada (`detail.reason` → teks di `messages/id.json` dan
`en.json`). Contoh: "Anda tidak punya akses ke halaman ini.", "Role ini masih dipakai 3 akun. Pindahkan akunnya
dulu.", "Awalan kode sudah dipakai role lain.", "Minimal harus ada satu Developer aktif." Error tak terduga
tampil sebagai "Terjadi kesalahan. Coba lagi; bila masih gagal, hubungi tim nexio." dengan ID kejadian pendek, detail
hanya di log server.

### 5.6 Diserahkan ke builder

Bentuk persis registri fitur, nama tabel dan kolom, pemetaan tiap API yang ada ke fitur, log audit (pakai yang ada
atau tabel baru), komponen tabel (pakai komponen yang ada di `components/`).

## 6. Desain Aktivasi PC

### 6.1 agen-lokasi (di atas PR #5)

- Layanan systemd start walau belum aktif. Tanpa identitas, agen hanya menjalankan server loopback dan menunggu;
  setelah aktivasi berhasil, ia mulai bekerja (kirim, lapor, perpanjang) tanpa restart manual.
- Server loopback `127.0.0.1:8472` (port di config agen), bearer `serah-token`, dua endpoint:
  - `GET /agen/v1/status`: `{aktif, nama, jenis, server, sertifikat_sampai, lapor_terakhir, antrian, alarm}`.
  - `POST /agen/v1/aktivasi` `{kode}`: menjalankan `aktivasi()` yang sudah ada. Jawaban berhasil
    `{nama, sertifikat_sampai}`, gagal `{alasan}` dengan teks dari `AktivasiGagal` yang sudah berbahasa biasa.
    Menolak bila sudah aktif (aktivasi ulang tetap lewat terminal `--ganti`, atas arahan tim; jarang).
  - Batas percobaan lokal (misal 5 per 10 menit) di samping batas cloud.
- Alamat server cloud (`https://mesin.<domain>`, dan CA server bila bukan publik) disimpan di config agen saat
  `install.sh` (opsi baru), bukan diketik di layar. CLI `python -m agen aktivasi` tetap ada sebagai cadangan.

### 6.2 spbe-gate

- Route server Next `GET/POST /api/pc/...` (tidak diteruskan ke edge Python) memanggil agen di loopback dengan
  `serah-token` (path dari config yang sudah dipakai serah). Fitur **Aktivasi PC**, hanya Developer.
- Agen tidak bisa dihubungi → pesan "Agen lokasi tidak berjalan di PC ini. Hubungi tim nexio." (bukan error mentah).

### 6.3 Layar

```text
Aktivasi PC
Status: Belum diaktivasi            Server: mesin.pertapas.id
Kode aktivasi  [ XXXX-XXXX-XXXX ]   [Scan QR]
               [Aktivasi]
Kode dibuat di halaman Bengkel (Tambah PC SPBE), berlaku 30 menit, sekali pakai.
```

Setelah aktif: "Aktif sebagai PL-00012 · sertifikat sampai 16 Feb 2027 · lapor 14:02 · antrian 0", plus alarm bila
ada. Tombol Aktivasi hilang.

- Kode diketik bebas huruf besar/kecil dan dengan atau tanpa tanda hubung; dirapikan sebelum dikirim.
- **Scan QR lewat foto.** Web dibuka lewat `http://<IP LAN>`, dan di http browser memblokir kamera langsung
  (`getUserMedia`); `BarcodeDetector` juga tidak ada di iOS Safari. Jadi tombol "Foto QR" memakai
  `<input type="file" accept="image/*" capture="environment">` (membuka kamera tablet, jalan di http, Android dan
  iOS), lalu QR dibaca di browser dengan pustaka kecil `jsqr`. QR tidak terbaca → "QR tidak terbaca. Coba foto lebih
  dekat atau ketik kodenya." Builder cek isi QR halaman Bengkel (kode polos atau URL) dan ambil kodenya. Kolom ketik
  tetap ada.
- Pesan gagal memakai teks agen (misal "Kode aktivasi tidak sah atau sudah tidak berlaku. Buat kode baru di halaman
  Bengkel.") dan untuk "Ditolak. ID ..." ditambah "Berikan ID ini ke tim nexio." Agen sekarang mengubah semua 403
  jadi "kode tidak sah"; builder cek jawaban `perangkat.aktivasi` di bpt dan bedakan penolakan ber-ID.

## 7. Akun Developer pertama

Tidak ada akun bawaan. Saat setup tiap mini PC (sesudah image di-clone), perintah setup menanyakan nama dan PIN
Developer dengan prompt tersembunyi (dua kali), lalu membuat akun itu. Tanpa argumen, env, atau berkas berisi PIN.
Bila sudah ada Developer, perintah menolak (developer berikutnya dibuat dari halaman Petugas). Builder menaruhnya di
alat setup yang ada (`tools/` atau Makefile) dan menulis langkahnya di README.

Akun Developer dibuat lokal di mini PC, tidak diambil dari cloud: mini PC harus bisa dipakai saat internet putus
dan sebelum diaktivasi.

Jalan pintas lama `ensureSupervisor()` (`sign-in.ts`: membuat atau menghidupkan lagi `SPV-001` dari env
`SUPERVISOR_PIN` saat login) **tetap untuk sekarang** (Abel 2026-11-18), dengan PIN `123456` untuk sementara.
Dicatat sebagai TODO: ganti jadi PIN per mini PC atau hapus sebelum produksi (PIN yang sama di semua PC berarti
satu bocor, semua terbuka).

## 8. Batasan

- Mini PC Linux, satu proses Next, Postgres lokal; tablet hanya browser di LAN.
- spbe-gate dan agen berjalan sebagai user berbeda; agen tidak boleh membuka port selain loopback.
- Deploy mini PC (M11) belum ada. Keputusan (builder-check): proses Next dan edge Python berjalan sebagai user
  Linux yang sama, jadi Next memakai salinan `serah-token` milik edge (`serah.token_file`, 0600) lewat satu
  setelan env baru. Tidak ada salinan ketiga dan pemeriksaan izin berkas edge tidak dilonggarkan.
- Ikuti CODING-STANDARD, CLAUDE.md, dan pola tes repo (vitest, int test, Playwright e2e, pytest).

## 9. Tes yang diharapkan

- Unit: `allowed()` per level dan fitur, fitur terkunci, gagal tertutup untuk API tanpa fitur.
- Int: simpan izin berlaku di request berikutnya; aturan Developer terakhir, hapus role terpakai, Supervisor tidak
  bisa membuat Developer.
- e2e: alur Petugas Gate dan Supervisor yang ada tetap lulus dengan izin awal; Developer membuat role baru, memberi
  Lihat Logbook, akun role itu hanya melihat Logbook.
- agen-lokasi pytest: endpoint status/aktivasi dengan awan palsu yang ada (`tests/awan_palsu.py`), token salah
  ditolak, sudah aktif ditolak, agen mulai bekerja setelah aktivasi.
- Ujung ke ujung lokal: MacBook sebagai PC SPBE ke `cloud.localhost` (tugas terpisah, memakai `tools/pc_tiruan.py`
  dan `tools/uji_perangkat.sh` di bpt).

## 10. Urutan

1. Hak akses + role Developer + akun Developer pertama (spbe-gate).
2. Agen: mode menunggu + server loopback (agen-lokasi, setelah PR #5).
3. Layar Aktivasi PC (spbe-gate).
4. Simulasi MacBook sebagai PC SPBE.
