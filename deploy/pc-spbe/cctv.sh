#!/usr/bin/env bash
# Gate CCTV for the cloud relay (bpt spec 2026-12-20-gate-cctv-live): MediaMTX serves the gate camera on the PC's tailnet
# address only; run by install.sh with the SPBE code, rerun-safe (README "Gate CCTV"). A skip or a failure here leaves the gate alone.
set -euo pipefail

[ "$(id -u)" = 0 ] || { echo "Jalankan sebagai root: sudo bash $0 <kode SPBE>" >&2; exit 1; }
[ $# -eq 1 ] || { echo "Penggunaan: $0 <kode SPBE>" >&2; exit 2; }
SITUS="$1"
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/cctv"
ETC=/etc/spbe-cctv
OPT=/opt/spbe-cctv
PENGGUNA=mediamtx
KAMERA_PATH=Streaming/Channels/102  # the EZVIZ sub stream (768x432, HEVC)
echo "==> Kamera CCTV (relay cloud)"

dilewati() { echo "Kamera CCTV dilewati: $*"; exit 0; }
nilai() {  # nilai <file> <KEY>: a value kept from an earlier run, else empty
  [ -f "$1" ] && sed -n "s/^$2=//p" "$1" | tail -n 1 || true
}
case "$(uname -m)" in
  x86_64) PLAT=linux_amd64 ;;
  aarch64) PLAT=linux_arm64 ;;
  *) dilewati "arsitektur $(uname -m) tidak didukung." ;;
esac
read -r VERSI SHA < <(awk -v p="$PLAT" '$2 == p { print $1, $3 }' "$DIR/mediamtx.versi") || true
[ -n "${SHA:-}" ] || dilewati "MediaMTX untuk $PLAT tidak ada di cctv/mediamtx.versi."
TAR="$DIR/mediamtx_${VERSI}_$PLAT.tar.gz"  # put in by bundle.sh

KAMERA_IP="$(nilai "$ETC/setelan" KAMERA_IP)"
RELAY_IP="$(nilai "$ETC/setelan" RELAY_IP)"
TRANSCODE="$(nilai "$ETC/setelan" TRANSCODE)"  # 1: the camera sends HEVC, ffmpeg makes H.264; 0: as is
KODE="$(cat "$ETC/kamera-kode" 2>/dev/null || true)"
HASH="$(cat "$ETC/relay-hash" 2>/dev/null || true)"

ipv4_sah() { python3 -c 'import ipaddress, sys; ipaddress.IPv4Address(sys.argv[1])' "$1" 2>/dev/null; }
relay_sah() { python3 -c 'import ipaddress, sys; sys.exit(ipaddress.IPv4Address(sys.argv[1]) not in ipaddress.ip_network("100.64.0.0/10"))' "$1" 2>/dev/null; }
kode_sah() { [[ "$1" =~ ^[A-Za-z0-9]{4,64}$ ]]; }  # goes into the camera URL and the YAML: letters and digits only
tanya() {  # tanya <var> <prompt> <check> [<default>]: hidden answer, asked again until valid; empty stays empty
  local _j
  while :; do
    read -r -s -p "$2${4:+ [$4]}: " _j || _j=""
    echo
    _j="${_j:-${4:-}}"
    if [ -z "$_j" ] || "$3" "$_j"; then break; fi
    echo "  Tidak sah, ulangi (kosongkan untuk melewati)."
  done
  printf -v "$1" '%s' "$_j"
}
if [ -z "$KODE" ] || [ -z "$RELAY_IP" ] || [ -z "$KAMERA_IP" ]; then
  [ -t 0 ] || dilewati "belum diisi; jalankan installer ini di terminal untuk mengisinya."
  echo "  Kosongkan kode kamera atau alamat relay untuk melewati kamera CCTV."
  [ -n "$KAMERA_IP" ] || tanya KAMERA_IP "  Alamat IP kamera gate" ipv4_sah 10.43.0.10
  [ -n "$KODE" ] || tanya KODE "  Kode kamera (tertulis di stiker kamera)" kode_sah
  [ -n "$RELAY_IP" ] || tanya RELAY_IP "  Alamat VPN relay cloud (100.64.x.x)" relay_sah
fi
{ [ -n "$KODE" ] && [ -n "$RELAY_IP" ] && [ -n "$KAMERA_IP" ]; } || dilewati "kode kamera atau alamat relay kosong."
if ! { kode_sah "$KODE" && ipv4_sah "$KAMERA_IP" && relay_sah "$RELAY_IP"; }; then
  echo "Isian kamera CCTV di $ETC tidak sah: perbaiki atau hapus berkasnya, lalu jalankan lagi." >&2
  exit 1
fi
[ "${TRANSCODE:-1}" = 0 ] || TRANSCODE=1

KERJA="$(mktemp -d)"
trap 'rm -rf "$KERJA"' EXIT
umask 077

# ---------- the binary, pinned: checked against the same SHA-256 as at build time ----------
if [ "$(cat "$OPT/versi" 2>/dev/null)" != "$VERSI" ] || [ ! -x "$OPT/mediamtx" ]; then
  [ -f "$TAR" ] || dilewati "MediaMTX $VERSI tidak ada di bundel (pakai bundel dari deploy/pc-spbe/bundle.sh)."
  echo "$SHA  $TAR" | sha256sum -c --quiet - || { echo "Checksum MediaMTX tidak cocok: $TAR" >&2; exit 1; }
  tar -xzf "$TAR" -C "$KERJA" mediamtx
  install -d -m 0755 "$OPT"
  install -m 0755 -o root -g root "$KERJA/mediamtx" "$OPT/mediamtx"
  printf '%s\n' "$VERSI" > "$KERJA/versi"
  install -m 0644 -o root -g root "$KERJA/versi" "$OPT/versi"
fi
install -m 0755 -o root -g root "$DIR/mulai.sh" "$OPT/mulai"

if ! id "$PENGGUNA" >/dev/null 2>&1; then
  useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin "$PENGGUNA"
  echo "Pengguna sistem $PENGGUNA dibuat."
fi
# root writes here, mediamtx only reads: it cannot plant a link root would follow
install -d -m 0750 -o root -g "$PENGGUNA" "$ETC"

# ---------- the relay's read secret: made once, shown once, kept only as MediaMTX's argon2id hash ----------
RAHASIA=""
if [ -z "$HASH" ]; then
  # a new secret must reach a person: never made where no one sees it (the cloud updater, a pipe)
  # and /dev/tty must open now (stdin a tty without a controlling terminal, e.g. setsid), before any hash is kept
  { [ -t 0 ] && : > /dev/tty; } 2>/dev/null \
    || dilewati "rahasia relay belum ada; jalankan installer ini di terminal untuk membuatnya."
  RAHASIA="$(python3 -c 'import secrets, string; a = string.ascii_letters + string.digits; print("".join(secrets.choice(a) for _ in range(32)))')"
  # explicit cost = argon2-cffi 23+'s defaults, as bpt's tools/cctv_lokal.sh hashes (noble's 21.1 defaults are m=100 MiB, p=8)
  HASH="$(printf '%s' "$RAHASIA" | python3 -c 'import sys, argon2; print("argon2:" + argon2.PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4).hash(sys.stdin.read()))')"
fi
[[ "$HASH" =~ ^argon2:\$argon2id\$[A-Za-z0-9\$=,+/]+$ ]] || { echo "Hash relay di $ETC/relay-hash tidak sah." >&2; exit 1; }

# ---------- config: rendered like Ansible (trim_blocks, to_json); values on stdin, never in argv; listen_ip set at start ----------
printf '{"kamera_url": "rtsp://admin:%s@%s:554/%s", "listen_ip": "__LISTEN_IP__", "relay_user": "relay", "relay_ip": "%s", "relay_pass_hash": "%s", "transcode": %s}' \
  "$KODE" "$KAMERA_IP" "$KAMERA_PATH" "$RELAY_IP" "$HASH" "$([ "$TRANSCODE" = 1 ] && echo true || echo false)" \
  | python3 -I -c '
import json, sys, jinja2
env = jinja2.Environment(loader=jinja2.FileSystemLoader(sys.argv[1]), trim_blocks=True, undefined=jinja2.StrictUndefined, keep_trailing_newline=True)
env.filters["to_json"] = json.dumps
sys.stdout.write(env.get_template("pc.yml.j2").render(**json.load(sys.stdin)))' "$DIR" > "$KERJA/mediamtx.yml"
printf '%s' "$KODE" > "$KERJA/kamera-kode"
printf '%s\n' "$HASH" > "$KERJA/relay-hash"
printf 'KAMERA_IP=%s\nRELAY_IP=%s\nTRANSCODE=%s\n' "$KAMERA_IP" "$RELAY_IP" "$TRANSCODE" > "$KERJA/setelan"
install -m 0600 -o "$PENGGUNA" -g "$PENGGUNA" "$KERJA/mediamtx.yml" "$ETC/mediamtx.yml"
install -m 0600 -o "$PENGGUNA" -g "$PENGGUNA" "$KERJA/kamera-kode" "$ETC/kamera-kode"
install -m 0600 -o root -g root "$KERJA/relay-hash" "$ETC/relay-hash"
install -m 0600 -o root -g root "$KERJA/setelan" "$ETC/setelan"

install -m 0644 -o root -g root "$DIR/spbe-cctv.service" /etc/systemd/system/spbe-cctv.service
systemctl daemon-reload
systemctl enable spbe-cctv >/dev/null 2>&1
systemctl restart spbe-cctv

if [ -n "$RAHASIA" ]; then
  # straight to the terminal (not into a tee'd log), and held until noted: the rest of the install would scroll it away
  {
    echo
    echo "  RAHASIA RELAY CCTV (hanya ditampilkan sekali, tidak disimpan di PC): $RAHASIA"
    echo "  Simpan di vault cloud sebagai live_kamera_pass[$SITUS]."
    printf '  Tekan Enter setelah dicatat... '
  } > /dev/tty
  read -r -s _ < /dev/tty || true
  printf '\n  Setelah pemasangan selesai, tutup layar ini.\n\n' > /dev/tty
fi
unset RAHASIA
sleep 3
if systemctl is-active --quiet spbe-cctv; then
  echo "Kamera CCTV aktif: kamera $KAMERA_IP, relay $RELAY_IP, port 8554 hanya di alamat VPN."
else
  echo "PERINGATAN: spbe-cctv belum berjalan (menunggu VPN tailscale0?): journalctl -u spbe-cctv -n 20" >&2
fi
