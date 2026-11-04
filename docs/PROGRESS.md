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
