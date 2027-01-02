# Installing a PC SPBE (production)

## From zero: the checklist

One pass, top to bottom, for a new mini PC or a reinstall. Every step below links to its detail further down. The
`setup-pc-spbe` skill walks the same list.

**A. At the office, before the PC**

1. Activation code later (step D3), but an SPBE must exist on the cloud's Lokasi page (SPBE Baru or Daftar SPBE).
2. Every plate camera, RFID reader and IO module: a fixed address with no gateway, and its factory admin password
   changed ("Network": cameras 10.43.0.11-19, readers .21-29, IO modules .31-39). A device still on the old network
   is set from its own web page before it moves.
3. Build `setup-pc-spbe.run` from `dev` ("One command (bundle)") and note its SHA-256. Copy it to a USB stick.
4. A second USB stick with Ubuntu Server 24.04 LTS (amd64), its ISO checked against Ubuntu's `SHA256SUMS`, written
   with balenaEtcher.

**B. BIOS** (BMax B3 Pro; other mini PCs have the same items under other names)

1. Enter the BIOS: from Windows, an admin `cmd` and `shutdown /r /fw /t 0` (BMax's Smart Recovery takes Shift+Restart
   and the Del/F11 keys do nothing); from Ubuntu, `sudo systemctl reboot --firmware-setup`.
2. Chipset > Auto Power On = **Power On**: the PC starts by itself after a power cut.
3. Boot order: the Ubuntu stick first, save, boot it.

**C. Ubuntu Server 24.04**

1. The PC on the modem by LAN cable (internet by DHCP). Do not join a Wi-Fi network: the Wi-Fi card becomes the
   tablet's hotspot.
2. Installer: no proxy, the whole disk **without LVM**, host name `pc-spbe-NN`, user `spbe-NN`, **Install OpenSSH
   server** ticked (no key import), no snaps.
3. After the first boot: `sudo timedatectl set-timezone Asia/Jakarta` (WITA/WIT sites: `Asia/Makassar`,
   `Asia/Jayapura`).

**D. The installer**

1. Copy `setup-pc-spbe.run` from the stick (or `scp` while SSH still takes a password) and check
   `sha256sum setup-pc-spbe.run` against step A3.
2. `sudo bash setup-pc-spbe.run` (through `sudo`, never as root: the team's SSH keys go to the user who ran sudo).
   Answer the menus ("One command (bundle)"): server (default), lanes, per lane the IO module, plate camera and face
   camera ("Kamera tablet").
3. When it asks the activation code: Lokasi page, section PC SPBE, **Tambah PC SPBE**, the SPBE, **Buat kode** (one
   use, 30 minutes).
4. The first Developer's name and PIN. Hand the PIN over in person, never in chat.
5. Note the hotspot's Wi-Fi password, printed once ("Network").
6. Gate CCTV ("Gate CCTV (cloud relay)"): the camera's IP (Enter for 10.43.0.10), the code on its sticker and the
   relay's VPN address, all hidden; leave the code empty to skip it. Put the relay secret, printed once, into the
   cloud's vault as `live_kamera_pass[<kode SPBE>]`.
7. The GRUB password (at least 12 characters), kept at the office, never on the PC ("Locked down"). From here SSH
   takes only the keys in `ssh-tim.pub`.
8. By hand, when the site has one: an ESP32 Wi-Fi barrier relay ("Barrier on an ESP32 WiFi relay board"), then
   `sudo systemctl restart spbe-edge`.

**E. Check**

1. `spbe-gate cek` prints "Semua cek lulus." ("Check an installed PC").
2. The Lokasi page shows the PC **Aktif** with a "lapor" from the last 2 minutes.

**F. Tablet** (Samsung Galaxy Tab A11, once per tablet; "Tablet camera and HTTPS")

1. Join Wi-Fi `SPBE-GATE-<kode SPBE>` with the password from D5.
2. `http://10.42.0.1:8009/`, **Unduh sertifikat**, install it as a CA certificate.
3. `https://10.42.0.1:8443/`, sign in as the Developer, allow the camera; install the app (Tambahkan ke layar utama)
   and pin it.
4. Developer > Perangkat: add the RFID readers (tab Reader RFID); every device answers.
5. Walk the flow once: AMT (tab Daftarkan Wajah: consent, capture), one truck through Gate to the barrier, Logbook.

**G. Lock-down left by hand** ("Locked down")

1. BIOS: a password, USB boot off, the internal disk first.
2. The PC in the locked panel box; the GRUB and BIOS passwords in the office's password store.

**Reinstalling a PC that already runs** (same SPBE, fresh Ubuntu)

- Before wiping: copy off `/etc/hostapd/hostapd.conf` (the hotspot password the ESP32 relay and tablets know),
  `/etc/spbe-gate/config.yaml` (the ESP32 relay lines), if set, `SPBE_RELAY_KEY` and `SPBE_ANTHROPIC_KEY` from `/etc/spbe-gate/edge.env`,
  and `/etc/spbe-cctv` (put back before D2 it keeps the relay secret the cloud's vault holds; else a new one is printed).
  Put it back as root, without the old owners (`sudo cp -r --no-preserve=ownership <backup>/spbe-cctv /etc/`, then
  `sudo chmod -R go= /etc/spbe-cctv`): the old uid/gid can belong to another system user on the fresh OS until
  `cctv.sh` re-owns the files on its run.
  The edge's data (faces, visits not yet sent) is lost: let the queue empty first (`spbe-gate cek`, "antrian 0").
- After C3, before D2: `sudo install -d /etc/hostapd` and
  `sudo install -m 0600 hostapd.conf /etc/hostapd/hostapd.conf`. The installer keeps an existing file, so the SSID and
  password stay and nothing on the hotspot has to be set again.
- A new activation code (D3): an activated identity never moves to a new install. Then **Cabut** the old PC's row on
  the Lokasi page (agen-lokasi's runbook-aktivasi.md, section 6).
- Every tablet: the PC's CA is new, so redo F2 (remove the old "spbe-gate" CA first).

## One command (bundle)

On a build machine with both repos and `edge/models/minifasnet_fused.onnx` (`make models`), tag the version first
(manual semver tags since 2026-12-18; the first is `v0.1.0`): the bundle's name and `VERSI` come from
`git describe --tags --always`, so an untagged build is named by its commit hash.

```bash
git tag v0.1.0 && git push origin v0.1.0
deploy/pc-spbe/bundle.sh ../agen-lokasi setup-pc-spbe.run
```

The bundle holds this repo's HEAD (`git archive`), agen-lokasi's `origin/main`, the ONNX models (checked or
downloaded by `tools/models.py`), `pasang.sh` on top, a `VERSI` stamp and `SHA256SUMS`. A `.run` output is one
self-unpacking file (a shell header, then the tar.gz); it unpacks into a new `/var/tmp/setup-pc-spbe.*` folder and
runs `pasang.sh` there. Copy it to the PC (USB or `scp`), then:

```bash
sudo bash setup-pc-spbe.run
```

A `.tar.gz` output is the plain archive: `tar xzf setup-pc-spbe.tar.gz && cd setup-pc-spbe-*/ && sudo ./pasang.sh`.

`pasang.sh` checks `SHA256SUMS`, then walks through four steps (`Langkah 1/4` to `4/4`). Every question with fixed
answers is a menu (arrow keys up/down, then Enter; the first entry is the default); numbers and addresses are typed,
with the default in square brackets.

1. Server: the device server (default `https://device-bptauto.smagri.id`, or the one agen-lokasi already has).
2. Lanes: how many IN and OUT lanes (1 and 1), then per lane:
   - IO module (barrier and loop): a menu "Belum ada alat (simulasi)" / "Isi alamat IP", plus "Sama
     dengan jalur sebelumnya (IP:port)" first once an earlier lane named a real one (it shares that module
     on the next relay). RFID readers are not asked: a Developer sets them on the web page Perangkat (tab Reader RFID) after the
     install (ADR 0003). A typed IP asks the port (502 for the IO module) and gets a
     3-second TCP check; when it fails, a menu asks to type it again or keep it (the device is switched on later). A
     new IO module asks its Modbus unit id (default 1). A real module
     asks the barrier relay and loop input numbers, counted from 0 ("Relay 1" and "DI1" on the module = 0). A
     simulated device asks no numbers.
   - The plate (ANPR) camera and, on IN lanes, the driver's face camera: a menu "Belum ada" / "Kamera RTSP (isi
     URL)" / "Webcam USB (isi nomor)". The face camera's menu starts with "Kamera tablet (kamera depan tablet)", the
     default (Abel 2026-12-14): the gate keeper's tablet sends its front camera's frames to the edge (`driver:
tablet`, see "Tablet camera and HTTPS" below). An RTSP URL must start with `rtsp://` and gets the same TCP check
     (port 554 unless the URL names one).
3. Check: the server and a plain summary per lane (barrier and loop, both relays of a lane with two barriers as `relay 1+3`, plate camera, face camera; camera
   passwords hidden), then "Ya, pasang sekarang" / "Batal".
4. Install: agen-lokasi, then spbe-gate.

It writes the config from `edge/config.example.yaml` with those lanes and devices (a simulated ANPR camera reads the
empty folder `/opt/spbe-gate/kamera-sim`; no face camera means no face check on that lane). The summary reads the
YAML with PyYAML (the installed edge's Python on a rerun, else `python3`) and falls back to the raw `lanes` and
`devices` text without it. Then it runs agen-lokasi's `install.sh --url <server> --spbe` (skipped when the same
agen-lokasi version and server are already installed) with its output in `/var/log/pasang-pc-spbe-agen.log` (one
line on screen; the log's last lines on failure), and `install.sh --config <the new config>` below on screen, which
asks the activation code and the first Developer. It ends with the services' status, the activation and the
tablet's address. A rerun on an installed PC shows the installed lanes and offers to keep them. The activation code
and PIN are typed into agen-lokasi's and the web app's own prompts; neither is logged to a file.

Without a terminal (piped answers, as in the test) each menu prints numbered choices and reads the number (empty =
1).

The PC still needs internet during the install (apt, nodejs.org, GitHub for uv, PyPI, npm): the app is built on the
PC, as below. Before going on site, get an activation code from the cloud's Lokasi page.

`./pasang.sh --hanya-config <file>` only asks the lanes, writes the config to `<file>` and shows the summary (no root,
nothing installed; tested by `edge/tests/test_pasang.py`).

## Manual (fallback)

`install.sh` installs SPBE Gate on a PC SPBE (Ubuntu 24.04, x86_64 or arm64) as systemd services. It runs as root from
a copy of this repo, after agen-lokasi, and is safe to run again (an update is the same command on a newer copy). It
rebuilds the app from scratch on every run, with `spbe-edge` and `spbe-web` stopped meanwhile (about 5 minutes, the
gate closed): update outside operating hours.

## Before you start

- agen-lokasi installed as a PC SPBE: `sudo ./install.sh --url https://perangkat.<domain> --spbe` in its repo.
- An activation code for this PC from the cloud's Lokasi page (Tambah PC on the SPBE's card).
- `edge/models/minifasnet_fused.onnx` in this copy (made with `make models` on a build machine; the other models are
  downloaded and checksum-verified by the installer, or taken from the copy when already there, as in a bundle).
- Internet access for apt, nodejs.org, GitHub (uv, the YOLOX-tiny model), PyPI and the npm registry.

## Steps

1. `sudo deploy/pc-spbe/install.sh`. The first run installs the system packages, Node, pnpm and uv, copies `edge/config.example.yaml`
   to `/etc/spbe-gate/config.yaml` and stops (exit 3).
2. Fill in `lanes` and `devices` there: each gate lane with its ANPR and face cameras and IO module (RFID readers
   and plate CCTV are set later on the web page Perangkat, tabs Reader RFID and Kamera ANPR). Nothing else: the SPBE comes from the activation.
3. `sudo deploy/pc-spbe/install.sh` again. It asks for the activation code when the PC is not activated yet, takes the
   SPBE's kode and nama from the cloud's activation answer (agen-lokasi's loket, `spbe` in `/v1/agent/status`), makes
   the Site and the config's lanes in the empty DB, starts `spbe-edge` and `spbe-web`, and asks for the first
   Developer's name and PIN. Only when the cloud sent no SPBE (an older cloud) does it ask for the kode and nama; they
   can also be given as `--kode <kode> --nama <nama>`. `--config <file>` installs a prepared config instead of step 2.
   The activation (`aktivasi.sh` around agen-lokasi's `python -m agen aktivasi`) asks again after an empty code, after
   a code the server refuses (at most 5 times, then it stops with the server's message) and, on Enter, after the
   server could not be reached; any other refusal stops the installer. Without a terminal it stops before asking.

The tablet opens `https://<PC address>:8443/`. The web app itself (8010) listens on the PC only, behind that proxy.

## Tablet camera and HTTPS

Chrome on Android opens the camera only on a secure page, so the installer also runs `spbe-tls` (`deploy/pc-spbe/spbe-tls.service`):

- `deploy/pc-spbe/tls.sh` (as root, before every start) makes the PC's own CA once in `/etc/spbe-gate/tls` (kept: the
  tablet trusts it once) and a server certificate for the PC's current addresses (`hostname -I`, its host name,
  `<host>.local`), renewed when they change or it nears its end (825 days). An address that changes while the service
  runs needs `sudo systemctl restart spbe-tls`: give the PC a fixed address or a DHCP reservation.
- `apps/web/tools/tls-proxy.ts` (Node, standard library only) serves `https://<PC>:8443/` in front of the web app on
  8010, telling it `x-forwarded-proto: https` and the client address (the session cookie is then marked Secure), and a
  plain page on `http://<PC>:8009/` with the CA (`/spbe-gate-ca.crt`) and these steps. Port 8010 listens on 127.0.0.1 only.

Once per tablet (Samsung Galaxy Tab A11, Chrome):

1. Open `http://<PC address>:8009/` and tap "Unduh sertifikat".
2. Setelan > Keamanan dan privasi > Setelan keamanan lainnya > Pasang dari penyimpanan perangkat > Sertifikat CA
   (other Android: Setelan > Keamanan > Enkripsi & kredensial > Pasang sertifikat > Sertifikat CA), "Tetap pasang",
   the screen PIN, then `spbe-gate-ca.crt` from Downloads.
3. Open `https://<PC address>:8443/`, sign in, and allow the camera when Chrome asks.
4. Install it as an app: Chrome menu > "Tambahkan ke layar utama" > Instal. The gate then opens full screen from its
   own icon, upright (portrait), after a 3 s PERTA PAS splash (only when it opens) (the web app's manifest, `apps/web/src/app/manifest.ts`, and
   `components/splash.tsx`, shown only in the installed app). It needs step 3's https; over http Chrome only
   makes a bookmark. Pin it (Setelan > Keamanan dan privasi > Setelan keamanan lainnya > Sematkan aplikasi) so the operator stays on the gate.

Risk: the tablet camera is RGB only, with no infrared, so anti-spoofing rests on MiniFASNet alone; a good photo or
screen held up to it is a real risk. The Kajian recommends an RGB+IR camera for production (`rtsp` or a dedicated
face terminal).

## Check an installed PC

`sudo bash /opt/spbe-gate/app/deploy/pc-spbe/cek.sh` (`deploy/pc-spbe/cek.sh`) prints one OK or GAGAL line per
check: the four services, the activation (PC name, SPBE, certificate end, last report, queue) and every agent alarm,
the edge's database, face cameras, IO modules, real RFID readers (sim ones are not listed) and plate cameras (`/api/health`; a plate camera not opened yet counts as up), the HTTPS certificate covering each IPv4 address,
`https://<PC>:8443/` and the CA page, the NTP clock, the lock-down (firewall on, SSH by key only, GRUB password; below), the gate CCTV (`spbe-cctv`; INFO when not installed), and the root disk under 90 %. Each GAGAL line says what to do. It
exits 1 when any check fails. A tablet face camera always reads OK there (its frames come only while a face page is
open), so the tablet's own camera is checked by walking the flow on the tablet. The
installer's summary names it; the whole procedure is the `setup-pc-spbe` skill.

`cek.sh --mesin` prints the same checks for a program (agen-lokasi's updater, after a swap): one `KODE|label` line
per check, no header or summary, `KODE` one of `OK`, `GAGAL`, `INFO`; `label` is the check's name lowercased, every
other character `-`, at most 36 characters. Same exit code (1 when any check fails, 2 on a bad argument).

## Update from the cloud (site PC updates)

Design: bpt-pembaruan `docs/superpowers/specs/2026-12-16-pembaruan-pc-design.md`, contract
`2026-12-16-kontrak-pembaruan-v1.md`; agen-lokasi's side: its `docs/pembaruan-pc.md`. The updater checks a signed
bundle, unpacks it and runs **the new bundle's** `spbe-gate/deploy/pc-spbe/install.sh` as root in three calls, stdin
`/dev/null`. These modes never prompt and never touch `/etc/spbe-gate` (`config.yaml`, `edge.env`, `web.env` besides
its `APP_VERSION` line, keys, TLS), the activation or agen-lokasi. One exception: `--perbarui-pasang` raises Face ID's
old default `match_threshold: 0.363` in `config.yaml` to 0.45 (`wajah-env.sh`); any other value stays.

| Call                    | What                                                                                                                                                                                                                                                                                                                  | Exit codes                                                                                            |
| ----------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| `--perbarui-bangun <v>` | builds this bundle (its `.versi` must be `v<v>`) into `/opt/spbe-gate/rilis/<v>`, Node into `/opt/spbe-gate/node-<ver>`, while the gate runs; a rerun rebuilds; notes the running release as the one to go back to                                                                                                    | 0 built; any other failed, nothing stopped (4: `<v>` already runs)                                    |
| `--perbarui-pasang <v>` | stops the gate, notes the running release, swaps the `app` (and `node`) symlink, units, `APP_VERSION`, `alembic upgrade head`, starts, waits up to 90 s for `/api/health` with `db: true` and `spbe-web`, `spbe-tls` active; reruns `cctv.sh` (no prompt, never fatal) where CCTV is set up; keeps current + previous | 0 up; **3** migration failed; any other (2 bad version, 5 not built: nothing stopped, 11 not healthy) |
| `--perbarui-kembali`    | no argument: back to the release noted by the last `bangun`/`pasang` (`/opt/spbe-gate/rilis/.sebelumnya`), its Node, no migration, starts, waits for health; with nothing to swap back it only restarts; reruns that release's `cctv.sh` (no prompt, never fatal) where CCTV is set up; idempotent                    | 0 up; any other failed                                                                                |

- The first swap turns the plain `/opt/spbe-gate/app` folder into `rilis/<its .versi>` (`-awal` added if that name
  is taken, `awal` without one) behind an `app` symlink, so the units keep their paths. `app/.versi` holds the tag
  (`v0.1.7`).
- Bundles before v0.1.9 (v0.1.7, v0.1.8) are never an update target: their `tls-proxy.ts` entry check ignored the
  `app` symlink, so `spbe-tls` exited after the swap (PR #119). A PC on v0.1.6 or older (no updater) runs the v0.1.9+
  bundle by hand once, over its current install (no wipe).
- After exit 3 or 11 the updater restores its database dump (gate stopped) and runs `--perbarui-kembali`, which
  restores no database. Releases before this feature have no `--perbarui-*` flags: always the new bundle's script.
- The edge user `spbegate` joins group `pembaruan` (agen-lokasi makes it) at every `pasang_layanan`, and `spbe-edge`
  may write `/var/lib/perta-pas/pembaruan-minta`; both take effect at the edge's next start (restart `spbe-edge` once
  after agen-lokasi made the group, or let the first update's swap do it).
- The lane hold, before the swap: `POST http://127.0.0.1:8011/api/v1/maintenance-hold` with
  `Authorization: Bearer <serah-token>` (`/etc/spbe-gate/serah-token`, the outbox token; 401 otherwise), body
  `{"aktif": true, "ttl": 1200}` (ttl 1-3600 s) or `{"aktif": false, "ttl": 0}`. Answer `{"aktif", "siap", "sampai",
"lajur"}`: `siap` is true when held, every lane is IDLE, no barrier moves or is still watched after its lowering, and no Palang Darurat hold is on. A lane at rest refuses a new `arrive` or `rfid` (503
  `MAINTENANCE`, "Sedang pembaruan, tunggu sebentar"), a truck already in a lane finishes. "Update
  sekarang" on the cloud adds `"kosongkan": true` (agen-lokasi 1.6.0): every pass whose barrier was not told to open
  ends at once (Logbook reason `UPDATE`), and that truck starts again after the update. The hold is kept in
  `/var/lib/spbe-gate/pemeliharaan.json` (`SPBE_PEMBARUAN__HOLD_FILE`), so the edge restarted by the swap comes up
  still held until its TTL. `/api/health` adds `pemeliharaan` (the tablet's banner) and `versi` (the tablet reloads
  itself, when idle, once it changes).
- A DEVELOPER sees **Pembaruan aplikasi** on Aktivasi PC: the updater's `status.json`
  (`/var/lib/perta-pas/pembaruan/status.json`, `SPBE_PEMBARUAN__STATUS_FILE`; its `pesan`, else the step or result,
  and `kode` `cadangan`, `galat`, `jeda`, `tujuan-berubah` in plain words) and **Cek pembaruan**, which writes `cek`
  (`{"waktu", "oleh"}`, atomically) into `/var/lib/perta-pas/pembaruan-minta` (`SPBE_PEMBARUAN__MINTA_DIR`); a second
  press within 2 minutes is answered "sudah diminta". Edge API: `GET /api/v1/updates`, `POST /api/v1/updates/checks`
  (DEVELOPER only, audited as `PEMBARUAN_CEK`).

### Release

Tag `vX.Y.Z` on `dev`, with agen-lokasi's `origin/main` tagged `vX.Y.Z` too (the manifest's `agen`). A
`.tar.gz` output from a tagged HEAD is a release: `bundle.sh ../agen-lokasi setup-pc-spbe-X.Y.Z.tar.gz` also writes
`manifest.json` beside it (`tools/manifest.py`, contract section 1). The `rilis` workflow does the same on the tag
and attaches both, unsigned, to a **draft** GitHub release. It stays a draft: this repo is public and the bundle
holds the private agen-lokasi. The workflow needs secret `AGEN_LOKASI_TOKEN` (read-only on agen-lokasi). Sign
offline, never on a server, with Abel's key (password-encrypted PEM, `~/.perta-pas/rilis-ed25519.pem`; `keygen`
only for a new key), then publish bundle, `manifest.json` and `manifest.json.sig` as a release with the same tag
in the private `delta-anugrah/perta-pas-rilis`, where the cloud pulls it:

```bash
uv run --no-project --with cryptography python tools/tanda.py sign manifest.json ~/.perta-pas/rilis-ed25519.pem
uv run --no-project --with cryptography python tools/tanda.py verify manifest.json wBAolald7op5MMeHl5EmFwvyI3hB+XoEeN17OZ/y47I=
gh release create vX.Y.Z --repo delta-anugrah/perta-pas-rilis setup-pc-spbe-X.Y.Z.tar.gz manifest.json manifest.json.sig
```

## Short commands (`spbe-gate`)

The installer puts `deploy/pc-spbe/spbe-gate` at `/usr/local/bin/spbe-gate`. Typed alone it lists its commands
(Indonesian); those that need root ask the sudo password themselves.

| Command                                                 | What                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| ------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `spbe-gate cek`                                         | `cek.sh` above                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `spbe-gate status`                                      | each service active or not (gate, agen-lokasi, PostgreSQL, hotspot)                                                                                                                                                                                                                                                                                                                                                                                                                             |
| `spbe-gate restart [edge\|web\|tls\|agen\|db\|hotspot]` | all four gate services, or one                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `spbe-gate log <name>`                                  | `journalctl -f` of one service (same names)                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| `spbe-gate sertifikat`                                  | `systemctl restart spbe-tls`: a new certificate after the PC's address changed                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `spbe-gate ip`                                          | the LAN and hotspot addresses, and what is joined to the hotspot (tablet, ESP32)                                                                                                                                                                                                                                                                                                                                                                                                                |
| `spbe-gate cari-kamera`                                 | pings each /24 on the LAN port (the modem's network and the devices' 10.43.0.x) and lists every host with RTSP port 554 open                                                                                                                                                                                                                                                                                                                                                                    |
| `spbe-gate palang <lane> [1\|2\|keduanya]`              | `io_check --open` with `edge.env` loaded (the ESP32 key)                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| `spbe-gate versi`                                       | the installed spbe-gate (`/opt/spbe-gate/app/.versi`, written by the installer) and agen-lokasi                                                                                                                                                                                                                                                                                                                                                                                                 |
| `spbe-gate rekaman [status\|mulai\|berhenti]`           | the ANPR cameras' recording (`spbe-rekam`): status shows recording or not, the 4 newest kept clips under `/var/lib/spbe-gate/data/rekaman` (not the pieces still judged in each camera's tmp folder), the folder's size and free disk, the last 3 log lines; `mulai`/`berhenti` enable or disable the unit (an update enables it again); one camera is switched on or off on the tablet, Developer > Perangkat > Rekaman (the unit keeps running, the recorder drops that camera in about 35 s) |
| `spbe-gate update <setup-pc-spbe-*.run>`                | shows both versions, warns the gate closes about 5 minutes, asks, runs the bundle, then `cek.sh`; over SSH it runs inside tmux session `spbe-gate-update`, so a dropped connection does not stop the install (`tmux attach -t spbe-gate-update` to get back)                                                                                                                                                                                                                                    |

It checks for no update online: the bundle is copied to the PC (USB, `scp`, later over the VPN) and still needs
internet on the PC while it installs.

## Barrier and loop (IO module, Modbus TCP)

Any Modbus TCP IO module works (Advantech ADAM-6000, Waveshare, ...): the edge writes one coil (function 05) to open
the barrier and reads one discrete input (function 02) for the loop detector.

1. Wire the barrier controller's "open" contact to a relay output and the loop detector's presence output to a
   digital input. Give the module a fixed IP on the gate LAN and note its Modbus unit (slave) id (often 1; some
   modules ignore it).
2. In `/etc/spbe-gate/config.yaml`: the module under `devices.io_modules` with `driver: modbus_tcp`, its `host`,
   `port` (502) and `unit`; per lane `io: { module: <id>, barrier_coil: <relay>, loop_input: <input> }`. Numbers are
   Modbus addresses from 0: a module whose labels start at 1 ("Relay 1", "DI1") means 0. The relay is pulsed for
   `timeouts.barrier_pulse_ms` (500 ms), so the barrier controller must open on a pulse and close by itself. Two
   barriers side by side: `barrier_coils: [<left>, <right>]` instead, which ones open per vehicle type is set in
   Developer > Setelan Gate.
3. Check it before trucks come (`spbe-edge` may keep running; stand on or drive over the loop while `--watch` runs):

   ```bash
   cd /opt/spbe-gate/app/edge
   sudo .venv/bin/python -m spbe_edge.devices.io_check --config /etc/spbe-gate/config.yaml --watch
   sudo .venv/bin/python -m spbe_edge.devices.io_check --config /etc/spbe-gate/config.yaml --open IN-1
   ```

   A wrong relay or input number shows as the wrong barrier opening or a loop that never changes; fix the config and
   check again. Then `sudo systemctl restart spbe-edge`.

While the module is unreachable the tablet's header shows a red dot with "Perangkat terputus" (dot only on a phone) and its menu shows "Palang & loop" down, `/api/health` lists it under `io`,
the barrier shows a fault and the gate keeper drives the lane by hand (Kendaraan datang / lewat). A site without an
IO module keeps `driver: sim`: the lane is then driven by hand only.

## Barrier on a USB relay board (no loop)

A USB HID relay board (VID 16c0, PID 05df, "USBRelay1/2/4/8", Linux `hidraw`) plugged into the PC SPBE can open the
barrier instead. It has no inputs, so the lane has no loop: the gate keeper taps Kendaraan datang / lewat on the
tablet, as with `driver: sim`.

1. Wire the barrier controller's "open" contact to a relay channel (NO/COM) and plug the board into the PC SPBE.
   The installer's udev rule (`/etc/udev/rules.d/70-spbe-relay-usb.rules`) lets `spbegate` use it; a board plugged
   in before that rule existed needs unplugging once.
2. In `/etc/spbe-gate/config.yaml`: `- { id: relay-usb, driver: usb_hid, host: usb, port: 1, unit: 1 }` under
   `devices.io_modules` (`host`, `port` and `unit` are unused) and per lane `io: { module: relay-usb,
barrier_coil: <channel>, loop_input: <any unique number> }`. The channel counts from 1, as printed on the board.
   Only the first board found is used.
3. Check it: `sudo .venv/bin/python -m spbe_edge.devices.io_check --config /etc/spbe-gate/config.yaml --open IN-1`
   (or `sudo spbe-gate palang IN-1`, which uses the relay numbers saved on the Palang tab)
   (the relay clicks on for `barrier_pulse_ms`, then off). Then `sudo systemctl restart spbe-edge`. A Developer can also try it from the web: Perangkat, tab Palang, Palang 1 naik (or Naik on a one-barrier lane). Two barriers
   (`barrier_coils`) and `io_check --which`: see the ESP32 section below.

## Barrier on an ESP32 WiFi relay board (no loop)

An ESP32 relay board (4 relays) on the PC SPBE's hotspot can open the barrier instead. The edge calls
`POST http://<host>:<port>/cmd` with the form field `c=pulse <relay> <barrier_pulse_ms>`; the ESP32 turns the relay off itself, so a WiFi
drop halfway never leaves the barrier open. Like the USB board it has no inputs: the gate keeper taps Kendaraan
datang / lewat on the tablet.

1. Give the ESP32 a fixed address on the hotspot (set in its firmware, or reserved on the hotspot): the config
   names it.
2. If its firmware checks a key, put it in `/etc/spbe-gate/edge.env` as `SPBE_RELAY_KEY=<key>` (0600 root; the installer keeps it when run again); the edge
   sends it in the `X-Key` header. Without a key the edge logs a warning on start. The key travels in plain HTTP, so anyone who
   knows the WiFi password can capture it: keep that password to the PC SPBE and the tablets (an HMAC of each command
   instead of a fixed key needs a firmware change). Without a key, anyone on the gate WiFi, a tablet included, can open the barrier.
3. In `/etc/spbe-gate/config.yaml`: `- { id: relay-wifi, driver: esp32_http, host: 10.42.0.37, port: 80, unit: 0,
key_env: SPBE_RELAY_KEY }` under `devices.io_modules` (`unit` is unused; leave `key_env` out for no key) and per
   lane `io: { module: relay-wifi, barrier_coil: <relay 1-4>, loop_input: <any unique number> }` (with `loops` on the module: 1..`loops`, IN and OUT of one gate the same). A lane with two
   barriers side by side lists both relays, left first: `barrier_coils: [1, 3]`; which of them opens for each vehicle
   type is set in Developer > Setelan Gate (both by default).
   Barriers with their own lowering relay list those too, in the same order: `close_coils`. Vicki's gate board has
   two portals (left, right) shared by the IN and the OUT lane, relay 1 raises the left, 2 lowers it, 3 raises the
   right, 4 lowers it; both lanes then name the same portal (only an identical `module`, `barrier_coils` and
   `close_coils` may be shared, any other reuse of a relay is refused):

   ```yaml
   lanes:
     - id: IN-1 # ...
       io: { module: relay-wifi, barrier_coils: [1, 3], close_coils: [2, 4], loop_input: 1 }
     - id: OUT-1 # ... the same gate: with loops on the board, the same loop
       io: { module: relay-wifi, barrier_coils: [1, 3], close_coils: [2, 4], loop_input: 1 }
   ```

   One relay may lower both barriers: give both the same lowering relay, e.g. `barrier_coils: [2, 4]`,
   `close_coils: [3, 3]` (relay 2 raises Palang 1, 4 raises Palang 2, 3 lowers both; tab Palang then shows one
   "Palang 1 & 2 turun" button). Either barrier going down then takes the other with it, so the edge lowers only
   once no lane of that portal still holds it.

   The relay numbers can also be changed without SSH: Developer > Perangkat > Palang > **Nomor relay**. The edge
   checks them like the config (a clash with another lane is refused), keeps them in its database (table
   `barrier_relays`) over config.yaml's, uses them at once and again after every restart; `spbe-gate palang <lane> [1|2|keduanya]` uses them too (it loads
   edge.env and runs as spbegate). `io_check` run by hand needs the same (`. edge.env` and
   `runuser -u spbegate --`); otherwise, or with the DB down, it falls back to config.yaml's numbers with a warning,
   so its pulse may go to another relay than the tab shows. To go
   back to config.yaml, type its numbers there again.

   The barriers go down once the vehicle that was let through passes (Kendaraan lewat on the tablet). A vehicle that
   backs out before the barrier opened lowers nothing, so the other lane's truck is never under a falling barrier.
   A Palang Darurat raise (the red button on the Gate page) holds the portal: the automatic lowering is skipped until
   the emergency Turun or "Selesai darurat". The hold lives in the edge's memory only, so restarting spbe-edge ends it;
   a raised barrier still stays up until a Turun (the gate lowers only after a pass). Only a lane with lowering relays
   (`close_coils`) is held. A hand Turun on a portal where a lane has no loop: the web asks the gate keeper to confirm ("Pastikan tidak ada kendaraan di bawah palang") before sending; a call without `confirm_no_loop` gets 409 `NO_LOOP_CONFIRM`.
   Outside 50-10000 ms in `timeouts.barrier_pulse_ms` the pulse is refused (502 `RELAY_FAILED`).
   For `timeouts.barrier_reverse_s` (default 6 s) after any lowering, also one whose answer was lost, a loop of that portal going occupied raises the
   barrier again at once, with the critical alert `BARRIER_REVERSED` (docs/SPEC-EDGE.md §3.4). The watch starts before the
   first lowering and asks an ESP32 directly every 0.2 s, so it does not wait for the board's push.
   A pass ends only after the loop was occupied for `timeouts.passing_min_s` (default 3 s, not needed in `config.yaml`).

   **Loop detectors on the ESP32** (firmware with `GET /loop`, 2026-12-18): add `loops: <how many>` to the module
   (`- { id: relay-wifi, driver: esp32_http, host: 10.42.0.37, port: 80, unit: 0, key_env: SPBE_RELAY_KEY, loops: 2 }`)
   and give each lane the ESP32's loop number as `loop_input` (1 or 2, as wired). IN-1 and OUT-1 through the one gate
   take the same number: the loop is the gate's, and the RFID tag says which lane the truck is on (a shared loop starts
   no pass by itself; it ends one only once the barrier was raised and it was occupied for `timeouts.passing_min_s`, default 3 s;
   shorter: the barrier stays up and the tablet shows Selesai). The tablet's Kendaraan datang / lewat give way to it, and a
   barrier never lowers while the loop is occupied or the ESP32 does not answer (it is asked afresh right before).
   The edge asks `GET /loop` at most every 5 s (1 s while a loop is occupied), less often while the ESP32 is down (up to 60 s). The ESP32 pushes each
   change to the loop door on the hotspot, `http://10.42.0.1:8039/api/devices/loop` (its `SERVER_URL`, or its
   /settings page), with the same `X-Key`, so the key is required here (`SPBE_RELAY_KEY` in edge.env). Not port 8010:
   the web app listens on 127.0.0.1 only. kunci.sh opens 8039 to the hotspot only; without the PC's own hotspot the
   door does not listen and the 5 s reads stay the only source. Each push shows on Perangkat > Palang, Lalu lintas
   ESP32 (a refused key with `X-Key` red).

   The installer asks all of this itself: pick "Relay WiFi ESP32" as the lane's IO module, then the number of loops
   (default 2), the raising and lowering relay and the loop (defaults 1, 2, 1); "Sama dengan jalur sebelumnya" on the
   OUT lane takes the IN lane's numbers, so both name the one portal and loop. It writes `key_env: SPBE_RELAY_KEY`,
   never the key: its summary says whether `SPBE_RELAY_KEY` is in edge.env. A second barrier (`[1, 3]` / `[2, 4]`) is
   set afterwards on Perangkat > Palang, Nomor relay. A rerun that keeps the existing config never rewrites it; its
   summary warns about an ESP32 module without `loops` or `key_env`. Without `loops` the barrier goes down only on
   the tablet's Selesai, and on a shared gate the OUT tablet says "Jalur masuk masih dipakai…" while IN holds a truck.

   An already installed PC: add `loops: 2` to the ESP32 line under `devices.io_modules` in
   `/etc/spbe-gate/config.yaml`, give IN-1 and OUT-1 the same `loop_input: 1` (keep their `barrier_coils` and
   `close_coils` as the Palang tab shows), make sure `SPBE_RELAY_KEY=<key>` is in `/etc/spbe-gate/edge.env`, then
   `sudo systemctl restart spbe-edge` and `sudo bash /opt/spbe-gate/app/deploy/pc-spbe/kunci.sh` (opens 8039 to the
   hotspot). Check it with `spbe-gate log edge`: a tag not counted logs at INFO once per tag and reason every 30 s.

   Bench test with no PC SPBE (the ESP32 on another WiFi, a laptop on the same one): from `edge/`,
   `SPBE_RELAY_KEY=<the firmware's key> uv run python -u -m spbe_edge.devices.esp32_loop --esp32 <ESP32 IP>`
   listens on the laptop's port 8039 with the same door code and prints `GET /loop` and every push; set the
   firmware's URL to `http://<laptop IP>:8039/api/devices/loop` for it. No ESP32 at all:
   `uv run python -m spbe_edge.sim.esp32 --key k --push http://127.0.0.1:8039/api/devices/loop` fakes one on
   127.0.0.1:8090 (type `1` or `2` to toggle a loop, `down` / `up` to drop off and back on the WiFi, `q` to quit);
   point the bench test at it with `SPBE_RELAY_KEY=k ... --esp32 127.0.0.1 --port 8090 --listen 127.0.0.1`.
   Bench test flags: `--port` (ESP32's, 80), `--loops` (2), `--listen` (0.0.0.0); it exits without `SPBE_RELAY_KEY`.

4. Check it: `sudo .venv/bin/python -m spbe_edge.devices.io_check --config /etc/spbe-gate/config.yaml --open IN-1`
   (two barriers: add `--which 1`, `2` or `keduanya`, the default (`kiri`/`kanan` still work); `--close IN-1` pulses the lowering
   relays the same way, after reading the loops of every lane on the portal: refused while one reads a vehicle, cannot be read, or the lane has no loop; add `--force` only when you stand at the barrier and see it clear), then `sudo systemctl restart spbe-edge`. Developer > Perangkat, tab Palang shows whether it answers and its relays
   (`1000` = relay 1 on) and has the raise and lower buttons per barrier (Palang 1, Palang 2); IN and OUT sharing one portal show as one row, "Gate 1 (masuk & keluar)"; any other lane is "Palang 1", "Palang 2" by its place in the config; no lane codes are shown. Turun is refused (409, shown in words) while the loop sees a vehicle, cannot be read, or the portal's other lane still uses the barrier; a portal held by Palang Darurat shows "Mode darurat aktif". Every press, from this tab or Palang Darurat, is listed in the web Logbook, table "Tombol palang manual". Tab Loop shows each lane's loop as the gate reads it (Ada kendaraan / Kosong), live: step on the loop to check it.

ESP32 from a tablet or laptop (development): the hotspot keeps its clients apart (`ap_isolate=1`, so someone
who learnt the WiFi password cannot reach the relay), so only the PC reaches the ESP32. A Developer opens
Perangkat, tab Palang, **Buka akses 60 menit**: the edge then listens on `http://10.42.0.1:8037/` and passes it
to the ESP32's host and port from config.yaml, for 60 minutes (or until **Tutup akses**, or an edge restart).
kunci.sh opens 8037 to the hotspot only; nothing listens there while access is closed. It carries TCP only (the
ESP32's page and `/cmd`), not an Arduino OTA upload (the ESP32 connects back to the laptop): flash by USB.

To see what passes between the PC and the ESP32, the same tab shows **Lalu lintas ESP32**: the last 50 commands
the edge sent and the board's answers, and, after **Dengarkan 60 menit**, anything the board sends to
`http://10.42.0.1:8038/` (any method and path, answered `OK`, shown raw with its sender and whether its X-Key
matched). kunci.sh opens 8038 to the hotspot only; nothing listens there while the inbox is closed. Kept in the
edge's memory only.

## Gate speaker (voice clips on the mini PC)

When Developer > Setelan Gate sends the voice clips to the gate (or both), the edge plays them on the PC's own
speaker with `aplay` (docs/SPEC-EDGE.md §4.5). The installer installs `alsa-utils`, and the edge service runs with
`SupplementaryGroups=audio`, so it can open `/dev/snd`.

1. Plug in the USB speaker / sound card and list it: `aplay -L` (e.g. `plughw:CARD=Device`).
2. In `/etc/spbe-gate/config.yaml`: `speaker: { driver: aplay, device: "plughw:CARD=Device" }` (empty `device`:
   ALSA's default). A config written before this has no `speaker` line, which is `driver: off`: nothing plays at
   the gate until it is added.
3. `sudo systemctl restart spbe-edge`, then in Developer > Setelan Gate, panel "Keluaran suara", pick "Speaker gate"
   and a clip and press "Tes suara" (it plays to the output picked, saved or not). Success means the clip is queued,
   not heard, so listen at the gate. "Speaker gate belum diaktifkan di config mini PC": step 2 is missing or the edge
   was not restarted. Nothing heard: `journalctl -u spbe-edge` (`speaker: ... not played`, at most once a minute), or
   try aplay directly: `sudo -u spbegate aplay -q -D plughw:CARD=Device /opt/spbe-gate/app/edge/spbe_edge/assets/suara/gerbang_terbuka.wav`.
   The gate itself never waits for the speaker.

## Receipt printer (bon, USB)

The SOP flow prints an 80 mm ESC/POS receipt (docs/FLOW-GATE.md) on a thermal printer on the PC's USB port. Linux's
`usblp` driver shows it as `/dev/usb/lp0` (`edge/spbe_edge/devices/printer.py` writes to `/dev/usb/lp*`; no such file
means no printer). The edge service user `spbegate` needs the `lp` group, which the installer does not grant yet
(TODO T-74): `sudo usermod -aG lp spbegate`, then `sudo systemctl restart spbe-edge`.

## Gate CCTV (cloud relay)

Pertamina and the MOR watch the gate camera live in BPT Auto (bpt spec
`docs/superpowers/specs/2026-12-20-gate-cctv-live-design.md`): the cloud's relay pulls `rtsp://relay:<secret>@<PC
tailnet IP>:8554/gate` over the Headscale VPN, only while someone watches. `install.sh` runs
`deploy/pc-spbe/cctv.sh <kode SPBE>` after the services start (also on its own:
`sudo bash /opt/spbe-gate/app/deploy/pc-spbe/cctv.sh <kode SPBE>`); a skip or a failure there never stops the gate.

- **Asks** (hidden, only what is missing, only on a terminal): the camera's IP (default 10.43.0.10, the EZVIZ CS-C8C),
  its code (on the camera's sticker; letters and digits) and the relay's tailnet IPv4 (100.64.0.0/10). An empty code
  or relay address prints "Kamera CCTV dilewati" and installs nothing for it; so does a run without a terminal.
- **The relay secret**: 32 letters and digits, made on the first install (only on a terminal) and printed once,
  straight to the terminal (`/dev/tty`, never into a `tee`'d log), with the line to put it in the cloud's vault as
  `live_kamera_pass[<kode SPBE>]` (bpt `deploy/ansible/roles/live`); the install waits for Enter so the rest of its
  output does not scroll it away. The PC keeps only MediaMTX's argon2id hash (t=3, m=64 MiB, p=4, as bpt's
  `tools/cctv_lokal.sh`). Lost: `sudo rm /etc/spbe-cctv/relay-hash`, run `cctv.sh` again, update the vault.
- **MediaMTX** v1.22.1, pinned with its SHA-256 in `deploy/pc-spbe/cctv/mediamtx.versi`: `bundle.sh` downloads it
  once into `~/.cache/spbe-gate` (checked), puts the tar.gz in the bundle (`PC_ARCH=arm64` for an ARM test VM), and
  `cctv.sh` checks it again before installing `/opt/spbe-cctv/mediamtx`; nothing is downloaded for it on the PC.
- **Config** `/etc/spbe-cctv/mediamtx.yml` (0600 `mediamtx`), rendered with the PC's `python3-jinja2` from
  `deploy/pc-spbe/cctv/pc.yml.j2`, a byte-identical copy of bpt `deploy/live/pc.yml.j2` (change it there first, copy
  it here): RTSP over TCP on the tailnet address only, user `relay` from the relay's address only, every other
  listener off; the camera's HEVC sub stream `/Streaming/Channels/102` becomes H.264 768x432 by ffmpeg on demand
  (`TRANSCODE=0` in `/etc/spbe-cctv/setelan`: relayed as is, for a camera switched to H.264). The camera code is also
  in `/etc/spbe-cctv/kamera-kode` (0600 `mediamtx`); `setelan` and `relay-hash` are 0600 root. A rerun keeps all
  three and asks nothing. The only other service that gets the code is the edge (below).
- **Photo per pass** (bpt spec `docs/superpowers/specs/2026-12-21-spbe-foto-gate-twin-design.md`): `install.sh`
  writes `SPBE_CCTV__URL` (MediaMTX's `kamera_url` exactly: the same IP, code and `KAMERA_PATH` from `cctv.sh`, today
  the sub stream `/Streaming/Channels/102`) and
  `SPBE_CCTV__FOTO_DIR=/var/lib/spbe-gate/data/foto-gate` into `edge.env` after `cctv.sh`, and restarts the edge when
  that changed. The edge reads one frame in process (OpenCV, so the code never reaches a command line) when the
  barrier opens at gate-in and at gate-out, keeps it as WebP (shrunk to 960 px wide, never enlarged: the 102 stream stays 768 px), and agen-lokasi takes it from the serah API
  (`/v1/outbox/photos`) to the cloud; the file is deleted once acked. A camera that is slow (over `cctv.timeout_s`,
  4 s) or offline logs a warning and the pass goes on without a photo. An update from the cloud
  (`--perbarui-pasang`) writes the same two `SPBE_CCTV__*` lines, so an updated PC takes photos too. With
  agen-lokasi away, at most 5000 photos or 500 MB wait on disk (a newer one is dropped with a log line), and one
  unsent for 7 days is given up.
- **Plate photo of every passing** (`edge/spbe_edge/event_evidence.py`): made by `spbe-rekam` from the finished recording files, only
  in `SPBE_RECORDING__MODE=terus` with "Catat semua kejadian gate" on, into the same folder as the next item. It loads the plate models
  into `spbe-rekam` then (several hundred MB more; `OOMScoreAdjust=500`: short of memory, this service goes before the edge and Postgres), and logs `evidence stopped: ...` when it fails, or `evidence <file>: ..., given up` for a file passed over after two tries; the recording goes on.
  For a loop passing with something that is not clearly a truck it also loads the road user model (YOLOX-tiny), for that passing only (SPEC-EDGE 3.8).
  - The switch alone is not enough: `recording.mode` is `gerakan` by default and the installer does not change it; `spbe-rekam` then logs one WARNING naming the setting. Add
    `SPBE_RECORDING__MODE=terus` to `/etc/spbe-gate/edge.env` and run `sudo systemctl restart spbe-rekam`. Check first that the disk lasts: `terus` writes 44 GB a day for a camera at
    4 Mbit/s and 68 GB at the 6.3 Mbit/s of the 2026-12-28 recordings, so 100 GB hold about 1.5 to 2 days of one camera, half of that with two.
  - Only cameras whose Rekaman switch is on (tablet, tab Rekaman) are looked through. `spbe-gate rekaman berhenti` stops the evidence too: passings that waited for it then stay without a photo and say
    `NO_RECORDING` only after a day.
  - After a restart `journalctl -u spbe-rekam` shows `evidence <camera>: key frames 1.0 s apart` with the first file, then one line per vehicle (event id, way, verdict; no plate), and one line when a
    camera is blind (dark, or the empty road not known), sees again, or the work is more than 30 minutes behind. A passing the road user model looked at logs `evidence: event <id>, N pictures looked at, <result>`, or `evidence: a passing not looked at: <error type>` when it failed.
- **Photo of a vehicle without a pass** (`edge/spbe_edge/event_photos.py`): in `/var/lib/spbe-gate/data/foto-kejadian`,
  the folder beside `SPBE_CCTV__FOTO_DIR`, with no variable of its own (an older release refuses an unknown one, so a
  rollback could not start). Only while Setelan Gate's "Catat semua kejadian gate" is on; same camera, format and limits
  as above, but handed over by `/v1/outbox/event-photos`. The edge makes the folder with the first photo. Needs
  agen-lokasi 1.7.0 and bpt cloud v0.0.159 or later; with an older one the events (at most 90
  days) and their photos (at most 500 MB) stay on the PC.
- **Service** `spbe-cctv` (user `mediamtx`, no login, no home; `Restart=always`, sandboxed): `/opt/spbe-cctv/mulai`
  reads the PC's address on `tailscale0` (the one `tailscale ip -4` prints) at every start and writes it into the
  runtime copy of the config; with no address yet it exits and systemd tries again, first after 10 s, backing off to
  once every 5 min (`RestartSteps`, `RestartMaxDelaySec`), so it comes up after tailscaled (at most 5 min late) and a
  PC not yet on the VPN logs a few hundred lines a day. Without tailscale on the PC it keeps retrying and
  `spbe-gate cek` says so. `CPUWeight=20`, `Nice=10`: ffmpeg yields the CPU to the gate's face and plate inference.
- **Firewall**: 8554 is open on `tailscale0` only (agen-lokasi's `install.sh --spbe`); the VPN policy lets only the
  relay reach it. ⚠️ Not verified on a real join (bpt plan Task 8): tailscale's own `ts-input` chain normally
  accepts tailscale0 traffic before ufw's chains, so the real limits are the Headscale ACL (relay → PC:8554 only)
  and MediaMTX's `ips` (user `relay` from the relay's address only), not this rule.
- **Check**: `spbe-gate cek` prints "CCTV relay: aktif", "tidak dipasang" (INFO) or "gagal (<reason>)", among them
  "alamat VPN berubah" when MediaMTX does not listen on the current tailscale0 address (`mulai` reads it only at
  start: `sudo systemctl restart spbe-cctv`). Known, separate ticket: `cek`'s certificate line flags the tailnet
  address when tailscale came up after `spbe-tls` started (every reboot once on the VPN); RTSP does not use that
  certificate.
- **Updates**: `--perbarui-pasang` reruns `cctv.sh` without a terminal when CCTV is already set up (`relay-hash`
  there): it brings the release's MediaMTX, template and unit in, asks nothing, prints no secret, and a CCTV failure
  only prints a PERINGATAN. A PC without CCTV gets it only from a run on a terminal (the `.run` installer or
  `cctv.sh`), since the code and the new secret need a person. `--perbarui-kembali` reruns it the same way from the
  release it went back to (skipped when that release has no `cctv.sh`), so a gate rollback for any reason also brings
  CCTV back; `bangun` leaves it alone. The updater (agen-lokasi 1.2.1+) never rolls a release back for the "CCTV
  relay" `cek` line alone: it only logs it, so a broken CCTV in a release stays broken until the next one or a
  `cctv.sh` run by hand, while the gate update stands.
- **Known limits**: every `pasang`/`kembali` restarts `spbe-cctv` even when nothing changed, so a live viewer drops
  for a few seconds. The restart backoff only resets on a manual start or restart, so after a long no-VPN loop a crash
  days later can wait up to 5 min before the next try.
- **No secret without a terminal**: a new relay secret is made only when stdin is a terminal and `/dev/tty` opens;
  otherwise (cloud updater, a pipe, `setsid`) `cctv.sh` prints "Kamera CCTV dilewati: rahasia relay belum ada ..."
  and installs no hash.
- **Packages**: `ffmpeg` (universe), `python3-jinja2` and `python3-argon2` are installed on every PC SPBE, also when
  CCTV is skipped, so a later run of `cctv.sh` needs no internet; an apt failure stops the install as any package does.

## Plate read fallback through Claude (pilot only)

From the moment a pass is IDENTIFYING, and on every press of "Baca plat lagi", alongside the local read, the edge can send one frame of the lane's ANPR camera, or a close-up of the plate the local read found, to the
Anthropic API, and compare Claude's plate with the local one: the tag's plate wins, else Claude's (`docs/SPEC-EDGE.md` §5). Off by default. To switch it on:

1. Make a key in a dedicated Anthropic workspace with a spend limit (every pass, and every "Baca plat lagi" press, costs one to `max_tries` (3) calls, as many again on the frames from before the tag, plus at most one that checks a local read that is not the tag's plate (at most 7): Claude reads alongside the local read; one press at a time per lane, 409 `REREAD_BUSY`). The tablet never says Claude reads; only Developer > Kamera ANPR does.
2. Add it to `/etc/spbe-gate/edge.env` by hand, like `SPBE_RELAY_KEY`: `SPBE_ANTHROPIC_KEY=<key>` (the file stays
   0600 root). Never put the key in config.yaml. The installer keeps it when run again or updated.
3. In `/etc/spbe-gate/config.yaml` under `anpr:`: `claude: { enabled: true }` (model `claude-sonnet-5-5`,
   `timeout_s: 4` and `key_env: SPBE_ANTHROPIC_KEY` are the defaults), then `sudo systemctl restart spbe-edge`.
   Enabled without the key, the edge logs a warning on start and runs without the fallback.
4. Check: `journalctl -u spbe-edge -f | grep claude`. Each try writes `claude try 1/3 on lane IN-1: <plate>`
   (or `no plate`, `the plate camera sent no picture` when the camera is off or unreachable, or `failed: <ExceptionType>`;
   a compared read writes `lane IN-1: local read <plate>, claude <plate | the same | no answer>`;
   a refused call reads `claude plate read failed: HTTP <code>`, 401 wrong key, 429 limit), plus `claude plate read: ...` (the edge logs INFO since v0.1.22; before,
   only warnings reached the journal).

`spbe-rekam` asks Claude too, with the same setting and key, for the plate photos above (only in `recording.mode: terus` with "Catat semua kejadian gate" on): once per vehicle whose plate it could not read, with
the cut-out of the whole vehicle (the driver may be in it), or whose plate differs from its tag's, with a close-up of the plate; at most 100 a day. After changing the key or the config also run
`sudo systemctl restart spbe-rekam`; its lines are `claude plate read failed: ...` and `claude plate read: ...` in `journalctl -u spbe-rekam`.

Limits: it needs internet (offline the tag's plate stands in as if read, no flag); unless it checks a local read (a plate close-up), the whole frame goes to
Anthropic, and a driver's face may be in it through the windshield (open PDP question, `docs/OPEN_QUESTIONS.md`); a
key per PC is a pilot shortcut, to be routed through the cloud (bptauto) before rollout (`docs/TODO.md`).

## What it sets up

| Where                                     | What                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| ----------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/opt/spbe-gate/app`                      | the app, root-owned, built on the PC (`pnpm install`, `next build`, `uv sync --no-dev`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| `/opt/spbe-gate/node`, `bin/uv`, `python` | Node (`.nvmrc`), pnpm (`packageManager`) and uv, pinned and checksum-verified                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| user `spbegate`                           | runs `spbe-edge` (127.0.0.1:8011, hand-off 127.0.0.1:8471), `spbe-web` (127.0.0.1:8010), `spbe-tls` (https 0.0.0.0:8443, CA page 0.0.0.0:8009) and `spbe-rekam` (the ANPR cameras' recording, its own service so an edge restart does not cut it; low CPU priority; `spbe-gate log rekam`; an update restarts it on the new release, a rollback to a release without it turns it off; `cek` line "rekaman")                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| `/etc/spbe-gate/tls`                      | the PC's own CA (`ca.key` 0600 root, made once) and the HTTPS certificate (`server.key` 0640 root:spbegate), from `deploy/pc-spbe/tls.sh`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| PostgreSQL                                | role `spbegate`, DB `spbe_edge`, peer auth over the local socket: no password anywhere; restarted 5 s after a crash (drop-in `postgresql@.service.d/spbe-restart.conf`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| `/etc/spbe-gate/edge.env`                 | 0600 root (systemd `EnvironmentFile`): `FACE_TEMPLATE_KEY` (made once, never replaced: every enrolled face is encrypted with it), `SPBE_DB__URL`, `SPBE_SITE__CODE`, `SPBE_SERAH__TOKEN_FILE`, `SPBE_CONFIG`, `SPBE_EVIDENCE__DIR`, `SPBE_RECORDING__DIR`, `SPBE_CCTV__FOTO_DIR`, `SPBE_CCTV__URL` (the gate camera's code; only once `cctv.sh` set it up); by hand `SPBE_RELAY_KEY` (optional, esp32_http) and `SPBE_ANTHROPIC_KEY` (optional, the Claude plate fallback, pilot)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| `/etc/spbe-gate/web.env`                  | 0600 root: `APP_ENV=prod`, `SESSION_SECRET` (made once), `DATABASE_URL`, `AGEN_TOKEN_FILE`, `SUPERVISOR_PIN` empty                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| `/etc/spbe-gate/serah-token`              | 0600 `spbegate`, a copy of agen-lokasi's `/etc/perta-pas/serah-token` for the hand-off and the Aktivasi PC screen; run the installer again after rotating it                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| `/etc/spbe-cctv`, `/opt/spbe-cctv`        | the gate CCTV (above): user `mediamtx` runs `spbe-cctv` (RTSP on the tailnet address :8554 only); config, camera code and relay hash 0600                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| `/usr/local/bin/spbe-gate`                | the short commands above                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `/var/lib/spbe-gate/data`                 | QC signatures; `frames/`: the evidence photos (plate and face per pass, deleted after 90 days; face photos need a DPIA before the pilot), with `frames/face-failures/`: one picture per failed face scan (deleted after 7 days, at most 1000, shown to a Developer only, sent to the cloud by agen-lokasi); `foto-gate/`: the gate CCTV photos waiting for agen-lokasi; `foto-kejadian/`: the gate events' photos waiting for agen-lokasi (at most 500 MB unsent, made with the first photo); rekaman/<camera code>/: the ANPR cameras' recording (`spbe-rekam`, edge `python -m spbe_edge.recording`), by default (`recording.mode: gerakan`) only the 30-second MP4s where a truck moved and a plate was read, named by their UTC start (pieces still judged in `<camera code>/tmp/`, outside the 100 GB count; without the gate's plate models every piece with motion is kept; `mode: terus` keeps every 10-minute file), the oldest deleted past 100 GB or under 10 GB free; an update from the cloud adds `SPBE_RECORDING__DIR` to `edge.env` when missing |

The Site and lanes come from `python -m spbe_edge.provision` (edge/spbe_edge/provision.py): a rerun updates the Site,
soft-deletes a lane taken out of the config and restores one put back; a DB holding another SPBE is refused, and so is
a PC already installed for another SPBE. An unfilled config (still the template), the activation and the SPBE are
checked before the running services are stopped, so such a refusal leaves the gate as it was; an invalid config, a
failed build or a failed migration leaves it stopped.

## Network

The PC works on any client modem with no setting there. One LAN cable goes from the modem to a switch; the PC, the
plate cameras, the RFID readers and the IO modules all sit on that switch. `install.sh` runs
`deploy/pc-spbe/jaringan.sh` (safe to rerun) before the services start:

- **Internet**: the LAN port takes its address from the modem by DHCP, as Ubuntu set it up. A client network that
  needs a static address or a proxy is the one case set by hand (netplan).
- **Devices**: the LAN port also holds the fixed address 10.43.0.1/24 (a systemd-networkd drop-in
  `spbe-alat.conf` beside the port's own network file, whatever netplan named it), and every device gets a fixed
  address in 10.43.0.0/24 with no gateway, set once at the office. They are then found the same way at every SPBE and
  cannot reach the internet. A modem that itself uses 10.43.0.x is refused with a warning.
- **Tablet**: its own Wi-Fi hotspot on the PC, 10.42.0.1/24, SSID `SPBE-GATE-<kode SPBE>` (hostapd, WPA2,
  `ap_isolate=1` so Wi-Fi clients cannot reach each other; DHCP and NAT by systemd-networkd's
  `/etc/systemd/network/20-hotspot.network`; DNS is the PC itself, systemd-resolved listening on 10.42.0.1
  (`/etc/systemd/resolved.conf.d/spbe-hotspot.conf`), so an offline PC fails a lookup at once instead of a 5 s wait). The first install makes a random Wi-Fi password and prints it once
  (later: `sudo grep wpa_passphrase /etc/hostapd/hostapd.conf`); a rerun keeps an existing hostapd.conf. The tablet
  reaches the gate and the internet only: `spbe-hotspot-fw` (`/etc/spbe-hotspot.nft`) drops its traffic to the
  client's network and the devices'. The HTTPS certificate always names 10.42.0.1 (`tls.sh`), so a new modem never
  breaks the tablet. A PC without Wi-Fi, or with NetworkManager, gets no hotspot: the tablet then joins the client's
  LAN. The hotspot's Wi-Fi card is never the PC's internet. Joining it to a Wi-Fi network by hand leaves another
  `.network` file that matches the card ahead of `20-hotspot.network`, so the tablet gets no address afterwards
  (pc-spbe-01, 2026-12-17; the fix is in the setup-pc-spbe skill, "Common problems"). With no LAN cable, use USB
  tethering or a USB dongle.
- **A device that moved**: the edge learns each network device's MAC and, when one stays unreachable, looks for that
  MAC on the PC's networks and follows it to its new address (`docs/SPEC-EDGE.md`, device finder).

Device addresses (the same at every SPBE; the installer's examples use them):

| Device                 | Address          |
| ---------------------- | ---------------- |
| PC SPBE                | 10.43.0.1        |
| Plate (ANPR) cameras   | 10.43.0.11-19    |
| RFID readers           | 10.43.0.21-29    |
| IO modules             | 10.43.0.31-39    |
| Barrier relay on Wi-Fi | hotspot, by DHCP |

Risk: the devices share the switch with the modem, so someone on the client's network who sets a 10.43.0.x address
by hand reaches them. Change every camera's and reader's admin password from the factory one. A USB-LAN adapter later
moves the switch off the modem with the same addresses.

## Locked down

The PC sits at the client's site, so `install.sh` ends with `deploy/pc-spbe/kunci.sh` (safe to rerun; also on its own:
`sudo bash /opt/spbe-gate/app/deploy/pc-spbe/kunci.sh`):

- **Firewall** (`ufw`): incoming closed except SSH (sshd's own ports, `ufw limit`: more than 6 connections in 30 s
  from one address are refused for a while, so a tool opening many SSH sessions waits) and the gate's 8443 and 8009
  (and, from the hotspot only, 8037 the ESP32 bridge and 8038 the ESP32 inbox, each listening only while a Developer opened it on Perangkat > Palang, and 8039 the ESP32's loop pushes, listening while a board has `loops`).
  With the hotspot (`/etc/systemd/network/20-hotspot.network`) those two are open to 10.42.0.0/24 only, plus DHCP, DNS
  (port 53, the PC's own resolver) and forwarding from it for the tablet's internet, so nobody on the client's LAN reaches the gate; without a hotspot they
  are open to every network. Rules go by address, not by card name, so a new Wi-Fi card changes nothing, and strict
  reverse-path filtering (`/etc/sysctl.d/60-spbe-gate.conf`, `rp_filter` 1 on every card) drops a packet that claims a
  hotspot address but comes in on the LAN cable. Outgoing stays open: cameras, RFID readers and IO modules are all
  called by the PC. Rules others added stay.
- **SSH**: the team's public keys in `deploy/pc-spbe/ssh-tim.pub` (one per line; today the office Windows laptop) are
  added to the installing user's `~/.ssh/authorized_keys`. `/etc/ssh/sshd_config.d/10-spbe-gate.conf` then refuses
  root and passwords: only a laptop with a listed key gets in over SSH. Lose that laptop and the PC is reachable only
  at its keyboard, so add a second key (another team laptop) to `ssh-tim.pub`. A key leaves the PCs only when it is
  removed from the file and the installer runs again on each PC (by hand from `authorized_keys` until then).
- **Power button and Ctrl+Alt+Del** do nothing (logind and system.conf drop-ins, `ctrl-alt-del.target` masked). A
  long press on the power button still cuts the power.
- **GRUB**: a password (typed at the install, at least 12 characters, kept at the office, never on the PC) for editing
  a boot entry or opening GRUB's console, so `init=/bin/bash` no longer gives a root shell; the normal entries boot
  without it (`--unrestricted` in `/etc/grub.d/10_linux`) and the recovery entries are gone. Without a terminal it
  is skipped and `cek.sh` fails on it. If a Linux entry would still ask for the password, it puts everything back.
  A grub-common upgrade that restores `10_linux` leaves the PC bootable without the password (`01_spbe-gate` emits
  nothing then) until the next apt run, whose hook `/usr/local/sbin/spbe-grub-pulih` (`/etc/apt/apt.conf.d/99spbe-grub`)
  puts `--unrestricted` back and runs `update-grub`.

Not done by the installer (by hand, per PC): a BIOS password with USB boot off (else a USB stick bypasses all of the
above), disk encryption (LUKS with TPM, needs a reinstall; until then a removed disk exposes the faces and
`FACE_TEMPLATE_KEY`), and the locked panel box.

## Back up

`/etc/spbe-gate` (above all `FACE_TEMPLATE_KEY`: without it the enrolled faces cannot be read) and the `spbe_edge` DB.
