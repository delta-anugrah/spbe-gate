---
name: setup-pc-spbe
description: Installs a PC SPBE from zero (BIOS, Ubuntu Server, the one-file installer, activation, tablet, check) or reinstalls or updates one, by walking the checklist in deploy/pc-spbe/README.md. Use when preparing a PC SPBE for a site, reinstalling or updating one, checking one on site, or testing the tablet camera before a mini PC is there.
disable-model-invocation: true
---

# Set up a PC SPBE

A PC SPBE is the mini PC at the SPBE: spbe-gate (edge, web, HTTPS for the tablet) and agen-lokasi on one machine. The
gate tablet is only a browser on the PC's own hotspot. The steps are the checklist **"From zero: the checklist"** at
the top of `deploy/pc-spbe/README.md` (sections A to G, plus "Reinstalling a PC that already runs"). Walk it in order
and tick each step with the person at the PC; do not copy it here. The office runbook for activation and alarms is
agen-lokasi's docs/runbook-aktivasi.md.

## What Claude does, what the person does

- Claude: build the bundle (A3), prepare the reinstall backup commands, read the output of the installer and `spbe-gate cek` and
  explain each GAGAL line.
- The person at the PC: BIOS, the Ubuntu installer, every password and PIN (activation code, Developer PIN, Wi-Fi,
  GRUB, BIOS, the gate camera's code, the CCTV relay secret it prints once for the cloud's vault). Never ask them to
  paste a password, PIN or secret into chat.

## Build the bundle (checklist A3)

1. This repo at the dev branch (a clean worktree), agen-lokasi with a fresh `git fetch` (the bundle takes its main
   branch from origin).
2. Tag the version first (Abel 2026-12-18): `git tag -l 'v*'`, bump the patch (minor for a feature round; the first
   is v0.1.0), tag the dev commit you build and push the tag. Pushing a vX.Y.Z tag also starts the `rilis` workflow
   (T-63): it needs agen-lokasi's main branch tagged with a version and the `AGEN_LOKASI_TOKEN` secret, and attaches
   setup-pc-spbe-X.Y.Z.tar.gz and its unsigned manifest.json to a draft release for the cloud update path
   (deploy/pc-spbe/README.md "Update from the cloud"). The .run file below is still built by hand.
   Untagged, `deploy/pc-spbe/bundle.sh` names the file by `git describe --tags --always`: a commit hash, or `vX.Y.Z-N-g<hash>`.
3. From this repo's root, once the model edge/models/minifasnet_fused.onnx exists (`make models`):
   `deploy/pc-spbe/bundle.sh <agen-lokasi checkout> setup-pc-spbe.run`.
4. Give the person the version line (setup-pc-spbe-vX.Y.Z), the SHA-256 and the file's absolute path.

## SSH after the install

The installer turns SSH passwords off and allows only the keys in `deploy/pc-spbe/ssh-tim.pub`. A machine whose key
is not in that file (a Mac Claude runs on included) can no longer reach the PC: add its public key to the file in a PR
and build the bundle again before the install, or work at the PC's keyboard.

## Update an installed PC (no reinstall)

1. Build a new bundle from `dev` (above).
2. Copy it to the PC (`scp`) and run `spbe-gate update <file.run>` there (older install: `sudo bash <file.run>`). It
   shows both versions, asks, and over SSH runs inside tmux (`tmux attach -t spbe-gate-update` after a drop). It
   shows the installed lanes and offers to keep them; an activated PC is not activated again. The PC needs internet
   while it builds, and the gate is closed about 5 minutes: outside operating hours.
3. Run the check (`spbe-gate update` ends with it).

The cloud path (agen-lokasi's updater, once its release key is set): the PC runs the new bundle's
`install.sh --perbarui-bangun/--perbarui-pasang` itself and `--perbarui-kembali` on a failure; from the first swap
/opt/spbe-gate/app is a link into `/opt/spbe-gate/rilis/<v>`, and the manual .run path above still works on it.

## Test the tablet before a mini PC is there

A multipass VM on a Mac is not reachable from the tablet (NAT). The Mac can forward to it:

1. Install the bundle in the VM (its own test code; `printf` the menu answers when there is no terminal, see the
   README).
2. Add the Mac's Wi-Fi address to the VM's certificate with a drop-in
   /etc/systemd/system/spbe-tls.service.d/mac.conf: `[Service]` then
   `Environment="TLS_IPS=<VM address> <Mac address> 127.0.0.1"`; then
   `sudo systemctl daemon-reload && sudo systemctl restart spbe-tls`.
3. On the Mac: `node apps/web/tools/teruskan-port.mjs <VM address>` (ports 8443 and 8009; allow node when macOS asks).
4. Checklist F with the Mac's address instead of 10.42.0.1.
5. When done: stop the forwarder and delete the drop-in. Anyone on that Wi-Fi reaches the VM's login page while it
   runs.

## Common problems

- "Sedang pembaruan, tunggu sebentar" stays after an update (health field `pemeliharaan` true): the hold ends by
  itself at its TTL (at most 1 hour, kept in /var/lib/spbe-gate/pemeliharaan.json across restarts). To end it now, on
  the PC: `sudo curl -s -X POST http://127.0.0.1:8011/api/pemeliharaan -H "Authorization: Bearer $(sudo cat /etc/spbe-gate/serah-token)" -H 'Content-Type: application/json' -d '{"aktif":false,"ttl":0}'`.
- After a reboot or power cut: every service starts by itself and restarts after a crash (spbe-edge, spbe-web,
  spbe-tls, agen-lokasi `Restart=always`; PostgreSQL by the installer's drop-in; hostapd `on-failure`). Check with
  `spbe-gate status`, then `spbe-gate cek`. No internet does not stop the gate: only the sync waits in the queue; the Cloud light goes red "terputus" within ~2.5 minutes and an SPA/LO typed by hand is saved at once as "Belum dicek cloud".
- The tablet's DNS is the PC itself (10.42.0.1, systemd-resolved `DNSStubListenerExtra`, drop-in
  spbe-hotspot.conf under resolved.conf.d, ufw port 53 from 10.42.0.0/24 only). Names do not resolve on the
  tablet: check `resolvectl status`, that file, and `sudo ufw status | grep 53`.
- The hotspot is hostapd plus systemd-networkd (`deploy/pc-spbe/jaringan.sh`), not NetworkManager: `nmcli` is not
  installed. Down: `sudo systemctl enable --now hostapd spbe-hotspot-fw && sudo systemctl restart systemd-networkd`.
- The tablet sees `SPBE-GATE-<kode>` but "gagal mendapatkan IP" (pc-spbe-01, 2026-12-17):
  - Cause: another .network file in /etc/systemd/network matches the Wi-Fi card ahead of 20-hotspot.network. On
    pc-spbe-01 it was 10-wifi.network, made when the card was used as a Wi-Fi client without LAN. networkd uses the
    first file that matches by name, so the card waits for DHCP: `networkctl list` shows it "configuring", with no
    10.42.0.1 and no DHCP server. hostapd still shows the SSID.
  - Check: `grep -ls <wifi> /etc/systemd/network/*.network /run/systemd/network/*.network` must list only
    20-hotspot.network.
  - Fix: move the other file into root's home (do not delete it), then run
    `networkctl reload; networkctl reconfigure <wifi>; systemctl restart hostapd`. The card must become
    "configured" with 10.42.0.1.
  - Also check that `wpa_supplicant@<wifi>` is not enabled.
- Never use the hotspot's Wi-Fi card as the PC's internet:
  - The client mode and the hotspot fight over the card. Ping passes, but HTTPS and DNS fail, and the PC's DHCP
    server can answer on someone else's network.
  - An update over Wi-Fi also cuts itself off, because `deploy/pc-spbe/jaringan.sh` puts the hotspot back on that
    card.
  - With no LAN cable, use USB tethering from a phone or a USB LAN or Wi-Fi dongle.
- No hotspot after the install ("NetworkManager aktif" or "tidak ada Wi-Fi"): Ubuntu Desktop or a Wi-Fi joined in
  the Ubuntu installer. Use Ubuntu Server without Wi-Fi (checklist C1).
- GAGAL "sertifikat tidak mencakup <LAN address>" after a boot without the LAN cable: `spbe-gate sertifikat`. The
  tablet on 10.42.0.1 is not affected.
- Plate camera "tidak ada gambar": `spbe-gate cari-kamera` lists every host with RTSP 554 open on the LAN port (the
  modem's network and 10.43.0.x); none means power or cable (a Hikvision camera's factory address is 192.168.1.64).
  Another address: fix it on Perangkat, tab Kamera ANPR.
- Live view fine but plates read poorly: the plate read takes ISAPI pictures on the camera's port 80
  (`http://<camera>/ISAPI/Streaming/channels/101/picture?videoResolutionWidth=1920&videoResolutionHeight=1080`, HTTP digest with the page login; without the size it answers 640x360) and falls back to
  the blurrier stream when they fail; check that URL answers (HTTP or ISAPI off, or another web port).
  The journal line `picture from <host> failed after <n> s (<cause>)` means the camera rests 10 s and plates come
  from the stream meanwhile; a DS-2CD1021G0 can take 10 s for its first picture after a long idle (keep_warm asks
  one every 60 s). An existing PC keeps `identify_s: 6` in /etc/spbe-gate/config.yaml (the installer does not
  overwrite it): set 10 by hand and restart spbe-edge.
- Plate camera smeared or the tablet preview blurry on an older install: since v0.1.20 the edge reads RTSP over TCP and previews at 1280 px q85 by default; a hand-made `preview:` block in /etc/spbe-gate/config.yaml or an `OPENCV_FFMPEG_CAPTURE_OPTIONS` drop-in under /etc/systemd/system/spbe-edge.service.d/ overrides them (pc-spbe-01 has both, same values).
- The ESP32 relay is "tidak tersambung": `spbe-gate ip` lists what joined the hotspot; it must be at the config's
  address (10.42.0.37 on pc-spbe-01). After a reinstall also check the hotspot password was kept (the old
  hostapd.conf put back, README "Reinstalling a PC that already runs").
- ESP32 relay pulses per barrier (Abel 2026-12-18): Palang 1 up = pulse 1, down = pulse 2; Palang 2 up = pulse 3,
  down = pulse 4. In config.yaml both IN-1 and OUT-1 hold `barrier_coils: [1, 3]` and `close_coils: [2, 4]`. A
  barrier that does not move: test that relay alone with `spbe-gate palang IN-1 1|2|keduanya`, or straight at the
  ESP32 from the PC: `curl -X POST -H "X-Key: <SPBE_RELAY_KEY>" -d "c=pulse <N> 1500" http://10.42.0.37/cmd`
  (the key is in the PC's edge.env). The numbers can be changed on Perangkat > Palang > Nomor relay (kept in the
  edge DB over config.yaml; `spbe-gate palang` uses the saved numbers too); one relay may lower both barriers (`close_coils: [3, 3]`).
- A tablet or laptop cannot reach the ESP32 (10.42.0.37) though it is on the hotspot: by design (`ap_isolate=1`,
  jaringan.sh puts it back on every install). Open Perangkat > Palang > **Buka akses 60 menit** and use
  `http://10.42.0.1:8037/` instead; never switch the isolation off.
- To see what passes between the PC and the ESP32 (commands sent, the board's answers, and what the board sends the
  PC): Perangkat > Palang > "Lalu lintas ESP32" shows the last 50 in the edge's memory. "Dengarkan 60 menit" opens an
  inbox on http://10.42.0.1:8038/ (any method and path answered OK; kunci.sh opens 8038 to the hotspot only). If the
  board's messages never show up, check that kunci.sh ran (ufw allows 8038 from 10.42.0.0/24) and that the board
  posts to 10.42.0.1:8038, not the PC's LAN address.
- ESP32 loop never changes on the lane (Developer > Perangkat, tab Loop shows it live): the module needs `loops: n`, each lane `loop_input` 1..n (IN and OUT of the one
  gate the same), `SPBE_RELAY_KEY` in edge.env, kunci.sh run (`ufw status` shows "esp32 loop" on 8039), and the board
  posting to http://10.42.0.1:8039/api/devices/loop (not 8010 or the LAN address); a push with a wrong key shows red on
  Lalu lintas ESP32. A truck that just passed is ignored by the gate's readers for 60 s on purpose (`TAG_REST`);
  Batalkan kunjungan lifts it.
- An RFID reader shows connected but a tap reads nothing (`curl -s http://127.0.0.1:8011/api/rfid/readers` lists no tag): the
  edge reopens a link silent for 60 s by itself (`spbe-gate log edge`: `silent 60 s, reconnecting`). If taps still read
  nothing after that, the reader is not sending: power-cycle it; a `uhf_tcp` (GRIT) reader must be in TCP Server + Active mode. An `electron_tcp` reader is polled, so a poll without a reply reconnects within seconds; check its port (6000), `error` and `firmware` in that same list, and `curl -s http://127.0.0.1:8011/api/rfid/readers/<code>/network`;
  `sudo systemctl restart spbe-edge` is the last resort.
- Barrier will not lower from the tablet or Perangkat > Palang: read the 409 reason it shows (`LOOP_OCCUPIED`,
  `LOOP_UNREADABLE`, `PORTAL_BUSY`; `NO_LOOP_CONFIRM` on a portal with a lane without a loop: confirm it is clear). A
  portal that stays up after a truck passed: a Palang Darurat hold ("Mode darurat aktif"); press "Selesai darurat" on
  the Gate page (a restart of spbe-edge also ends the hold, but the barrier stays up until a Turun); a loop occupied under `passing_min_s` (the
  tablet shows Selesai); or the red line on the Gate page (Turun once it is clear). From the shell,
  `io_check --close` refuses the same way unless `--force`.
- The tablet says "Sensor loop tidak terbaca atau baru terputus" and shows Selesai on IN or OUT: `loops` is configured but the ESP32 does
  not answer (check its power and WiFi; Developer > Perangkat, tab Loop). Selesai only ends the pass: the barrier stays
  up, so lower it with the remote once it is clear.
- Barrier stays up until the tablet's Selesai, and the OUT tablet says "Jalur masuk masih dipakai…": no loop is
  configured. Since the installer's "Relay WiFi ESP32" choice it is asked; on a PC installed before, edit
  /etc/spbe-gate/config.yaml by hand (relay numbers as the Palang tab's Nomor relay shows):

  ```yaml
  devices:
    io_modules:
      - {
          id: relay-wifi,
          driver: esp32_http,
          host: 10.42.0.37,
          port: 80,
          unit: 0,
          key_env: SPBE_RELAY_KEY,
          loops: 2,
        }
  lanes:
    - id: IN-1 # ...
      io: { module: relay-wifi, barrier_coils: [1, 3], close_coils: [2, 4], loop_input: 1 }
    - id: OUT-1 # ...
      io: { module: relay-wifi, barrier_coils: [1, 3], close_coils: [2, 4], loop_input: 1 }
  ```

  then `sudo systemctl restart spbe-edge` and `sudo bash /opt/spbe-gate/app/deploy/pc-spbe/kunci.sh`. A tag the
  gate does not count (other lane busy, wrong side, `TAG_REST`) shows in `spbe-gate log edge` at INFO, once per tag
  and reason every 30 s.

- No voice from the gate speaker with Setelan Gate's output on gate or both: press "Tes suara" (Setelan Gate, panel
  "Keluaran suara"). "Speaker gate belum diaktifkan": config.yaml needs
  `speaker: { driver: aplay, device: "<aplay -L name>" }` (missing = off), then restart spbe-edge. Reported as sent but
  silent: `journalctl -u spbe-edge`; README "Gate speaker".
- The tablet reaches nothing: with a hotspot the gate opens only there, so the tablet must be on
  `SPBE-GATE-<kode>`, not the SPBE's Wi-Fi. A Wi-Fi card added after the install needs the installer again.
- `spbe-gate cek` says "ssh login sandi masih boleh": the installer ran as root, not through sudo, so no key was
  added; run it again with `sudo`.
- "CCTV relay: gagal (VPN tailscale0 belum tersambung)": the PC is not on the Headscale VPN yet (tailscale not
  installed or not logged in); `spbe-cctv` keeps retrying (10 s, backing off to every 5 min) and comes up by itself
  once `tailscale0` has its 100.64.x.x address. "gagal (alamat VPN berubah ...)": the node's tailnet address changed
  after MediaMTX started; `sudo systemctl restart spbe-cctv`. "tidak dipasang": the code or relay address was left empty; run
  `sudo bash /opt/spbe-gate/app/deploy/pc-spbe/cctv.sh <kode SPBE>` in a terminal. The relay cannot read the stream:
  `journalctl -u spbe-cctv -n 50`, `ss -ltn | grep 8554` (the tailnet address only), `sudo ufw status | grep 8554`
  (on tailscale0, from agen-lokasi's installer), and the vault's `live_kamera_pass[<kode>]` against the secret printed
  at the install (lost: README "Gate CCTV (cloud relay)").
- "Kode aktivasi tidak sah": the code expired, was used, or was made for a PC BPT. Make a new one.
- The tablet camera stays black: the page is not HTTPS, or the CA is not installed (after a reinstall: the new CA).
- The tablet reaches nothing through the Mac: the Mac's Wi-Fi address changed (`ipconfig getifaddr en0`); put the
  new one in the drop-in and restart `spbe-tls`.
- VM clock behind after the Mac slept (agent alarm `jam-salah`): `sudo systemctl restart systemd-timesyncd`.
- A face check that should pass fails on the tablet: the tablet camera is RGB only (no infrared), so spoof protection
  rests on the liveness model; test with real faces and a phone photo on site.

## Done means

`spbe-gate cek` (`deploy/pc-spbe/cek.sh`) prints "Semua cek lulus.", the Bengkel page shows the PC Aktif, the tablet flow (checklist F5) worked once,
and the person confirmed the BIOS lock (G1) or noted it as left open. Quote its output in the report.
