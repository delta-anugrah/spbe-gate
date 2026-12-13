# Installing a PC SPBE (production)

`install.sh` installs SPBE Gate on a PC SPBE (Ubuntu 24.04, x86_64 or arm64) as systemd services. It runs as root from
a copy of this repo, after agen-lokasi, and is safe to run again (an update is the same command on a newer copy). It
rebuilds the app from scratch on every run, with `spbe-edge` and `spbe-web` stopped meanwhile (about 5 minutes, the
gate closed): update outside operating hours.

## Before you start

- agen-lokasi installed as a PC SPBE: `sudo ./install.sh --url https://perangkat.<domain> --spbe` in its repo.
- An activation code for this PC from the cloud's Bengkel page (Tambah PC on the SPBE's card).
- `edge/models/minifasnet_fused.onnx` in this copy (made with `make models` on a build machine; the other models are
  downloaded and checksum-verified by the installer).
- Internet access for apt, nodejs.org, GitHub (uv), PyPI and the npm registry.

## Steps

1. `sudo deploy/pc-spbe/install.sh`. The first run installs the system packages, Node, pnpm and uv, copies `edge/config.example.yaml`
   to `/etc/spbe-gate/config.yaml` and stops (exit 3).
2. Fill in `lanes` and `devices` there: each gate lane with its RFID reader antenna, ANPR and face cameras and IO
   module. Nothing else: the SPBE comes from the activation.
3. `sudo deploy/pc-spbe/install.sh` again. It asks for the activation code when the PC is not activated yet, takes the
   SPBE's kode and nama from the cloud's activation answer (agen-lokasi's loket, `spbe` in `/v1/agent/status`), makes
   the Site and the config's lanes in the empty DB, starts `spbe-edge` and `spbe-web`, and asks for the first
   Developer's name and PIN. Only when the cloud sent no SPBE (an older cloud) does it ask for the kode and nama; they
   can also be given as `--kode <kode> --nama <nama>`. `--config <file>` installs a prepared config instead of step 2.

The tablet opens `http://<PC address>:8010/`.

## What it sets up

| Where                                     | What                                                                                                                                                                                                         |
| ----------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `/opt/spbe-gate/app`                      | the app, root-owned, built on the PC (`pnpm install`, `next build`, `uv sync --no-dev`)                                                                                                                      |
| `/opt/spbe-gate/node`, `bin/uv`, `python` | Node (`.nvmrc`), pnpm (`packageManager`) and uv, pinned and checksum-verified                                                                                                                                |
| user `spbegate`                           | runs `spbe-edge` (127.0.0.1:8011, hand-off 127.0.0.1:8471) and `spbe-web` (0.0.0.0:8010)                                                                                                                     |
| PostgreSQL                                | role `spbegate`, DB `spbe_edge`, peer auth over the local socket: no password anywhere                                                                                                                       |
| `/etc/spbe-gate/edge.env`                 | 0600 root (systemd `EnvironmentFile`): `FACE_TEMPLATE_KEY` (made once, never replaced: every enrolled face is encrypted with it), `SPBE_DB__URL`, `SPBE_SITE__CODE`, `SPBE_SERAH__TOKEN_FILE`, `SPBE_CONFIG` |
| `/etc/spbe-gate/web.env`                  | 0600 root: `APP_ENV=prod`, `SESSION_SECRET` (made once), `DATABASE_URL`, `AGEN_TOKEN_FILE`, `SUPERVISOR_PIN` empty                                                                                           |
| `/etc/spbe-gate/serah-token`              | 0600 `spbegate`, a copy of agen-lokasi's `/etc/perta-pas/serah-token` for the hand-off and the Aktivasi PC screen; run the installer again after rotating it                                                 |
| `/var/lib/spbe-gate/data`                 | QC signatures                                                                                                                                                                                                |

The Site and lanes come from `python -m spbe_edge.provision` (edge/spbe_edge/provision.py): a rerun updates the Site,
soft-deletes a lane taken out of the config and restores one put back; a DB holding another SPBE is refused, and so is
a PC already installed for another SPBE. An unfilled config (still the template), the activation and the SPBE are
checked before the running services are stopped, so such a refusal leaves the gate as it was; an invalid config, a
failed build or a failed migration leaves it stopped.

## Back up

`/etc/spbe-gate` (above all `FACE_TEMPLATE_KEY`: without it the enrolled faces cannot be read) and the `spbe_edge` DB.
