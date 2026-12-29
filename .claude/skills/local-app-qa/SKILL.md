---
name: local-app-qa
description: Runs the production web app and a test edge (face camera from photos, never the webcam) on their own ports, then checks flows in a headless Chrome of your own. Use before calling a web or gate-lane change done, when a page or the lane API must be seen working in the real app and not only in tests.
---

# Local app QA

The web app (`apps/web`) needs the edge's processing service and its Postgres. Run both from your own folder on free ports, with a test edge config whose face camera reads photos, so no webcam opens.

1. Copy `edge/config.dev.yaml` to your scratch folder and point the IN lane's face camera at photos:

   ```yaml
   face_camera: { url: edge/tests/assets/faces/<person>, driver: file }
   ```

2. Build the web app with `make web-build`.
3. Start the test edge in the background and wait for its "Uvicorn running" line (on Mac or Linux the venv python is edge/.venv/bin/python, here and in step 4):

   ```bash
   edge/.venv/Scripts/python tools/dev.py --config <scratch>/config.yaml --port 8002
   ```

4. Start the web app in the background from its folder and wait for "Ready in":

   ```bash
   export DATABASE_URL="$(edge/.venv/Scripts/python tools/dev.py url)" APP_ENV=local PORT=8020 \
     EDGE_PROCESS_URL=http://127.0.0.1:8002 SPBE_DATA_DIR="$PWD/.devdata"
   cd apps/web && pnpm exec next start -H 127.0.0.1
   ```

5. Sign in first: every page and API except `GET /api/v1/health` and `GET /api/v1/ping` needs a session, and `GET /api/v1/logbook` without one answers 401. Use SPV-001 with the default `SUPERVISOR_PIN` 123456 (`POST /api/v1/auth/login`), or make a Developer with `make developer`. Then check that `GET /api/v1/health` and `GET /api/v1/logbook` (with the session cookie) answer 200 before you test a page.
6. Drive the pages with a Playwright script in your own headless Chrome, `chromium.launch({ channel: "chrome", headless: true })`, run with NODE_PATH at the repo's node_modules. Fail on a console error or a failed request.
7. Stop the web app, then check its port is free: a stopped task can leave `next start` running. Stop that process only after its command line shows your folder.
8. Stop the edge, then its Postgres with `tools/dev.py stop --data .devdata`.

## Traps

- No APP_ENV: every /api route answers 500 with "invalid config, check these keys: APP_ENV".
- Stopping the edge task can kill its Postgres mid-write. The next start then recovers first, pgserver gives up after 10 s, and the Postgres may come back on another port. Start the edge again once it is up, and restart the web app with a fresh DATABASE_URL (otherwise its data routes answer 500, ECONNREFUSED).
- The chrome-devtools browser tools are shared with other Claude sessions on the laptop: their clicks can land on your tab. Use your own headless Chrome (step 6).
- Port 8000 belongs to another app on the dev laptop; a second session takes its own ports (the new-worktree skill).
- A photo folder cannot reliably pass the head turns of a face registration (SPEC-EDGE §6.4): set `face.liveness: none` in the scratch config to register end to end (it skips the turns); keep `minifasnet` to see the turn steps.
- Git Bash may have no make, pnpm or uv on PATH: run the Makefile recipe's commands, with `corepack pnpm …` for pnpm.
