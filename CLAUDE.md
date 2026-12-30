# spbe-gate

## 1. What this is

SPBE Gate: gate otomatis untuk SPBE (Stasiun Pengisian Bulk Elpiji). Setiap kendaraan yang masuk/keluar divalidasi otomatis: **plat (ANPR) + tag RFID + wajah awak + dokumen aktif**. Semua kejadian tercatat (menggantikan logbook manual), lalu disinkron ke server pusat untuk dashboard dan ERP.

A monorepo made from project-template (component: web). The TypeScript rules live in `docs/CODING-STANDARD.md`; the Python services (edge, central/api) keep their own tooling (uv, ruff, mypy, pytest).

Baca dulu: `docs/ARCHITECTURE.md` (sistem), `docs/TASKS.md` (kerjakan HANYA milestone yang diminta), spec yang relevan (`docs/SPEC-EDGE.md`, `docs/SPEC-DATA.md`, `docs/SPEC-CENTRAL.md`).

## 2. How to answer

- Answer in the user's language, direct and to the point.
- Use an analogy when something is complex.

## 3. Commands

- `make doctor`, `make setup`: check local tools, then install dependencies (web, plus edge and models outside CI). Daily: `make up`, `down`, `status`, `logs`, `reset` (web + edge + local Postgres in the background via `tools/stack.py`; `make up`, `dev` and `prod` run `make db-ready` first, which starts the local Postgres and stops there if it fails; `make up` serves a production build of the web app through `make prod`, so run `make down` and `make up` again after a web change, or `make up DEV=1` / `make dev` for live reload; `reset` deletes the .devdata folder after asking; docs/DEVELOPMENT.md "Run it on your computer"). Once after `make up`, `make developer` makes the first Developer account (asks Nama and PIN, needs a terminal). A production PC SPBE: `sudo bash setup-pc-spbe.run` (one file from `deploy/pc-spbe/bundle.sh`, it runs `deploy/pc-spbe/pasang.sh`) (asks lanes and devices, then runs agen-lokasi's installer and) `sudo deploy/pc-spbe/install.sh` (systemd, Site and lanes from the activation via `python -m spbe_edge.provision`, the device network and tablet hotspot via `deploy/pc-spbe/jaringan.sh`, the lock-down and the team's SSH keys (`deploy/pc-spbe/ssh-tim.pub`) via `deploy/pc-spbe/kunci.sh`; deploy/pc-spbe/README.md). On an installed PC, `spbe-gate` (`deploy/pc-spbe/spbe-gate`) holds the short commands: cek, status, restart, log, sertifikat, ip, cari-kamera, palang, versi, update <file.run>. Updates from the cloud (agen-lokasi's updater, T-63): `install.sh --perbarui-bangun <v>` / `--perbarui-pasang <v>` / `--perbarui-kembali` run from the new bundle, the installed app folder (and Node) become links into a release folder after the first swap, `cek.sh --mesin`, the lane hold `POST /api/v1/maintenance-hold`; a vX.Y.Z tag on `dev` runs `.github/workflows/rilis.yml` (draft release with manifest.json from `tools/manifest.py`, secret `AGEN_LOKASI_TOKEN`), signed offline with `tools/tanda.py` (deploy/pc-spbe/README.md "Update from the cloud").
- `make check`: the gate. Run it before saying a task is done.
- `make ci`: what CI runs (needs Docker).
- `make test`: unit tests, with the coverage gate (80% lines, 75% branches for `packages/core/src`).
- `make ai-lint`: check the Claude files (agents, skills, hooks, settings).
- `make check-env-example`: check `.env.example` lists exactly the config keys; `make test-hooks`: run the hook tests.
- `make dev`: start the web app and the edge's processing service at once.
- `make web-dev`, `make web-build`: the web app in watch mode, and a production build (`make check` runs it).
- `make e2e`: Playwright against a production build, desktop and mobile; `make check` and `make ci` do not run it, so run it when a user flow changes. Install the browser once with `pnpm exec playwright install chromium`. With the edge installed it prepares its own Postgres in e2e/.pgtest (created on the first run); without the edge, or with `make e2e E2E_DB=`, the signed-in specs (`DB_SPECS` in `playwright.config.ts`: `hak-akses`, `aktivasi-pc`, `setelan-gate`, `logbook`, `tablet`, `status-alat`, `kendaraan`, `dokumen-gate`, `gate-mode`, `palang-darurat`, `pilih-truk`, `belajar`, `daftar-wajah`, `koneksi`, `wajah-gagal`; `aktivasi-pc`, `tablet` and the last eight desktop only) are left out. Every web server in the run talks to `e2e/fake-agent.ts` as both agen-lokasi and the edge process (`EDGE_PROCESS_URL`: it answers the plate check, the update card's GET and POST pembaruan routes and Palang Darurat's barrier routes, any other `/api/v1/*` path 502), so a dev edge left running never makes a spec pass locally. CI runs all of them in the e2e job of `.github/workflows/python.yml`. Specs live in `e2e/` and import `test` from `e2e/fixtures.ts` (template-owned), whose page guard fails a test on a console error or a failed request and blocks other origins; focused or skipped tests (`only`, `skip`) and `waitForTimeout` fail lint.
- `make help`: list every target.
- Python services (edge, central/api) and the web data tests, from `project.mk`: `make edge-install`, `make test-edge`, `make test-web-db`, `make edge-dev`, `make models`, `make central-install`, `make test-central` (see `docs/DEVELOPMENT.md`). `make models` pins torch 2.15.0: 2.16 refuses MiniFASNet's legacy .pth weights with `weights_only=True`.

## 4. Rules

- MAINT-7: docs change with the code (`docs/DOCS-MAP.md`).
- MAINT-8: comments only where the why is not obvious, one line max.
- MAINT-9: SOLID, one responsibility per module and function.
- MAINT-10: DRY, one source of truth.
- GIT-1: Conventional Commits in English, no AI attribution anywhere.
- GIT-2: branches are named `<type>/<kebab>`.
- SEC-1: validate every external input with a schema at the edge.
- Skills: when a procedure is complex, has many steps, or comes up a second time, capture it right away as a skill in `.claude/skills/<name>/SKILL.md` with the `write-skill` skill, and name it in the final report. Generic skills go in `docs/TODO.md` as "move to template".

### Conventions (proyek)

- Python: type hints wajib, `ruff` + `mypy --strict` untuk `edge/spbe_edge/orchestrator/`, `edge/spbe_edge/vision/`, `edge/spbe_edge/sync/`. Async di semua I/O. Logging via modul `logging` standar (`logging.getLogger(__name__)`). Config via pydantic-settings.
- TypeScript (web, dashboard): `strict: true`, zod untuk validasi input.
- Semua timestamp UTC ISO-8601 di data; tampilkan WIB di UI.
- Semua event punya `event_id` UUIDv7 (idempotent saat sync).
- Unit: tekanan kg/cm², suhu °C, level %, berat kg.
- Kode & identifier bahasa Inggris; teks UI bahasa Indonesia.
- Setiap device punya interface di `edge/spbe_edge/devices/base.py` + implementasi `sim`. Test TIDAK boleh butuh hardware.
- Pembagian: FastAPI (`edge/`) hanya untuk proses (kamera, ANPR, wajah, lajur gate, sync); halaman dan data (master data, dokumen, Proses, logbook) di Next.js (`apps/web`), SQL langsung ke Postgres yang sama. Skema dan migrasi tetap milik Alembic (`edge/migrations/`).

### Hard rules (proyek)

1. **Lisensi**: dependency produksi hanya yang aman komersial:
   - ✅ OpenCV (YuNet, SFace), onnxruntime, MiniFASNet (Silent-Face, Apache-2.0), PaddleOCR, YOLOX
   - ❌ JANGAN masukkan `ultralytics` (AGPL) atau model pretrained `insightface` ke dependency produksi. Boleh hanya di `tools/benchmark/` sebagai optional extra `[benchmark]`.
2. **Data wajah** = data biometrik (UU 27/2022 PDP). Simpan **embedding terenkripsi** (AES-256-GCM, key dari env `FACE_TEMPLATE_KEY`), bukan foto mentah. Foto enrollment dihapus setelah embedding dibuat kecuali `face.keep_enrollment_photos: true`. Jangan log embedding atau foto wajah. Pengecualian: satu foto bukti wajah per lintasan saat cocok (T-66, 90 hari, wajib DPIA sebelum pilot), dan satu foto per scan wajah yang gagal (Abel 2026-12-30, `edge/spbe_edge/face_failures.py`): di PC 7 hari, nama file tanpa identitas, hanya Developer yang bisa melihat, tidak pernah ke log; dikirim agen-lokasi ke cloud (Abel 2026-12-30), tersimpan 30 hari di sana untuk peran yang diizinkan System Manager, tanpa nama, plat, atau embedding (wajib DPIA).
3. **Safety palang**: palang tidak boleh menutup saat loop detector `occupied`. Logic ini ada di orchestrator DAN dicek ulang di driver IO.
4. Edge harus **tetap jalan offline** dari pusat (cache master data + outbox).
5. Jangan ubah spec di `docs/` diam-diam. Kalau spec ambigu atau salah, tulis pertanyaan di `docs/OPEN_QUESTIONS.md` dan pilih asumsi paling aman, sebutkan di ringkasan.

### Workflow per milestone

Baca task di `docs/TASKS.md`; orchestrator/sync: test/skenario dulu; `make check` + `make test-edge` / `make test-web-db` / `make test-central` sampai hijau; centang task; lapor dengan format bagian 8 (yang dibuat, asumsi, yang belum). Branch `<type>/<kebab>` dari `dev`, PR ke `dev`; `main` hanya dari `dev` lewat PR.

## 5. Never do

- Push, tag, release, promote, roll back, `ssh` or `scp` without the owner's go-ahead (the guard asks).
- Force-push in any form, `git reset --hard`, `git diff --output`, `git diff --no-index`.
- `docker compose down -v` or any destructive `rm` (`rm -rf /`, `~`, `.`, `*`).
- Read or edit env files (all except `.env.example`), `*.pem`, `*.key`, `~/.ssh`, `~/.aws`.
- Hand-edit lockfiles, generated files or applied migrations.
- Add an MCP server config or turn on all project MCP servers.

## 6. Traps

- 2026-10-27: a deny rule beats an allow rule in settings.json, so never add a broad `.env.*` deny.
- 2026-11-04: on Windows the Claude hooks and `make test-hooks` call `python3`; Windows only ships `python`, so a `python3` command (shim) must be on PATH, or the hooks do not run.
- 2026-11-04: when pytest or another session's checks load the CPU, 2 eslint tests in `packages/tooling/` and the client-errors route tests time out during `make test`; re-run them alone before debugging.
- 2026-11-04: open the dev pages at `localhost`, not 127.0.0.1: Next dev blocks its dev resources (HMR, fonts) for another origin, so the page's JavaScript never runs and its lists stay empty.

## 7. When to read what

- `kickoff`: first session of a new project.
- `verify`: before claiming a task works (quick or full).
- `pre-pr`: before opening a PR.
- `handoff`: when the session is long, to write the PROGRESS entry and the next-session prompt.
- `write-adr`: a decision with lasting impact.
- `new-module`: scaffold a new module.
- `new-worktree`: a second Claude session on this repo, in its own folder and branch.
- `setup-pc-spbe`: walk the from-zero checklist in deploy/pc-spbe/README.md (BIOS, Ubuntu Server, the installer, a reinstall that keeps the hotspot password): build the installer, then install, activate and check a PC SPBE and its tablet (devices on 10.43.0.x, tablet on the PC's hotspot), then install the app on the tablet (PWA) and from it add the RFID readers on the web page Perangkat (tab Reader RFID) (also a tablet test through a Mac before the mini PC is there). `esp32-relay-firmware`: Vicki's ESP32 barrier relay and loop board, its commands, diagnosis and the gaps to check in a new firmware.
- `local-app-qa`: run the built web app and a test edge (photo camera) and check flows in your own headless Chrome (a face registration end to end needs `face.liveness: none`).
- `template-update`: pull a new template version into this repo.
- `write-skill`: capture a repeated procedure as a skill.
- `rule-reviewer`: review a diff against the coding standard.
- `security-reviewer`: review a diff or audit the repo for security problems.
- `qa-runner`: run the checks and report RAN, NOT RUN and VERDICT.
- `release-gate`: GO or NO-GO before a release. It never tags. Run `docs-sync` first and pass it the result; none means NO-GO.
- `docs-sync`: check every doc against the code.
- `db-reviewer`: review migrations and queries when `db/**` changes.
- `qa-explorer`: black-box QA in the browser on local or staging, never prod.
- `deps-reviewer`: review Renovate PRs.

## 8. Final report

Claude ends every finished task with this report, written in the user's language:

```markdown
## <Task>: done | partial | failed

**1. Result**

- <what changed or now works, one line each>
- Docs: <docs changed, or one sentence why none>

**2. Tests**

| Check              | Result            |
| ------------------ | ----------------- |
| `<exact command>`  | pass: <counts>    |
| `<exact command>`  | fail: <key error> |
| <what was not run> | not run: <reason> |

**3. Needed from you**

- [ ] <concrete action for the dev: manual test, third-party setup, secret, approval>
- If there is none, write "Nothing."

**4. Next**

- <up to 3 next steps, most important first>
```

Rules for the report:

- Direct and to the point: one point per line, about 15 lines at most.
- Results come only from commands that actually ran. Anything that didn't run is "not run" with the reason, never "pass".
- Questions and decisions waiting on the dev go in part 3.
- Any project-specific report requirement fits inside these four parts; there is never a second format.
- Answers that don't close a task (questions, discussion) don't use it.

## 9. Where things are

- Open work: `docs/TODO.md`; history (newest first): `docs/PROGRESS.md`
- Code area to docs map: `docs/DOCS-MAP.md`
- Rules: `docs/CODING-STANDARD.md`
- Web: `apps/web` (Next.js, Tailwind, shadcn/ui); CSP and security headers in `apps/web/src/proxy.ts` and `apps/web/src/platform/headers.ts`; error pages show only Next's digest and report the real error through `apps/web/src/components/error-reporter.tsx` (`POST /client-errors`; source maps stay private and the proxy answers 404 for any .map); server errors are logged with their digest by `apps/web/src/instrumentation.ts`; web tests are .test.ts files, never .test.tsx; `apps/web/src/platform/**` and `apps/web/scripts/**` are template-owned (project scripts go in `apps/web/tools/`)
- Web text: every string comes from `apps/web/messages/<locale>.json` through next-intl (one language, `default_locale`, no locale routing); a test keeps the locales' keys equal and gives every core error code a message; a new project error code needs a message under `errors` in every locale file
- Overview and repo map: `README.md`; details and Python commands: `docs/DEVELOPMENT.md`; glossary: `docs/GLOSSARY.md`
- The Claude layer, explained for humans: `.claude/README.md`
