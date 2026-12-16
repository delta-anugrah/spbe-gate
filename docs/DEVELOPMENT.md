# Panduan developer

Detail teknis untuk developer yang mengubah kode SPBE Gate. Ringkasan, cara mulai, dan peta dokumen ada di
[README](../README.md); bagian di bawah ini (dipindah dari README lama, 2026-12-16) menjelaskan tiap bagian lebih rinci.

## Repo map

```text
apps/web/        Next.js (halaman gate keeper + data), di PC edge; /api yang tidak dijawab di sini diteruskan ke FastAPI
  src/app/         halaman (gate, proses, logbook per kunjungan, absen, daftar, plat, kendaraan, dokumen) + route handler data
  src/server/      akses Postgres (pg) dan helper route
  messages/        teks UI (id = bahasa tampilan, en = kunci yang sama)
edge/            Python 3.11: service proses per SPBE (device, vision, orchestrator, API proses, sync)
  spbe_edge/
    config.py        load YAML + env
    bus.py           event bus in-process (asyncio, pesan typed pydantic)
    topics.py        topik bus dan payload-nya (SPEC-EDGE §2)
    clock.py         waktu edge: asli, atau palsu untuk test dan simulator
    db/              SQLAlchemy 2 models, repo
    devices/         rfid, io (palang + loop), camera: masing2 punya implementasi real + sim
    vision/anpr/     deteksi plat + OCR + normalisasi plat Indonesia
    vision/face/     detector, embedder, liveness, verifier, enrollment
    orchestrator/    state machine per lajur + controller di atas bus (satu event = satu transaksi + outbox)
    sim/             skenario gate (SPEC-EDGE §9): device sim + jam palsu, untuk test dan tools/sim.py
    serah.py         hand-off outbox di 127.0.0.1:8471 untuk agen-lokasi (SPEC-EDGE §8)
    sync/            kirim_bpt.py: pengirim dev dari outbox ke bpt.spbe.kirim (agen asli = agen-lokasi)
    api/             FastAPI: kamera, ANPR, wajah, lajur gate
  migrations/      Alembic (pemilik skema DB)
  tests/           pytest; tests/scenarios/*.yaml = skenario end-to-end via simulator
  models/          file ONNX (gitignored), download via make models
central/api/     Python 3.11: FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL (package spbe_central)
packages/        core + tooling dari project-template (template-owned)
deploy/          docker-compose dev/prod
tools/           dev runner (dev.py) + make up/down (stack.py), simulator skenario (sim.py run <skenario.yaml>), skrip benchmark & konversi model
docs/            spec (sumber kebenaran desain) + docs dari template
```

## Run it on your computer

```bash
make setup    # once: web (pnpm), edge (uv) and the ONNX models; CI (CI=true) installs only the web side
make up       # production build of the web app + edge + local Postgres in the background; prints http://localhost:8010/
make up DEV=1 # the same, but the web app runs next dev (live reload) instead of a build
make developer # once, after setup: the first Developer account (asks Nama, PIN, Ulangi PIN; the PIN is hidden)
make status   # what is running
make logs     # follow the log (.devdata/dev.log); Ctrl+C stops following, not the stack
make down     # stop web, edge and the local Postgres; the data in .devdata stays
make reset    # down, then delete .devdata (local DB, dev face key, QC signatures); asks first
make dev      # for coding: the same stack in the foreground (Ctrl+C), then make down for the Postgres
```

`make developer` (`apps/web/tools/developer-pertama.mjs`) makes the first Developer, code DEV-001 or the next free one, with a 4-8 digit PIN typed twice without echo (never from argv, env or a file); it needs a terminal, reads `DATABASE_URL` if set (else the local dev Postgres), and refuses with "Developer sudah ada. Tambah Developer berikutnya dari halaman Petugas." once a Developer is in service. Later Developers come from the Petugas page. It is logged in `audit_akses` as `DEVELOPER_CREATED`.

The driver's face camera of a gate lane is by default the gate keeper's own tablet (`driver: tablet`, [ADR 0002](adr/0002-face-camera-is-the-tablet-camera.md)): on Face ID (tab Uji or Daftar) or Gate press _Nyalakan kamera_, and _Ganti kamera_ for the front or back camera; the page shows the device's own video, posts its frames to the edge (`POST /api/cameras/{lane}/frame`, `apps/web/src/components/use-browser-camera.ts`) and draws the face the edge sees; each device keeps its choice, and one device at a time sends a lane's camera. Chrome allows the camera only on https or localhost: this laptop's browser at http://localhost:8010 works as is; a PC SPBE also serves the app on `https://<PC>:8443/` with its own CA (deploy/pc-spbe/README.md, "Tablet camera and HTTPS"); a tablet trying a dev laptop over Wi-Fi needs Chrome's flag _Insecure origins treated as secure_ set to http://<laptop-ip>:8010. The tablet camera is RGB only, so anti-spoofing rests on MiniFASNet alone. `rtsp` and `webcam` stay as other choices. Before a mini PC is there, `node apps/web/tools/teruskan-port.mjs <VM address>` forwards a Mac's 8443 and 8009 to a PC SPBE VM so a tablet on the same Wi-Fi can be tried (test only; skill `setup-pc-spbe`).

The gate's RFID readers and each lane's plate CCTV are set by a Developer on the web page Perangkat (Developer menu, tabs Reader RFID and Kamera ANPR), not in the config: the edge picks up a change within 5 s (ADR 0003, ADR 0004). Tags are registered to vehicles on Kendaraan: the row action Pasang tag (the desk reader's reads, or a USB reader typing into the field), or the tab Tag RFID (feature `tag-rfid`). Merged pages keep one feature code per tab, so stored grants keep working; old addresses redirect (`apps/web/next.config.ts`, docs/SPEC-EDGE.md, Auth).

A PC SPBE in production is installed instead with one command, `sudo bash setup-pc-spbe.run` (one file made by `deploy/pc-spbe/bundle.sh`, which runs `deploy/pc-spbe/pasang.sh`) (it asks the lanes and devices, then runs agen-lokasi's installer and `deploy/pc-spbe/install.sh`: systemd services, its Site and lanes from the PC's activation): see [deploy/pc-spbe/README.md](../deploy/pc-spbe/README.md).

`tools/stack.py` does the work of `up`, `down`, `status`, `logs` and `reset` (standard library only, Mac and Windows). `make down` stops only the web and edge that `make up` started, but it also stops the local Postgres, which a `make dev` in another terminal shares. `make up` and `make dev` start that Postgres first (`make db-ready`) and stop there if it fails, so the web app never starts without a database. Other ports: `make up WEB_PORT=8020 EDGE_PROCESS_PORT=8002`.

## Python services

```bash
make edge-install    # cd edge && uv sync (make setup runs it outside CI)
make test-edge       # ruff + mypy + pytest
make test-web-db     # web data routes on a real Postgres with the edge schema (apps/web/.pgtest)
make edge-dev        # Postgres lokal (pgserver) + migrate + seed + FastAPI proses (python tools/dev.py)
make models          # download model ONNX (YuNet, SFace, MiniFASNet); make setup runs it outside CI
make central-install # central/api: uv sync
make test-central    # central/api: ruff + mypy + pytest
```

The edge process serves two loopback ports: its API (`EDGE_PROCESS_PORT`, behind the web proxy) and the hand-off for `agen-lokasi` (config key serah, port 8471 by default, never proxied). The hand-off needs a bearer token from the file named by serah token_file (64 hex, mode 0600, else it answers 503); in dev that is .devdata/serah-token, made by tools/dev.py. `make reset` deletes it with the rest of .devdata.

To push the outbox to a bpt cloud without the real agent (dev and test only, standard library):

```bash
cd edge && uv run python -m spbe_edge.sync.kirim_bpt --serah http://127.0.0.1:8471 \
  --serah-token-file ../.devdata/serah-token --bpt http://127.0.0.1:8001 --host bpt.localhost \
  --token-file <key:secret file> [--gerbang-file <f>] [--sertifikat-file <pem>] --sekali
```

`--sertifikat-file` takes a PEM or bpt's `siapkan_uji` certificate file (the one ending in .sertifikat, already escaped). It prints `baru=<n> sudah=<n> tolak=<n>`, `lewati=<n>` (unknown kind, left unsent) and a count per refusal reason, each refused row counted once however many rounds fetch it again. It stops with exit 1 on a temporary code (`tunda`, `batas-harian`, `bentrok`, `waktu-depan`), a non-200 answer or an empty token file, and prints that summary line before it exits. It never prints a token or a payload.

A lane on an IO module with `driver: modbus_tcp` reads its loop and pulses its barrier relay itself (`edge/spbe_edge/devices/io_modbus.py`); with `driver: sim` the gate keeper reports the loop on the Gate page. `GET /api/health` lists each modbus_tcp module under `io` (reachable or not) and the device lights at the top of the menu show it as "Palang & loop" (the header keeps one red dot while any light is down); `rfid` (the running real readers; a sim reader is left out) and `anpr` (the Kamera ANPR cameras) are listed too, and a dead one makes `status` degraded. The "Database", "RFID", "Kamera plat" and "Cloud" lights always show: RFID and Kamera plat red "simulasi" while no real one is set, Cloud red "Belum aktivasi" before activation; there is no face camera light. `outbox` (`{pending, oldest_age_s}`, null before activation) drives the "Cloud" light: red with "N data belum terkirim" once the oldest event agen-lokasi has not acknowledged is 5 minutes old. A technician checks a module with `python -m spbe_edge.devices.io_check` (deploy/pc-spbe/README.md).

The web app's data routes (`apps/web/src/server`) query the edge's Postgres directly (`DATABASE_URL`) and keep QC signatures under `SPBE_DATA_DIR`; `make web-dev` sets both for the local Postgres of `tools/dev.py`.

On Windows the dev laptop also needs a `python3` command (the Claude hooks) and fnm with Node 26.12.1 (`.nvmrc`); `make dev` starts the web app on port 8010 and the edge's processing service on 8011.

## Config and environment

Every env var is listed in `.env.example` with a safe placeholder. Config is read and checked only in `packages/core/src/config/load.ts`, against the schema that file builds from `packages/core/src/config/schema.ts` (core keys) and `packages/core/src/config/project-schema.ts` (project keys); `make check` fails if the two lists differ. Add this project's own keys in `packages/core/src/config/project-schema.ts` and its own error codes in `packages/core/src/errors/project-codes.ts`: the rest of `packages/core` belongs to the template, and these two files survive `copier update`. Each new error code also needs a message under `errors` in every `apps/web/messages/<locale>.json`.

The web app signs the staff sessions with `SESSION_SECRET` (prod refuses the change-me placeholder) and, while the edge has no supervisor, creates the first one (code SPV-001) from `SUPERVISOR_PIN` (default `123456`, the same on every PC for now: change it per PC or remove it before production, see `docs/TODO.md`); empty it to switch the shortcut off.

The Aktivasi PC screen's routes (`GET /api/pc/status`, `POST /api/pc/activation` `{code}` → 201, Developer only) call the location agent (GET v1/agent/status, POST v1/agent/activation) on its loopback address, `AGEN_URL` (default `http://127.0.0.1:8472`; the config refuses any host but 127.0.0.1, localhost or [::1], so the token cannot leave the PC), with the token in the file `AGEN_TOKEN_FILE` (the agent's `serah-token`, 0600, same Linux user as the web app; on a production PC SPBE a copy owned by `spbegate`, see deploy/pc-spbe/README.md; read on every call; empty: the agent counts as down, "Agen lokasi tidak berjalan di PC ini"). The screen is `apps/web/src/app/developer/aktivasi-pc` (status, code field, "Foto QR" read in the browser with `jsqr`, Aktivasi). `make e2e` points both web servers at a fake agent (`e2e/fake-agent.ts`, port 3199, token file in e2e/.output (created on the run)), so `e2e/aktivasi-pc.spec.ts` needs no real agent; it runs on desktop only because the fake holds one PC's state. The shell's header names the PC's own site: `GET /api/auth/me` returns `site: {code, name}` from the edge DB (`siteLabel` in `apps/web/src/server/site.ts`), or null before activation, shown as "Belum aktivasi".

Run `make configure` to change your answers later, for example when you know the domains and the deploy server, or to add a component (web, api, worker): it then runs `pnpm install` so the pnpm lockfile picks up the new dependencies; review that diff and commit both.

## Web

`apps/web` is a Next.js App Router app with Tailwind and shadcn/ui (the shadcn CLI reads `apps/web/components.json`). Run `make web-dev` to start it in watch mode on port 3001 (`WEB_PORT`; `make web-dev WEB_PORT=4000` picks another) (`make dev` does the same); `make web-build` runs `next build`, and `make check` runs it too. Every response gets a nonce-based CSP and the standard security headers from `apps/web/src/proxy.ts`, and pages render per request so the nonce reaches Next's scripts. The strict style CSP blocks inline `style="..."` attributes in production only (dev allows them), so style with classes. The error pages (`apps/web/src/app/error.tsx`, `apps/web/src/app/global-error.tsx`, `apps/web/src/app/not-found.tsx`) show a generic message and Next's error digest, never the error message. Text lives in `apps/web/messages/<locale>.json` (`en` and `id`) and renders through next-intl in one language, `default_locale`, without locale routing; `apps/web/src/i18n/messages.test.ts` fails when the locales' keys differ, when a core error code has no message, or when a page asks for a key that is missing. Add a language by adding a JSON file to `MESSAGES` in `apps/web/src/i18n/messages.ts`. Errors the browser raises (window errors, unhandled rejections and the error pages) are sent with `sendBeacon` by `apps/web/src/platform/report-client.ts` to `POST /client-errors` (`apps/web/src/app/client-errors/route.ts`), which logs them as `source=frontend`: it takes at most 16 KiB and 30 reports a minute per IP, and at most 120 well-formed reports a minute across all clients, counted only for reports that pass the per-IP limit, so one noisy client cannot use up everyone's budget (in memory, one process; behind a reverse proxy it keys on the last `X-Forwarded-For` address, and without a trusted proxy a client can spoof that header to rotate its key, see `docs/TODO.md`), scrubs emails and long digit runs, and logs the error type (err.type) only for native error names (`TypeError`, `ChunkLoadError` and the like), so any other name becomes `FrontendError` and a client cannot open new error groups. Errors on the server (server components, route handlers, actions) are logged by `onRequestError` in `apps/web/src/instrumentation.ts`, also as `source=frontend`, with the same digest the error page shows, so a user's digest finds the log line; the request body and headers are never logged. The route reads only `APP_ENV`, `APP_VERSION`, `GIT_SHA` and `LOG_LEVEL` (no database settings); with an invalid key it still logs the report, keeps the valid keys (so `env=prod` stays) and defaults only the bad one, with a warning. `next build` keeps its source maps (`productionBrowserSourceMaps`) only to turn minified stacks into source files and lines: `apps/web/scripts/move-source-maps.mjs` moves them to a git-ignored folder named .sourcemaps inside `apps/web`, where they are never served (the proxy also answers 404 for any path ending in .map), so deploy that folder with the app. `make web-build` (and `make web-dev`) first builds `packages/core` with `tsc -b`, because Next bundles core from its `dist` (Turbopack cannot compile core's source, which imports its own files with a .js ending); `make web-build` then runs `next build` and moves the maps. After you change `packages/core`, restart `make web-dev` so the dev server picks up the rebuilt `dist`. The dev server keeps no Turbopack file cache (`experimental.turbopackFileSystemCacheForDev: false` in `apps/web/next.config.ts`): a stale one under the dev build folder (.next inside `apps/web`) made every browser tab reload in a loop; if a tab still loops, stop the dev server and move that folder away. `make web-dev` sets `APP_ENV=local` if it is unset. `apps/web/src/platform/**` and `apps/web/scripts/**` are template-owned. The error pages translate too; `apps/web/src/app/global-error.tsx` brings its own provider because it replaces the root layout. `dangerouslySetInnerHTML` and literal text in JSX (MAINT-1: render `t("key")` from the messages) are banned by lint. Write web tests as .test.ts files for now: the web tests run under the `react-server` condition (React's server build, as Next uses for server code), so a .tsx component test would not work, and `make check` fails on any .test.tsx file in `apps/web`. `apps/web/src/platform/**` is template-owned: change it upstream, not here; its modules start with `import "server-only"`, except the ones that also run in the browser: `apps/web/src/platform/report-client.ts`, `apps/web/src/platform/report-limits.ts`, `apps/web/src/platform/test-switches.ts` and `apps/web/src/platform/error-digest.ts` (the digest the error pages show). Platform code never imports from `apps/web/src/lib`, which the project owns. A form in a modal uses `apps/web/src/components/form-dialog.tsx`, which draws Batal (red) and the save button side by side (`submitLabel`, `canSubmit`); every typed plate goes through `apps/web/src/components/plate-input.tsx`, whose rules (`apps/web/src/lib/plate.ts`) the vehicles route checks again.

The tablet installs the app from Chrome as a PWA: `apps/web/src/app/manifest.ts` serves the manifest at the address manifest.webmanifest (public, with the icons folder, because Chrome reads them before sign-in), and `apps/web/src/components/splash.tsx` shows a 3 s PERTA PAS splash only when the installed app opens; menu links navigate on the client, so a page change shows no splash.

A failure shown to the user goes through `Notice` (`apps/web/src/components/notice.tsx`) with plain text: it pops up red at the top of the screen until closed (Abel 2026-12-16: the gate keeper must not miss one), portalled into its own dialog or the page body, never left inside a panel with `backdrop-filter`, which would trap a fixed element. A question goes through `useModal` (`apps/web/src/components/modal.tsx`); success and info notices stay inline.

### Target tablet

The gate keeper uses the app on a Samsung Galaxy Tab A11 (8.7", 1340 x 800 px) as an installed app, portrait first (held upright, about 533 x 837 CSS px); landscape (about 1005 x 600 down to 893 x 533, device pixel ratio 1.33 to 1.5) still works. `apps/web/src/app/globals.css` keeps two widths: above 1100px the desktop (the sidebar folds on request); 1100px and below the tablet and the phone (the sidebar is a drawer opened by a hamburger button in the header, the account menu sits in the drawer footer, the header is one compact row, tables use tighter cells and break a long tag code, the gate puts the checklist first and the face camera first at the face step, and every `DataTable` row becomes a card whose cells carry their column name in `data-label`). On a touch screen (`pointer: coarse`) every small control is at least 44px. A dialog keeps its buttons in view while its fields scroll, two fields in a `form .row` stack when the column is too narrow for both, and the sidebar is `100dvh` tall so Chrome's bar never hides its last links. `e2e/tablet.spec.ts` loads every page, device pages included, at 893 x 477 and 533 x 837 and fails on any sideways scroll, of the page or of a table.

### End-to-end tests

`make e2e` builds the web app for production and runs the Playwright specs in `e2e/` on a desktop and a mobile Chrome (install the browser once with `pnpm exec playwright install chromium`; CI installs it in `.github/workflows/e2e.yml`, which runs nightly on `dev`, on pull requests that touch `apps/web`, `e2e`, `playwright.config.ts`, `packages/core` or the lockfile, and it can be called by the promote workflow (added in a later release)). Playwright starts the servers itself and stops them afterwards: the build on port 3101 with `APP_ENV=test`, and the same build on port 3102 without it (`E2E_WEB_PORT` change the ports). Both read their own Postgres with the edge schema, which `make e2e` prepares in a git-ignored folder named .pgtest inside `e2e` through `tools/dev.py url` when the edge is installed (`make edge-install`; a failure there stops `make e2e`). Without the edge, as in the template's e2e job, `playwright.config.ts` leaves the signed-in specs out and `make e2e` says so in one line (`make e2e E2E_DB=` does the same on a laptop); the project's python workflow runs them all in its `e2e` job. Signed-in specs such as `e2e/hak-akses.spec.ts` get a fresh Developer from the test-only route `POST /test-only/developer` (404 outside `APP_ENV=test`), never a fixed PIN. Every spec imports `test` from `e2e/fixtures.ts` (template-owned): its page guard aborts requests to any other origin and fails the test on a console error, an uncaught error or a failed request; a test that expects an error page's console errors says so with `test.use({ allowedConsoleErrors })`. The specs check the translated texts in `default_locale`, the security headers and the CSP nonce, that source maps are not served, that the error pages and `global-error` never show an error message (a canary), that a browser error reaches the log as `source=frontend`, and axe on the home, 404 and error pages. They reach the error pages through the test-only route `GET /test-only/throw` and a header that makes the root layout throw (`apps/web/src/platform/test-only.ts`); both work only when `APP_ENV=test` and answer 404 or do nothing anywhere else. Traces of failed tests stay in a git-ignored folder named .output inside `e2e` (open one with `pnpm exec playwright show-trace <file>`), next to the test web server's log, web.log. focused or skipped tests (`only`, `skip`) and `waitForTimeout` fail lint, and `forbidOnly` fails the run.

The web servers' server-side calls to the edge process never reach a real one: `playwright.config.ts` sets `EDGE_PROCESS_URL` to the fake agent (`e2e/fake-agent.ts`), which answers `GET /api/anpr/plate` with the typed plate upper-cased (what a new vehicle and a manual SPA/LO need) and every other `/api/*` path with 502 `PROCESS_DOWN`, as an absent edge would. A dev edge left running on :8011 therefore cannot make a spec pass locally that fails in CI. The edge's lane answers a spec needs come from Playwright's page routes in the browser. Both projects share one database, so two specs never flip the same switch: `e2e/dokumen-gate.spec.ts` (desktop only) switches `doc_check` on in Setelan Gate (Dokumen is closed, a Developer's too, while it is off), creates a company and an agent truck through the API, plays lane IN-1 through page routes, types an unknown LO number, makes the manual LO with a reason, checks the row on Dokumen, then switches `doc_check` off again; `e2e/setelan-gate.spec.ts` flips `exit_check` on desktop and `live_gate` on mobile, finding the menu by its exact name (the demo gate is "Gate" with a "demo" badge). `e2e/hak-akses.spec.ts` ticks a Dokumen action (`ubah`) for a role on Peran & Akses, tab Hak Akses, after picking its level in the app's Select, and checks it stays after a reload while `batal` stays unticked.

A Developer switches pages off on Peran & Akses (tab Halaman, one row per feature, so a merged page's tabs each have one): every other role then gets the page refused by address and its API refused too, while the Developer still sees it tagged "Nonaktif" (`apps/web/src/server/page-settings.ts`, table `disabled_features`; `e2e/setelan-gate.spec.ts` checks it). A page closed by its gate switch (Dokumen, Proses, Gate (alat asli): `SWITCHED` in `apps/web/src/lib/features.ts`) is hidden from the Developer too: no menu entry, its address redirects, its own API answers 403.
