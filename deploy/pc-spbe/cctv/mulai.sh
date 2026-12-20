#!/usr/bin/env bash
# spbe-cctv's start (runs as mediamtx): puts the PC's tailnet address into the installed config, then runs MediaMTX.
# No tailnet address yet: exit 1, so systemd tries again (Restart=always).
set -euo pipefail

# the address tailscale gives this PC (what `tailscale ip -4` prints), read from its interface: 100.64.0.0/10
IP="$(ip -4 -o addr show dev tailscale0 2>/dev/null \
  | awk '{ split($4, a, "/"); if (a[1] ~ /^100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\./) { print a[1]; exit } }' || true)"
if [ -z "$IP" ]; then
  echo "spbe-cctv: tailscale0 belum punya alamat VPN 100.64.0.0/10 (tailscale belum terpasang atau belum tersambung); dicoba lagi." >&2
  exit 1
fi
umask 077
sed "s/__LISTEN_IP__/$IP/g" /etc/spbe-cctv/mediamtx.yml > "$RUNTIME_DIRECTORY/mediamtx.yml"
echo "spbe-cctv: RTSP di $IP:8554"
exec /opt/spbe-cctv/mediamtx "$RUNTIME_DIRECTORY/mediamtx.yml"
