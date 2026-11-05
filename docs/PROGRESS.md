# Progress

Newest first. Every entry follows this format:

```markdown
## YYYY-MM-DD · area · title (PR #n / tag)

**1. Result**

- <what changed or now works, one line each>
- Docs: <docs changed, or one sentence why none>

**2. Tests**

| Check             | Result         |
| ----------------- | -------------- |
| `<exact command>` | pass: <counts> |

**3. Needed from you**

- [ ] <concrete action, or "Nothing.">

**4. Next**

- <up to 3 next steps, most important first>

**Decisions** (only when one was made)

- <decision and reason>
```

## 2026-11-05 · web · Skid tank dan truk agen, satu halaman masing-masing

**1. Result**

- Muatan dipecah jadi dua halaman di menu Operasional: Skid tank (`apps/web/src/app/skid-tank/page.tsx`) dan Truk agen (`apps/web/src/app/truk-agen/page.tsx`).
- Skid tank dibuat mirip skid tank Pertamina: tangki putih bergaris biru-merah-hijau, tanda gas mudah terbakar 2.1, pelat UN 23/1075, tulisan LPG dan MUDAH TERBAKAR; isinya terlihat lewat potongan di tengah tangki.
- Truk agen dibuat mirip truk agen gas: kabin kuning, papan AGEN LPG 3 KG di atap, bak berkerangkeng besi berisi tabung bertumpuk.
- Gambar dan bingkainya pindah ke `apps/web/src/components/load/`, dipakai kedua halaman.
- Docs: STATUS.

**2. Tests**

| Check                                                              | Result                                                                                        |
| ------------------------------------------------------------------ | --------------------------------------------------------------------------------------------- |
| `make lint typecheck check-comments dup-check fmt-check web-build` | pass                                                                                          |
| `pnpm exec vitest run --project web`                               | 87 pass, 2 timeout di client-errors (CPU sibuk); diulang sendiri: 3/3 pass                    |
| Cek browser (Chrome headless, build produksi)                      | pass: isi 0/15/60/100%, 0/141/280/560 tabung, ponsel, menu aktif, /muatan 404, 0 error konsol |

**3. Needed from you**

- [ ] Lihat /skid-tank dan /truk-agen; kirim aset logo resmi kalau logo Pertamina mau dipasang.

**4. Next**

- Hubungkan angkanya ke data: isi skid tank dari timbangan atau SPA, jumlah tabung dari LO di gate keluar.

**Decisions**

- Logo dan nama Pertamina tidak digambar (merek dagang); kemiripan cukup dari warna, garis dan tanda bahaya.

## 2026-11-05 · web · Halaman Muatan (gambar ala 3D)

**1. Result**

- Halaman baru Muatan (menu Operasional): skid tank yang terisi sesuai liter yang diatur, dan truk agen dengan tabung LPG 3 kg di baknya sesuai jumlah yang diisi.
- Gambar SVG dengan tampilan 3D miring, tanpa library baru; isi naik dan tabung jatuh dengan animasi (dimatikan bila perangkat meminta gerak dikurangi).
- Tata letak tabung di `apps/web/src/lib/load.ts`: 14 x 10 x 4 = 560 tabung, dimuat dari sisi kabin, lapis demi lapis.
- Docs: STATUS.

**2. Tests**

| Check                                                              | Result                                                              |
| ------------------------------------------------------------------ | ------------------------------------------------------------------- |
| `make lint typecheck check-comments dup-check fmt-check web-build` | pass                                                                |
| `pnpm exec vitest run --project web`                               | pass: 89 tests (3 baru)                                             |
| Cek browser (Chrome headless, build produksi)                      | pass: isi 15/78/100%, 40/141/420/560 tabung, ponsel, 0 error konsol |

**3. Needed from you**

- [ ] Lihat tampilannya; bilang kalau gambar ini mau dipasang di gate keluar atau Proses (jumlah dari data).

**4. Next**

- Pasang gambar di gate keluar (kg diterima, tabung terisi) dan Proses (level bongkar).

## 2026-11-04 · web · Sidebar dan header baru

**1. Result**

- Menu samping seperti referensi di ui-ref (sidebar1/sidebar2): logo + nama SPBE, halaman per kelompok, halaman aktif menyala biru; tombol menciutkan menu jadi ikon. Pilihan itu diingat per perangkat (cookie `sidebar`), dan server langsung merender halaman berikutnya dalam keadaan yang sama, jadi tidak ada loncatan saat halaman dimuat.
- Header putih yang tetap terlihat saat scroll: SPBE dan kelompok halaman, judul, status database dan kamera wajah ("terputus" bila mati), jam WIB dengan tanggal.
- Kelompok halaman ada di `apps/web/src/components/views.tsx`: halaman baru wajib punya kelompok (dicek TypeScript).
- Docs: STATUS.

**2. Tests**

| Check                                                                         | Result                                                                           |
| ----------------------------------------------------------------------------- | -------------------------------------------------------------------------------- |
| `make lint typecheck check-comments dup-check check-docs fmt-check web-build` | pass                                                                             |
| `pnpm exec vitest run --project web`                                          | pass: 86 tests                                                                   |
| Cek browser (Chrome headless, build produksi + edge uji)                      | pass: 15 cek (ciut/lebar, cookie, tanpa loncatan, header sticky, tablet, ponsel) |

**3. Needed from you**

- [ ] Lihat tampilannya dan bilang kalau ada yang mau diubah.

**4. Next**

- Saat digabung dengan T-3: halaman Perusahaan masuk kelompok Data master.

## 2026-11-04 · web · Data ke Next.js (T-2)

**1. Result**

- Route data di `apps/web/src/server` (SQL langsung lewat pg): perusahaan, kendaraan + tag RFID, dokumen, Proses (bongkar, QC + tanda tangan PNG), logbook; path dan JSON sama, halaman tidak berubah.
- FastAPI tinggal proses: modul dokumen, kendaraan, visits dan daftar perusahaan dihapus dari `edge/spbe_edge/api`; baru `GET /api/anpr/plate`, supaya aturan plat tetap satu tempat.
- Batas hari logbook dihitung di Node (Intl), karena Postgres lokal (pgserver, Windows) tidak punya data zona waktu.
- `make test-web-db`: test data web di Postgres asli dengan skema migrasi edge, juga di CI (python.yml).
- Docs: SPEC-EDGE §7 (layanan per baris), ADR 0001, STATUS, ARCHITECTURE, README, CLAUDE.md, DOCS-MAP, TODO.

**2. Tests**

| Check                                                                                           | Result                                                              |
| ----------------------------------------------------------------------------------------------- | ------------------------------------------------------------------- |
| `make test-web-db`                                                                              | pass: 16 tests                                                      |
| `make test-edge`                                                                                | pass: 259 tests                                                     |
| `make test`                                                                                     | fail: 5 test logger template di Windows; 254 lulus                  |
| `make lint typecheck dup-check check-docs check-comments fmt-check check-env-example web-build` | pass                                                                |
| Uji browser (build produksi + edge uji)                                                         | pass: kendaraan, dokumen, gate masuk, bongkar, gate keluar, logbook |

**3. Needed from you**

- [ ] Izin push dan PR (T-1).

**4. Next**

- T-3: fitur pendaftaran yang belum ada.
- T-31: `make e2e` dengan edge uji.

**Decisions**

- Crew tetap di FastAPI: datanya terikat ke template wajah (kunci `FACE_TEMPLATE_KEY`, model wajah aktif, draft wajah).
- Aturan tag EPC (2 baris) ada di web (`epcOf`) dan di lajur edge (`lanes._epc`); aturan plat dipanggil dari FastAPI.

## 2026-11-04 · repo · Adopsi project-template v0.4.0

**1. Result**

- Struktur project-template v0.4.0 (komponen web): pnpm monorepo, `packages/core`, `packages/tooling`, Makefile + `project.mk`, CI template + `.github/workflows/python.yml`, husky, lapisan `.claude`.
- tablet/ jadi `apps/web` (Next.js 16, next-intl, Tailwind 4); teks UI di `apps/web/messages/`; /api diteruskan ke FastAPI proses (port 8001); `make dev` menjalankan keduanya.
- FastAPI tidak lagi menyajikan halaman; aturan file/fungsi template dipenuhi (komponen dan hook dipecah); komentar satu baris.
- 8 commit `dev` yang belum di-push ditulis ulang: Conventional Commits bahasa Inggris, tanpa atribusi AI (isi sama).
- Docs: CLAUDE.md (gabungan template + aturan proyek), README (peta repo, perintah Python), GLOSSARY, ADR 0001, DOCS-MAP, STATUS, TODO.

**2. Tests**

| Check                                                                                  | Result                                                                            |
| -------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| `make check`                                                                           | fail: 5 test logger template gagal di Windows (pemisah path); 251 test lain lulus |
| `make dup-check check-docs check-comments check-workflows check-env-example web-build` | pass: 0 clone, 101 file, 5 key, 13 halaman                                        |
| `make ai-lint`                                                                         | fail: 8 hook test template (os.killpg tidak ada di Windows)                       |
| `pnpm exec commitlint --from ad69b64`                                                  | pass: 8 commit                                                                    |

**3. Needed from you**

- [ ] Izinkan push `dev`, lalu PR chore/adopt-project-template ke `dev` (T-1).
- [ ] Pasang python3.exe dan fnm di laptop (T-4).

**4. Next**

- T-2: data dari FastAPI ke Next.js (SQL langsung).
- T-3: fitur pendaftaran yang belum ada.

**Decisions**

- ADR 0001: ikut project-template; FastAPI hanya untuk proses, halaman dan data di Next.js, skema tetap milik Alembic.

## 2026-11-04 · gate · Gate masuk dan keluar, Proses, Logbook

**1. Result**

- Webcam mati saat tidak dipakai, tombol on/off kamera; halaman Absen dan Daftar terpisah (daftar wajah dulu, baru data).
- Halaman Kendaraan (plat + tag RFID), modal sendiri (bukan pop-up browser), halaman Dokumen (SPA/LO/DO/SPP/BPPK).
- Gate masuk (lane IN): kendaraan, dokumen, wajah awak, checklist, palang simulasi, logbook; kendaraan diblokir, KIR dan SIM kedaluwarsa ditahan (OQ #16).
- Gate keluar (lane OUT): Good Received / Good Issue, visit selesai, dokumen `CONSUMED`; Hitung ulang setelah jumlah tabung beda.
- Halaman Proses (parameter bongkar, QC + tanda tangan) dan Logbook (kejadian per tanggal dan langkahnya).
- Simulasi plat dari foto truk; kamera wajah tampil dari kendaraan datang sampai checklist.
- Repo GitHub delta-anugrah/spbe-gate (`dev` + `main`), branch `core-fitur`.
- Docs: SPEC-EDGE (baris API), SPEC-DATA (`qty_ok`), OPEN_QUESTIONS #11–#16, STATUS, TODO.

**2. Tests**

| Check                                 | Result                                   |
| ------------------------------------- | ---------------------------------------- |
| `edge: ruff, mypy, pytest`            | pass: 282 tests                          |
| `tablet: eslint, tsc, vitest, build`  | pass: 3 tests                            |
| Uji browser di edge uji (foto kamera) | pass: gate masuk/keluar, Proses, Logbook |

**3. Needed from you**

- [ ] Daftarkan AMT dengan wajah untuk skid tank, supaya cek wajah benar-benar mencocokkan.

**4. Next**

- Adopsi project-template, lalu pindahkan data ke Next.js.

**Decisions**

- FastAPI hanya untuk proses (kamera, ANPR, wajah, lajur gate); halaman dan data ke Next.js dengan SQL langsung (pg); skema tetap milik Alembic.
- Kg Good Received skid tank boleh kosong (= SPA), OQ #14; tanda tangan QC sebagai PNG di folder data edge, OQ #15.

## 2026-11-03 · edge · Blueprint, data model, Face ID dan ANPR

**1. Result**

- Blueprint; scaffolding M0; data model M1 (SQLAlchemy, Alembic, repository, enkripsi template wajah, seed).
- Modul wajah M5 (YuNet, SFace, MiniFASNet, quality gate di 112 px) dan modul ANPR M6 (aturan plat Indonesia, OCR, voting).
- API dan tablet wajah + plat; preview lebih lancar, OCR plat ±4× lebih cepat; halaman terpisah dengan sidebar; hapus crew; panel hasil plat; putar/jeda video.
- Docs: blueprint (ARCHITECTURE, TASKS, SPEC-EDGE, SPEC-DATA, SPEC-CENTRAL, OPEN_QUESTIONS).

**2. Tests**

| Check                      | Result |
| -------------------------- | ------ |
| `edge: ruff, mypy, pytest` | pass   |

**3. Needed from you**

- [ ] Nothing.

**4. Next**

- Gate masuk (lane IN) dan halaman pendaftaran.
