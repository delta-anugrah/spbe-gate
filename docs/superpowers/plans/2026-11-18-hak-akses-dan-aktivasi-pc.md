# Hak Akses per Role dan Aktivasi PC: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Role Developer + tabel hak akses yang diatur dari layar (role bisa ditambah), lalu layar Aktivasi PC yang
meneruskan kode sekali pakai ke agen-lokasi lewat loopback.

**Architecture:** Fitur (menu, halaman, pola API) didefinisikan di kode; level per role (`VIEW`/`EDIT`) di tabel
Postgres `role_permissions`, dibaca `allowed()` di proxy dengan cache proses yang dibuang saat simpan. Developer
berhak penuh di kode. Agen-lokasi berjalan sejak awal dalam mode menunggu dan membuka `127.0.0.1:8472`; route
server Next `/api/pc/*` memanggilnya dengan token serah.

**Tech Stack:** Next.js (App Router, `proxy.ts`), TypeScript, zod, pg, @node-rs/argon2, next-intl, vitest (+ `*.int.test.ts`
dengan Postgres), Playwright; Alembic/SQLAlchemy (edge); Python 3.11 stdlib `http.server` (agen); `jsqr` (baru).

**Spec:** `docs/superpowers/specs/2026-11-18-hak-akses-dan-aktivasi-pc-design.md`

## Global Constraints

- Role bawaan: `DEVELOPER` "Developer" awalan `DEV`, `SITE_SUPERVISOR` "Supervisor" `SPV`, `GATE_KEEPER` "Petugas Gate" `GK`.
- Level: tidak ada baris = Tidak ada; `VIEW` = halaman + API GET fitur; `EDIT` = VIEW + API tulis fitur.
- Developer: semua fitur EDIT di kode, kolomnya terkunci; fitur `hak-akses`, `peran`, `aktivasi-pc` hanya Developer.
- Ganti role akun: hanya Developer. Buat akun Developer: hanya Developer. Non-Developer dengan EDIT `petugas` hanya
  boleh memberi role yang tiap fiturnya ≤ levelnya sendiri.
- Minimal satu Developer aktif selalu ada.
- Role bawaan tidak bisa dihapus; role buatan hanya bila tidak ada baris `users` (aktif atau nonaktif) memakainya.
- `SUPERVISOR_PIN` default `123456` untuk sekarang (TODO sebelum produksi: per PC atau hapus).
- Akun Developer pertama dibuat lokal saat setup, PIN lewat prompt tersembunyi, tidak lewat argumen/env/berkas.
- Pengguna tidak pernah melihat error teknis: semua penolakan `detail.reason` → teks `messages/id.json` + `en.json`;
  tak terduga → "Terjadi kesalahan. Coba lagi; bila masih gagal, hubungi tim nexio."
- Kunci rahasia PC hanya dibuat dan dibaca agen; proses web tidak pernah menyentuh `/etc/perta-pas`.
- Next dan edge satu user Linux; Next membaca salinan serah-token edge (`serah.token_file`, 0600).
- Agen hanya mendengarkan di loopback. Tanpa em dash di teks UI dan docs.
- Ikuti `CLAUDE.md`, `docs/CODING-STANDARD.md`, pola tes repo; docs (STATUS, PROGRESS, TODO, README) ikut di task yang mengubah perilakunya.

## Review Focus

- Awalan kode role buatan bentrok dengan yang ada (`SPV`, atau huruf kecil) → ditolak "Awalan kode sudah dipakai role lain." (Task 4)
- Role buatan yang hanya dipakai akun nonaktif → tetap tidak bisa dihapus (FK), pesan "Role ini masih dipakai N akun." (Task 4)
- Agen mati atau lambat (cloud tidak menjawab) → web menunggu ≤ 45 s lalu "Agen lokasi tidak berjalan di PC ini. Hubungi tim nexio."; tidak pernah 500 mentah. (Task 9)
- Kode diketik `abcd efgh-ijkl` atau QR berisi URL → dirapikan ke `ABCD-EFGH-IJKL`. (Task 10)
- Klik Aktivasi dua kali cepat → aktivasi kedua ditolak "sedang berjalan" atau "sudah aktif", identitas tidak tertimpa. (Task 8)

---

### Task 1: Tabel roles, role_permissions, audit_akses

**Files:**

- Create: `edge/migrations/versions/0005_hak_akses.py`
- Modify: `edge/spbe_edge/db/models.py` (`User` dan model baru)
- Test: `edge/tests/test_migrasi_hak_akses.py`

**Interfaces:**

- Produces: tabel `roles(code text PK, name text NOT NULL, built_in bool NOT NULL, code_prefix text UNIQUE NOT NULL, created_at timestamptz)`,
  `role_permissions(role text FK roles ON DELETE CASCADE, feature text, level text CHECK IN ('VIEW','EDIT'), PK(role, feature))`,
  `audit_akses(id uuid PK, at timestamptz, by uuid, action text, detail jsonb)`;
  `users.role` FK ke `roles.code` (constraint `one_of` lama dibuang).

- [ ] **Step 1: Tes** `test_hak_akses_awal`: setelah upgrade, `roles` berisi tepat tiga baris global constraint;
      `role_permissions` Supervisor = EDIT untuk setiap kode fitur di Task 2 kecuali tiga fitur Developer; Petugas Gate =
      `gate` EDIT, `gate-langsung` EDIT, `proses` EDIT, `logbook` VIEW, `uji-wajah` EDIT (face verify + kamera), `plat` EDIT (ANPR)
      plus VIEW pada fitur data yang API GET-nya ia pakai hari ini (`kendaraan`, `perusahaan`, `dokumen`); insert user
      dengan role `ADMIN` gagal FK; downgrade mengembalikan constraint lama.
- [ ] **Step 2:** `cd edge && uv run pytest tests/test_migrasi_hak_akses.py -v` → FAIL (tabel tidak ada).
- [ ] **Step 3:** Tulis migrasi 0005 (Revises 0004). Sebelum FK: bila ada baris `users` dengan role ADMIN/HQ/REGION,
      migrasi berhenti dengan pesan jelas (jangan hapus data). Daftar kode fitur di-hardcode di migrasi (salinan Task 2).
- [ ] **Step 4:** Tes PASS, dan seluruh `uv run pytest` edge tetap hijau.
- [ ] **Step 5:** Commit `feat(edge): roles, role permissions and access audit tables`.

### Task 2: Registri fitur dan `allowed()` dari DB

**Files:**

- Create: `apps/web/src/lib/features.ts`, `apps/web/src/server/permissions.ts`
- Modify: `apps/web/src/server/access.ts`, `apps/web/src/server/auth-gate.ts`, `apps/web/src/server/staff.ts`,
  `apps/web/src/server/session.ts`, `apps/web/src/lib/api.ts`; Delete: `apps/web/src/lib/pages.ts`
- Test: `apps/web/src/server/access.test.ts` (ditulis ulang), `apps/web/src/server/permissions.int.test.ts`

**Interfaces:**

- Produces:
  - `type Level = "VIEW" | "EDIT"`; `type Feature = { code: string; menu: string | null; pages: string[]; read: RegExp[]; write: RegExp[]; developerOnly?: true }`;
    `FEATURES: readonly Feature[]` dengan kode: `gate, gate-langsung, proses, logbook, skid-tank, truk-agen, uji-wajah, daftar-wajah, plat, perusahaan, kendaraan, dokumen, petugas, hak-akses, peran, aktivasi-pc`.
  - `ALWAYS_PAGES = ["/", "/akun"]`, `ALWAYS_API = [/^\/api\/auth\/(me|logout|pin)$/]`.
  - `type Grants = Record<string, Level>` (fitur → level untuk satu role).
  - `grantsOf(q: Queryable, role: string): Promise<Grants>` (DEVELOPER → semua EDIT tanpa query), `clearGrantsCache(): void`.
  - `allowed(role: string, grants: Grants, method: string, path: string): boolean` (murni, tanpa DB).
  - `StaffRole` jadi `string`; sesi `role: z.string().regex(/^[A-Z][A-Z_]{1,31}$/)`.
  - `IN_SERVICE` = `deleted_at IS NULL AND role IN (SELECT code FROM roles)`.

- [ ] **Step 1: Tes unit** `access.test.ts`: dengan grants Petugas Gate awal, semua `expect` di file lama tetap sama
      hasilnya (salin kasusnya: lanes, qc, face verify, GET vehicles, `/gate`, `/akun`, PUT pin = true;
      `SUPERVISORS_ONLY` = false). Tambah: `allowed("DEVELOPER", {}, "POST", "/api/roles")` true; role dengan
      `{logbook: "VIEW"}` → `GET /logbook` true, `GET /api/logbook` true, `POST /api/visits/x/qc` false; API yang tidak
      dimiliki fitur mana pun (`GET /api/rahasia`) false untuk non-Developer; fitur `developerOnly` false walau grants berisi EDIT.
- [ ] **Step 2:** `pnpm --filter web vitest run src/server/access.test.ts` → FAIL.
- [ ] **Step 3:** Isi `FEATURES` dengan memetakan setiap route `app/api/**` dan setiap pola `GATE_KEEPER_WRITES` lama ke
      satu fitur; tulis `allowed`, `grantsOf` (cache `Map<role, Grants>`), ganti `auth-gate.ts` agar memanggil
      `grantsOf` lalu `allowed` untuk halaman dan API. Redirect halaman terlarang ke halaman pertama yang boleh dilihat
      (bukan selalu `/gate`).
- [ ] **Step 4: Tes int** `permissions.int.test.ts`: ubah baris `role_permissions` + `clearGrantsCache()` → `grantsOf`
      berikutnya melihat nilai baru; role tak dikenal → `{}`.
- [ ] **Step 5:** `pnpm --filter web vitest run` dan `pnpm --filter web test:int` (nama skrip lihat `package.json`) PASS; e2e `pnpm e2e` PASS.
- [ ] **Step 6:** Commit `feat(web): permissions from the roles table`.

### Task 3: Menu mengikuti hak akses

**Files:**

- Modify: `apps/web/src/components/views.tsx`, `apps/web/src/components/shell.tsx`, route `app/api/auth/me`
- Test: `apps/web/src/components/shell.test.tsx` (atau int test `/api/auth/me` bila komponen tidak dites di repo)

**Interfaces:**

- Consumes: `FEATURES`, `grantsOf` (Task 2).
- Produces: `GET /api/auth/me` → `Staff & { grants: Grants; roleName: string }`; tiap `VIEWS[i]` punya `feature: string`;
  grup baru `"developer"` (Hak Akses `/developer/hak-akses`, Peran `/developer/peran`, Aktivasi PC `/developer/aktivasi-pc`).

- [ ] **Step 1: Tes:** staff dengan grants `{logbook: "VIEW"}` melihat menu Logbook saja (plus Beranda); Developer melihat grup Developer.
- [ ] **Step 2:** Jalankan → FAIL.
- [ ] **Step 3:** `mayOpen(staff, view)` = Developer atau `staff.grants[view.feature]` ada; nama role di header dari `roleName`.
- [ ] **Step 4:** PASS + e2e.
- [ ] **Step 5:** Commit `feat(web): sidebar follows the role's grants`.

### Task 4: API role dan tabel hak akses

**Files:**

- Create: `apps/web/src/server/roles.ts`, `apps/web/src/app/api/roles/route.ts`, `apps/web/src/app/api/roles/[code]/route.ts`, `apps/web/src/app/api/permissions/route.ts`
- Test: `apps/web/src/server/roles.int.test.ts`

**Interfaces:**

- Consumes: `FEATURES`, `clearGrantsCache` (Task 2), tabel Task 1.
- Produces:
  - `listRoles(q): Promise<{ code; name; builtIn; codePrefix; staffCount }[]>`
  - `createRole(pool, by: string, input: { name: string; codePrefix: string; copyFrom?: string }): Promise<Role>` (kode dari nama: huruf besar, spasi → `_`)
  - `renameRole(pool, by, code, name)`, `deleteRole(pool, by, code)`
  - `matrix(q): Promise<{ features: {code; locked: boolean}[]; roles: {code; name; locked: boolean}[]; grants: Record<string, Grants> }>`
  - `saveMatrix(pool, by, changes: { role: string; feature: string; level: Level | null }[]): Promise<void>` (satu transaksi, lalu `clearGrantsCache()`; satu baris `audit_akses` per perubahan)
  - Reason baru: `ROLE_PREFIX_TAKEN`, `ROLE_NAME_TAKEN`, `ROLE_IN_USE` (dengan `count`), `ROLE_BUILT_IN`, `FEATURE_LOCKED`, `ROLE_LOCKED`.

- [ ] **Step 1: Tes int:** createRole `{name: "Admin SPBE", codePrefix: "ADM", copyFrom: "GATE_KEEPER"}` → kode `ADMIN_SPBE`, grants sama dengan Petugas Gate;
      prefix `spv` → `ROLE_PREFIX_TAKEN` (dibandingkan huruf besar); prefix di luar `/^[A-Z]{2,4}$/` setelah upper → 422;
      deleteRole bawaan → `ROLE_BUILT_IN`; deleteRole dengan satu user nonaktif → `ROLE_IN_USE` count 1;
      saveMatrix pada kolom DEVELOPER atau fitur `hak-akses` → `FEATURE_LOCKED`/`ROLE_LOCKED`, tidak ada yang tersimpan;
      saveMatrix sukses → `grantsOf` langsung berubah dan `audit_akses` bertambah.
- [ ] **Step 2:** FAIL. **Step 3:** Implementasi; route memakai `respond`/`body` dari `server/http.ts` seperti `api/staff/route.ts`.
- [ ] **Step 4:** Masukkan route baru ke fitur `peran` (roles) dan `hak-akses` (permissions) di `FEATURES`. PASS.
- [ ] **Step 5:** Commit `feat(web): roles and permission matrix API`.

### Task 5: Aturan akun: role, Developer terakhir, Ganti role

**Files:**

- Modify: `apps/web/src/server/staff-admin.ts`, `apps/web/src/app/api/staff/route.ts`, `apps/web/src/app/api/staff/[id]/route.ts`
- Create: `apps/web/src/app/api/staff/[id]/role/route.ts`
- Modify: `packages/core/src/config/project-schema.ts` (`SUPERVISOR_PIN` default `"123456"`), `.env.example`, `README.md:92`, `docs/STATUS.md`, `docs/TODO.md`
- Test: `apps/web/src/server/staff-admin.int.test.ts`, `apps/web/src/server/sign-in.int.test.ts`

**Interfaces:**

- Consumes: `grantsOf` (Task 2), `roles` (Task 1).
- Produces: `createStaff(pool, by: string, input)` (role = string; awalan dari `roles.code_prefix`);
  `changeRole(pool, by: string, id: string, role: string): Promise<Staff>`; `deactivateStaff` menolak Developer aktif terakhir;
  `listStaff` mengembalikan `roleName`; reason `ROLE_NOT_ALLOWED`, `LAST_DEVELOPER`, `ROLE_UNKNOWN`.

- [ ] **Step 1: Tes int:** Supervisor membuat Developer → `ROLE_NOT_ALLOWED`; role `{petugas: EDIT, logbook: EDIT}` membuat akun Supervisor → `ROLE_NOT_ALLOWED`; membuat akun role buatan `{logbook: VIEW}` → OK; membuat akun role buatan `{logbook: EDIT, petugas: EDIT}` → OK (sama, tidak melebihi); membuat akun Petugas Gate (punya `gate` EDIT yang tidak ia punya) → `ROLE_NOT_ALLOWED`;
      Developer membuat role buatan `ADMIN_SPBE` → kode `ADM-001`; `changeRole` oleh Supervisor → `ROLE_NOT_ALLOWED`, oleh Developer → OK dan `audit_akses` bertambah;
      menonaktifkan / changeRole Developer aktif terakhir → `LAST_DEVELOPER`; sign-in: tanpa env, `SUPERVISOR_PIN` default membuat `SPV-001` dengan PIN `123456`.
- [ ] **Step 2:** FAIL. **Step 3:** Implementasi. Pemeriksaan "≤": untuk setiap fitur, level role tujuan ≤ level pemberi (`EDIT` > `VIEW` > tidak ada).
- [ ] **Step 4:** PASS. Docs: README, STATUS, TODO (baris TODO "SUPERVISOR_PIN 123456: ganti per PC atau hapus sebelum produksi").
- [ ] **Step 5:** Commit `feat(web): staff role rules, change role, last developer`.

### Task 6: Layar Hak Akses, Peran, dan Petugas

**Files:**

- Create: `apps/web/src/app/developer/hak-akses/page.tsx` (+ `_parts/`), `apps/web/src/app/developer/peran/page.tsx` (+ `_parts/`)
- Modify: `apps/web/src/app/petugas/_parts/add-staff.tsx`, `staff-list.tsx`, `staff-actions.ts`, `apps/web/src/lib/api.ts`, `apps/web/messages/id.json`, `en.json`
- Test: `e2e/hak-akses.spec.ts`

**Interfaces:**

- Consumes: API Task 4 dan 5.
- Produces: klien `edge.roles()`, `edge.createRole()`, `edge.renameRole()`, `edge.deleteRole()`, `edge.matrix()`, `edge.saveMatrix()`, `edge.changeStaffRole(id, role)`.

- [ ] **Step 1: e2e:** sebagai Developer, buat role "Admin SPBE" awalan ADM, beri Lihat Logbook, simpan ("Simpan 1 perubahan"), buat akun role itu, login sebagai akun itu → menu hanya Beranda dan Logbook, `/petugas` dialihkan;
      sebagai Supervisor, menu Developer tidak tampil dan aksi "Ganti role" tidak ada; hapus role yang masih dipakai → pesan "Role ini masih dipakai 1 akun. Pindahkan akunnya dulu."
- [ ] **Step 2:** FAIL. **Step 3:** Bangun layar dengan komponen yang ada (`data-table`, `form-dialog`, `row-menu`, `error-notice`). Sel terkunci tampil dengan ikon gembok dan tidak bisa diubah. Pesan di 5.5 spec ke `messages/*.json`.
- [ ] **Step 4:** e2e + `pnpm --filter web lint` + typecheck PASS.
- [ ] **Step 5:** Commit `feat(web): permission, role and staff screens`.

### Task 7: Akun Developer pertama saat setup

**Files:**

- Create: `apps/web/scripts/developer-pertama.mjs`
- Modify: `Makefile` atau `project.mk` (target `developer`), `README.md`, `docs/STATUS.md`
- Test: `apps/web/scripts/developer-pertama.test.ts`

**Interfaces:**

- Produces: `make developer` → menanyakan Nama, PIN, Ulangi PIN (tersembunyi, 4-8 angka); membuat `DEV-001` (atau berikutnya); menolak bila sudah ada Developer aktif ("Developer sudah ada. Tambah Developer berikutnya dari halaman Petugas.").
  Fungsi yang dites: `buatDeveloper(pool, nama: string, pin: string): Promise<{ code: string }>`.

- [ ] **Step 1: Tes:** buatDeveloper pertama → `DEV-001`; kedua → error pesan di atas; PIN `12ab` → ditolak.
- [ ] **Step 2:** FAIL. **Step 3:** Implementasi (pg + @node-rs/argon2, `DATABASE_URL` dari config yang sama dengan web, prompt tanpa echo lewat `readline` dengan output dibisukan). Pesan terminal formal, tanpa "lu/gua".
- [ ] **Step 4:** PASS; coba manual sekali di DB dev.
- [ ] **Step 5:** Commit `feat(setup): first developer account by prompt`.

### Task 8 (repo agen-lokasi, branch dari `feat/agen-spbe`): mode menunggu + server loopback

**Files:**

- Create: `agen/loket.py` (server `127.0.0.1:8472`)
- Modify: `agen/jalan.py`, `agen/aktivasi.py`, `agen/__main__.py`, `install.sh`, `packaging/agen-lokasi.service`, `README.md`, `docs/runbook-aktivasi.md`
- Test: `tests/test_loket.py`, `tests/test_jalan.py`

**Interfaces:**

- Consumes: `aktivasi(kode, jenis, url, ca, rahasia, ganti) -> Identitas`, `AktivasiGagal`, `rahasia.ada/muat`.
- Produces:
  - Berkas `/etc/perta-pas/pasang.json` `{"server": "https://mesin.<domain>", "ca_server": null, "port_loket": 8472}` ditulis `install.sh --url <server> [--ca-server <berkas>]`.
  - `GET /agen/v1/status` → 200 `{"aktif": bool, "nama": str|null, "server": str, "sertifikat_sampai": iso|null, "lapor_terakhir": iso|null, "antrian": int, "alarm": [str]}`.
  - `POST /agen/v1/aktivasi` `{"kode": str}` → 200 `{"nama", "sertifikat_sampai"}`; 409 `{"alasan": "Perangkat ini sudah diaktivasi (PL-...)."}`; 409 `{"alasan": "Aktivasi sedang berjalan."}`; 422 `{"alasan": <teks AktivasiGagal>}`; 429 lokal (5 per 10 menit).
  - Keduanya butuh `Authorization: Bearer <isi serah-token>` (bandingkan `hmac.compare_digest`), selain itu 401 tanpa isi.
  - `AktivasiGagal` membedakan 403 ber-ID: bila badan jawaban bpt memuat "ID <id>", teks jadi "Ditolak oleh server. ID <id>. Berikan ID ini ke tim nexio."; selain itu teks kode-tidak-sah yang ada.

- [ ] **Step 1: Tes** `test_loket.py` (pakai `tests/awan_palsu.py`): token salah → 401; status sebelum aktivasi `aktif: false`; aktivasi sukses → status `aktif: true` dan `jalan` mulai kirim/lapor tanpa restart (`test_jalan.py`); aktivasi kedua → 409; dua POST paralel → satu 200 satu 409 "sedang berjalan"; 6 percobaan gagal dalam 10 menit → 429; server hanya bind `127.0.0.1`.
- [ ] **Step 2:** `.venv/bin/python -m pytest -q` → FAIL.
- [ ] **Step 3:** `jalan()` tanpa identitas: jalankan loket, tunggu event "teraktivasi", lalu masuk loop biasa. Service: hapus `ConditionPathExists`. Kunci `threading.Lock` (non-blocking) untuk aktivasi. Pesan 403 ber-ID dari bentuk jawaban bpt `perangkat.aktivasi` (cek `bpt/bpt/perangkat.py`).
- [ ] **Step 4:** Seluruh pytest PASS. Docs: README dan runbook (aktivasi lewat layar spbe-gate; CLI sebagai cadangan).
- [ ] **Step 5:** Commit `feat(agen): waiting mode and loopback activation endpoint`; PR ke `main` setelah PR #5 merge (atau di atasnya).

### Task 9: Route `/api/pc` di web

**Files:**

- Create: `apps/web/src/server/agen.ts`, `apps/web/src/app/api/pc/status/route.ts`, `apps/web/src/app/api/pc/aktivasi/route.ts`
- Modify: `packages/core/src/config/project-schema.ts` (`AGEN_URL` default `http://127.0.0.1:8472`, `AGEN_TOKEN_FILE` default `""`), `.env.example`, `apps/web/src/lib/features.ts` (fitur `aktivasi-pc` read/write)
- Test: `apps/web/src/server/agen.test.ts`

**Interfaces:**

- Consumes: kontrak loket Task 8.
- Produces: `agenStatus(): Promise<AgenStatus>`, `agenAktivasi(kode: string): Promise<{ nama: string; sertifikatSampai: string }>`;
  reason `AGEN_DOWN` (tak terhubung, timeout 45 s, token tidak terbaca), `ACTIVATION_FAILED` dengan `message` = `alasan` agen, `ACTIVATION_BUSY` (409/429).

- [ ] **Step 1: Tes** (server HTTP palsu lokal): agen mati → `AGEN_DOWN`; agen menjawab 422 alasan X → `ACTIVATION_FAILED` message X; jawaban bukan JSON → `AGEN_DOWN`; token file kosong/tidak ada → `AGEN_DOWN`; timeout dipotong di 45 s (pakai clock/abort palsu).
- [ ] **Step 2:** FAIL. **Step 3:** Implementasi dengan `fetch` + `AbortSignal.timeout(45_000)`; token dibaca tiap panggilan dari `AGEN_TOKEN_FILE`.
- [ ] **Step 4:** PASS. **Step 5:** Commit `feat(web): pc activation routes to the local agent`.

### Task 10: Layar Aktivasi PC + Foto QR

**Files:**

- Create: `apps/web/src/app/developer/aktivasi-pc/page.tsx` (+ `_parts/`), `apps/web/src/lib/kode-aktivasi.ts`
- Modify: `apps/web/package.json` (`jsqr`), `messages/id.json`, `en.json`, `docs/STATUS.md`, `docs/TODO.md` (T-41 menyebut HTTPS LAN untuk kamera live)
- Test: `apps/web/src/lib/kode-aktivasi.test.ts`, `e2e/aktivasi-pc.spec.ts` (agen palsu)

**Interfaces:**

- Consumes: `/api/pc/status`, `/api/pc/aktivasi` (Task 9).
- Produces: `rapikanKode(teks: string): string | null` (ambil 12 huruf/angka dari teks atau URL, kembalikan `XXXX-XXXX-XXXX` huruf besar, null bila bukan 12);
  `bacaQr(file: File): Promise<string | null>` (gambar diperkecil ke sisi ≤ 1280 px di canvas, lalu `jsqr`).

- [ ] **Step 1: Tes unit:** `rapikanKode("abcd efgh-ijkl")` → `"ABCD-EFGH-IJKL"`; URL `https://x/aktivasi?kode=ABCD-EFGH-IJKL` → kode itu; `"ABC"` → null. Builder cek format kode asli bpt (`perangkat.tambah`) dan sesuaikan panjang/alfabetnya bila beda.
- [ ] **Step 2:** FAIL. **Step 3:** Layar sesuai sketsa 6.3 spec: status, kolom kode, tombol "Foto QR" (`<input type="file" accept="image/*" capture="environment">`), tombol Aktivasi (nonaktif saat berjalan); sesudah aktif tampil nama PC, sertifikat sampai, lapor terakhir, antrian, alarm. QR gagal: "QR tidak terbaca. Coba foto lebih dekat atau ketik kodenya."
- [ ] **Step 4: e2e** dengan agen palsu: belum aktif → ketik kode → "Aktif sebagai PL-00012"; agen mati → pesan AGEN_DOWN; Supervisor tidak bisa membuka `/developer/aktivasi-pc`.
- [ ] **Step 5:** Semua tes + lint PASS. Commit `feat(web): pc activation screen with QR photo`.
