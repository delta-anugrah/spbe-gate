---
name: setup-pc-spbe
description: Builds the one-file installer, then installs, activates and checks a PC SPBE (the mini PC with spbe-gate and agen-lokasi) and its gate tablet. Use when preparing a PC SPBE for a site, reinstalling or updating one, checking one on site, or testing the tablet camera before a mini PC is there.
disable-model-invocation: true
---

# Set up a PC SPBE

A PC SPBE is the mini PC at the SPBE: spbe-gate (edge, web, HTTPS for the tablet) and agen-lokasi on one machine. The
gate tablet is only a browser that opens it over the LAN. The full reference is `deploy/pc-spbe/README.md`; the
office runbook for activation, labels and site alarms is agen-lokasi's docs/runbook-aktivasi.md. Do not repeat them
here; follow them when a step needs detail.

## Build the installer

1. Update both repos: this one at `dev`, agen-lokasi at origin/main (a separate worktree is fine).
2. From this repo's root (it needs the model edge/models/minifasnet_fused.onnx; run `make models` once):
   `deploy/pc-spbe/bundle.sh <agen-lokasi checkout> setup-pc-spbe.run`.
3. Note the version line it prints (`setup-pc-spbe-<sha>`) and the SHA-256.

## Install on the PC

1. Get an activation code just before installing: the cloud's Bengkel page, section PC SPBE, **Tambah PC SPBE**, pick
   the SPBE, **Buat kode**. It works once, for 30 minutes.
2. Copy setup-pc-spbe.run to the PC (USB or scp). The PC needs internet during the install.
3. Run `sudo bash setup-pc-spbe.run` and answer the menus: server (default), lanes, then per lane the
   IO module ("Belum ada alat (simulasi)" when absent), the plate camera, and the face camera ("Kamera tablet" is the
   default). Confirm with "Ya, pasang sekarang".
4. Type the activation code when asked. A wrong or expired code is asked again; get a fresh one from the Bengkel page.
5. Create the first Developer (name and PIN) when asked. Hand the PIN to the gate team by hand, never in chat.
   The RFID readers are not asked here: sign in as that Developer and add them on Developer > Perangkat, tab Reader RFID.
6. Check: `spbe-gate cek` (or `sudo bash /opt/spbe-gate/app/deploy/pc-spbe/cek.sh` on an older install; every short command: `spbe-gate`). Every line must say OK. Each GAGAL line says what
   to do.
7. In the router, give the PC a fixed address (DHCP reservation): the HTTPS certificate names the PC's address. After
   an address change run `sudo systemctl restart spbe-tls`, then the check again.
8. On the Bengkel page the PC shows **Aktif** and a fresh "lapor" within 2 minutes.

## Tablet, once per tablet

1. On the tablet (same Wi-Fi), open `http://<PC address>:8009/` and tap **Unduh sertifikat**.
2. Install it: Setelan > Keamanan dan privasi > Setelan keamanan lainnya > Pasang dari penyimpanan perangkat >
   Sertifikat CA, then pick spbe-gate-ca.crt.
3. Open `https://<PC address>:8443/`, sign in, tap **Izinkan** for the camera.
   Then Chrome menu > **Tambahkan ke layar utama** > **Instal**: the gate opens full screen from its icon. Pin it
   (Setelan > Keamanan dan privasi > Setelan keamanan lainnya > Sematkan aplikasi).
4. Walk the flow: **Face ID**, tab Daftar (tick consent, capture), one truck through **Gate** to the barrier, then
   **Logbook**, in landscape and portrait.
5. The check cannot see the tablet camera (it always reads OK for a tablet), so step 4 is the camera test: the
   capture in step 4 must save a face.

## Update an installed PC

1. Build a new setup-pc-spbe.run from `dev` (above).
2. Copy it to the PC (`scp`) and run `spbe-gate update <file.run>` there (older install: `sudo bash <file.run>`). It
   shows both versions, asks, and over SSH runs inside tmux (`tmux attach -t spbe-gate-update` after a drop). It
   shows the installed lanes and offers to keep them; an activated PC is not activated again. The PC needs internet
   while it builds, and the gate is closed about 5 minutes: outside operating hours.
3. Run the check (`spbe-gate update` ends with it).

## Test the tablet before a mini PC is there

A multipass VM on a Mac is not reachable from the tablet (NAT). The Mac can forward to it:

1. Install the bundle in the VM as above (a VM gets its own test code; `printf` the menu answers when there is no
   terminal, see the README).
2. Add the Mac's Wi-Fi address to the VM's certificate with a systemd drop-in in
   /etc/systemd/system/spbe-tls.service.d/mac.conf:
   `[Service]` then `Environment="TLS_IPS=<VM address> <Mac address> 127.0.0.1"`; then
   `sudo systemctl daemon-reload && sudo systemctl restart spbe-tls`.
3. On the Mac: `node apps/web/tools/teruskan-port.mjs <VM address>` (forwards ports 8443 and 8009; allow
   node when macOS asks).
4. Follow "Tablet, once per tablet" with the Mac's address.
5. When done: stop the forwarder and delete the drop-in. Anyone on that Wi-Fi reaches the VM's login page while it
   runs.

## Common problems

- After a reboot or power cut: every service starts by itself and restarts after a crash (spbe-edge, spbe-web,
  spbe-tls, agen-lokasi `Restart=always`; PostgreSQL by the installer's drop-in; hostapd `on-failure`). Check with
  `spbe-gate status`, then `spbe-gate cek`. No internet does not stop the gate: only the sync waits in the queue.
- The hotspot is hostapd plus systemd-networkd, not NetworkManager: `nmcli` is not installed. Down:
  `sudo systemctl enable --now hostapd spbe-hotspot-fw && sudo systemctl restart systemd-networkd`.
- GAGAL "sertifikat tidak mencakup <LAN address>" after a boot without the LAN cable: `spbe-gate sertifikat`. The
  tablet on 10.42.0.1 is not affected.
- Plate camera "tidak ada gambar": `spbe-gate cari-kamera` lists every LAN host with RTSP 554 open; none means power
  or cable (a Hikvision camera's factory address is 192.168.1.64). Another address: fix it on Perangkat, tab Kamera
  ANPR.
- The ESP32 relay is "tidak tersambung": `spbe-gate ip` lists what joined the hotspot; it must be at the config's
  address (10.42.0.37 on pc-spbe-01).
- The tablet reaches nothing through the Mac: the Mac's Wi-Fi address changed (check `ipconfig getifaddr en0`); put
  the new one in the drop-in and restart `spbe-tls`.
- VM clock behind after the Mac slept (agent alarm `jam-salah`): `sudo systemctl restart systemd-timesyncd`.
- The tablet camera stays black or the browser blocks it: the page is not HTTPS, or the CA is not installed.
- "Kode aktivasi tidak sah": the code expired, was used, or was made for a PC BPT. Make a new one.
- A face check that should pass fails on the tablet: the tablet camera is RGB only (no infrared), so spoof protection
  rests on the liveness model; test it with real faces and a phone photo on site.

## Done means

The check prints "Semua cek lulus.", the Bengkel page shows the PC Aktif, and the tablet flow above worked once.
Quote the check's output in the report.
