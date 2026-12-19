#!/usr/bin/env bash
# Installs SPBE Gate on a PC SPBE for production (T-51), after agen-lokasi; usage: deploy/pc-spbe/README.md
set -euo pipefail

NODE_VERSION=""  # from .nvmrc
UV_VERSION=0.12.13
PREFIX=/opt/spbe-gate
APP=$PREFIX/app
ETC=/etc/spbe-gate
DATA=/var/lib/spbe-gate
USER_SVC=spbegate
AGEN_ETC=/etc/perta-pas
AGEN_PY=/opt/agen-lokasi/.venv/bin/python
LOKET=http://127.0.0.1:8472/v1/agent/status
DB=spbe_edge
PENGGUNAAN="Penggunaan: $0 [--config <berkas>] [--kode <kode SPBE> --nama <nama SPBE>]"

CONFIG=""
KODE=""
NAMA=""
while [ $# -gt 0 ]; do
  case "$1" in
    --config) [ $# -ge 2 ] || { echo "$PENGGUNAAN" >&2; exit 2; }; CONFIG="$2"; shift 2 ;;
    --kode) [ $# -ge 2 ] || { echo "$PENGGUNAAN" >&2; exit 2; }; KODE="$2"; shift 2 ;;
    --nama) [ $# -ge 2 ] || { echo "$PENGGUNAAN" >&2; exit 2; }; NAMA="$2"; shift 2 ;;
    *) echo "$PENGGUNAAN" >&2; exit 2 ;;
  esac
done
if { [ -n "$KODE" ] && [ -z "$NAMA" ]; } || { [ -z "$KODE" ] && [ -n "$NAMA" ]; }; then
  echo "--kode dan --nama dipakai bersama." >&2
  exit 2
fi
if [ "$(id -u)" -ne 0 ]; then
  echo "Jalankan sebagai root: sudo $0" >&2
  exit 1
fi
SUMBER="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
[ -f "$SUMBER/edge/pyproject.toml" ] && [ -f "$SUMBER/.nvmrc" ] || { echo "Jalankan dari salinan repo spbe-gate." >&2; exit 1; }
if [ -n "$CONFIG" ] && [ ! -f "$CONFIG" ]; then
  echo "Berkas config tidak ada: $CONFIG" >&2
  exit 1
fi
if ! id pertapas >/dev/null 2>&1 || [ ! -f "$AGEN_ETC/serah-token" ] || [ ! -x "$AGEN_PY" ]; then
  echo "agen-lokasi belum terpasang. Pasang dulu: sudo ./install.sh --url https://perangkat.<domain> --spbe (repo agen-lokasi)." >&2
  exit 1
fi

langkah() { echo "==> $*"; }
sebagai() { runuser -u "$USER_SVC" -- "$@"; }
dengan_env() {  # dengan_env <env file> <command...>: as spbegate with that file's values (runuser -u keeps the env)
  # shellcheck disable=SC1090  # our own root-owned env file
  (set -a; . "$1"; set +a; shift; sebagai "$@")
}

# ---------- packages, Node, uv ----------
langkah "Paket sistem"
export DEBIAN_FRONTEND=noninteractive
PAKET="postgresql libatomic1 curl xz-utils ca-certificates openssl alsa-utils"  # alsa-utils: aplay, the gate speaker
# shellcheck disable=SC2086
if ! dpkg -s $PAKET >/dev/null 2>&1; then
  apt-get update -qq
  # shellcheck disable=SC2086
  apt-get install -y -qq $PAKET >/dev/null
fi

case "$(uname -m)" in
  x86_64) NODE_ARCH=x64; UV_ARCH=x86_64 ;;
  aarch64) NODE_ARCH=arm64; UV_ARCH=aarch64 ;;
  *) echo "Arsitektur $(uname -m) tidak didukung." >&2; exit 1 ;;
esac
NODE_VERSION="$(tr -d ' \nv' < "$SUMBER/.nvmrc")"
PNPM_VERSION="$(sed -n 's/.*"packageManager": "pnpm@\([0-9.]*\)".*/\1/p' "$SUMBER/package.json")"
[ -n "$PNPM_VERSION" ] || { echo "Versi pnpm tidak terbaca dari package.json." >&2; exit 1; }
SEMENTARA="$(mktemp -d)"
trap 'rm -rf "$SEMENTARA"' EXIT
install -d -m 0755 "$PREFIX" "$PREFIX/bin"

if [ "$("$PREFIX/node/bin/node" --version 2>/dev/null)" != "v$NODE_VERSION" ]; then
  langkah "Node $NODE_VERSION"
  BERKAS="node-v$NODE_VERSION-linux-$NODE_ARCH.tar.xz"
  curl -fsSL -o "$SEMENTARA/$BERKAS" "https://nodejs.org/dist/v$NODE_VERSION/$BERKAS"
  curl -fsSL -o "$SEMENTARA/SHASUMS256.txt" "https://nodejs.org/dist/v$NODE_VERSION/SHASUMS256.txt"
  (cd "$SEMENTARA" && grep " $BERKAS\$" SHASUMS256.txt | sha256sum -c --quiet -) || { echo "Checksum Node tidak cocok." >&2; exit 1; }
  rm -rf "$PREFIX/node"
  install -d -m 0755 "$PREFIX/node"
  tar -xJf "$SEMENTARA/$BERKAS" -C "$PREFIX/node" --strip-components=1 --no-same-owner
fi
export PATH="$PREFIX/node/bin:$PREFIX/bin:$PATH"
if [ "$(pnpm --version 2>/dev/null)" != "$PNPM_VERSION" ]; then
  langkah "pnpm $PNPM_VERSION"
  npm install -g --silent --prefix "$PREFIX/node" "pnpm@$PNPM_VERSION"
fi
if [ "$("$PREFIX/bin/uv" --version 2>/dev/null | cut -d' ' -f2)" != "$UV_VERSION" ]; then
  langkah "uv $UV_VERSION"
  BERKAS="uv-$UV_ARCH-unknown-linux-gnu.tar.gz"
  URL_UV="https://github.com/astral-sh/uv/releases/download/$UV_VERSION/$BERKAS"
  curl -fsSL -o "$SEMENTARA/$BERKAS" "$URL_UV"
  curl -fsSL -o "$SEMENTARA/$BERKAS.sha256" "$URL_UV.sha256"
  (cd "$SEMENTARA" && sha256sum -c --quiet "$BERKAS.sha256") || { echo "Checksum uv tidak cocok." >&2; exit 1; }
  tar -xzf "$SEMENTARA/$BERKAS" -C "$SEMENTARA"
  install -m 0755 "$SEMENTARA/uv-$UV_ARCH-unknown-linux-gnu/uv" "$PREFIX/bin/uv"
fi

if ! id "$USER_SVC" >/dev/null 2>&1; then
  useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin "$USER_SVC"
  echo "Pengguna sistem $USER_SVC dibuat."
fi
install -d -m 0750 -o "$USER_SVC" -g "$USER_SVC" "$DATA" "$DATA/data"

# ---------- config and identity first: a refusal here leaves the running gate untouched ----------
install -d -m 0750 -o root -g "$USER_SVC" "$ETC"
TEMPLAT="$SUMBER/edge/config.example.yaml"
if [ -n "$CONFIG" ]; then
  install -m 0640 -o root -g "$USER_SVC" "$CONFIG" "$ETC/config.yaml"
elif [ ! -f "$ETC/config.yaml" ]; then
  install -m 0640 -o root -g "$USER_SVC" "$TEMPLAT" "$ETC/config.yaml"
fi
if cmp -s "$ETC/config.yaml" "$TEMPLAT"; then
  echo
  echo "Isi dulu jalur gate (lanes) dan perangkatnya (devices) di $ETC/config.yaml, lalu jalankan installer ini lagi."
  exit 3
fi

nilai() {  # nilai <file> <KEY>: a value kept from an earlier run, else empty
  [ -f "$1" ] && sed -n "s/^$2=//p" "$1" | tail -n 1 || true
}
SITE_CODE="$(nilai "$ETC/edge.env" SPBE_SITE__CODE)"

status_agen() {  # the bearer from a 0600 file in the root-only temp folder, never in argv (ps)
  printf 'Authorization: Bearer %s\n' "$(tr -d '\n' < "$AGEN_ETC/serah-token")" > "$SEMENTARA/loket.h"
  curl -fsS --max-time 5 -H "@$SEMENTARA/loket.h" "$LOKET"
}
baca() {  # baca <json> <key> [<key>]: the value at that path, empty when missing or null
  python3 -c '
import json, sys
v = json.loads(sys.argv[1])
for k in sys.argv[2:]:
    v = v.get(k) if isinstance(v, dict) else None
print("" if v is None else v)' "$@"
}
systemctl start agen-lokasi
ST=""
for _ in $(seq 1 15); do ST="$(status_agen 2>/dev/null)" && break; sleep 1; done
[ -n "$ST" ] || { echo "Loket agen-lokasi (127.0.0.1:8472) tidak menjawab: periksa systemctl status agen-lokasi." >&2; exit 1; }
if [ "$(baca "$ST" activated)" != True ]; then
  langkah "Aktivasi PC (kode dari halaman Bengkel)"
  [ -t 0 ] || { echo "PC belum diaktivasi: jalankan installer ini di terminal untuk mengetik kode aktivasi." >&2; exit 1; }
  bash "$SUMBER/deploy/pc-spbe/aktivasi.sh" runuser -u pertapas -- "$AGEN_PY" -m agen aktivasi
  ST="$(status_agen)"
fi
if [ -z "$KODE" ]; then
  KODE="$(baca "$ST" spbe code)"
  NAMA="$(baca "$ST" spbe name)"
  if [ -n "$KODE" ]; then
    echo "SPBE dari aktivasi: $KODE ($NAMA)"
  else
    echo "Server tidak mengirim identitas SPBE. Isi sesuai data SPBE di halaman Bengkel."
    [ -t 0 ] || { echo "Jalankan di terminal, atau pakai --kode dan --nama." >&2; exit 1; }
    read -r -p "Kode SPBE: " KODE
    read -r -p "Nama SPBE: " NAMA
  fi
fi
# the kode goes into edge.env, which is sourced: the same shape provision and agen-lokasi accept, checked here first
if ! printf '%s' "$KODE" | grep -Eqx '[A-Za-z0-9][A-Za-z0-9._-]{0,39}'; then
  echo "Kode SPBE tidak sah: huruf, angka, titik, garis bawah atau minus, maksimal 40." >&2
  exit 1
fi
[ -n "$NAMA" ] || { echo "Nama SPBE kosong." >&2; exit 1; }
if [ -n "$SITE_CODE" ] && [ "$SITE_CODE" != BELUM-AKTIVASI ] && [ "$SITE_CODE" != "$KODE" ]; then
  echo "PC ini sudah dipasang untuk SPBE $SITE_CODE, bukan $KODE. Tidak diubah." >&2
  exit 1
fi
SITE_CODE="$KODE"

# before the services start: the HTTPS certificate must name the hotspot address
bash "$SUMBER/deploy/pc-spbe/jaringan.sh" "$KODE"

# ---------- the app (root-owned code; the service user only reads it) ----------
langkah "Menyalin dan membangun aplikasi di $APP"
# a clean copy each run, so no file a newer version dropped lingers; the gate is down until the restart below
systemctl stop spbe-tls spbe-web spbe-edge 2>/dev/null || true
rm -rf "$APP"
install -d -m 0755 "$APP"
# `._*`: a Mac copy's metadata files (one beside a model broke onnxruntime); node_modules, .venv, build made here
tar -C "$SUMBER" --exclude=./.git --exclude='*/node_modules' --exclude=./node_modules --exclude='*/.venv' \
  --exclude='*/.next' --exclude=./.devdata --exclude='*/.pgtest' --exclude='*/__pycache__' --exclude='._*' -cf - . \
  | tar -C "$APP" --no-same-owner -xf -
chown -R root:root "$APP"
(cd "$APP" && CI=true HUSKY=0 pnpm install --frozen-lockfile --silent && pnpm --dir apps/web build >/dev/null)
install -d -m 0755 "$APP/apps/web/.next"
install -d -m 0700 -o "$USER_SVC" -g "$USER_SVC" "$APP/apps/web/.next/cache"
(cd "$APP/edge" && UV_PYTHON_INSTALL_DIR="$PREFIX/python" uv sync --frozen --no-dev --quiet)
chmod -R a+rX "$PREFIX/python" "$APP"

langkah "Model ONNX"
"$APP/edge/.venv/bin/python" "$APP/tools/models.py" >/dev/null
if [ ! -f "$APP/edge/models/minifasnet_fused.onnx" ]; then
  echo "edge/models/minifasnet_fused.onnx tidak ada: buat di mesin build (make models), salin ke repo ini, ulangi." >&2
  exit 1
fi
chmod -R a+rX "$APP/edge/models"

# edge and web read this 0600 spbegate copy of agen-lokasi's serah-token; rerun after rotating it
install -m 0600 -o "$USER_SVC" -g "$USER_SVC" "$AGEN_ETC/serah-token" "$ETC/serah-token"

FACE_KEY="$(nilai "$ETC/edge.env" FACE_TEMPLATE_KEY)"
# never replaced: every enrolled face is encrypted with it
[ -n "$FACE_KEY" ] || FACE_KEY="$(python3 -c 'import base64, secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())')"
SESSION="$(nilai "$ETC/web.env" SESSION_SECRET)"
[ -n "$SESSION" ] || SESSION="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"

tulis_env() {  # root-owned temp file, then `install`: the entry is replaced, never written through
  local isi="$SEMENTARA/env"
  printf '%s\n' "${@:2}" > "$isi"
  install -m 0600 -o root -g root "$isi" "$1"
}
# set by hand for an esp32_http relay and its loop pushes (deploy/pc-spbe/README.md): kept across reruns
RELAY_KEY="$(nilai "$ETC/edge.env" SPBE_RELAY_KEY)"
tulis_edge_env() {
  tulis_env "$ETC/edge.env" \
    "SPBE_CONFIG=$ETC/config.yaml" \
    "SPBE_SERAH__TOKEN_FILE=$ETC/serah-token" \
    "SPBE_DB__URL=postgresql+asyncpg://$USER_SVC@/$DB?host=/var/run/postgresql" \
    "FACE_TEMPLATE_KEY=$FACE_KEY" \
    "SPBE_EVIDENCE__DIR=$DATA/data/frames" \
    "SPBE_SITE__CODE=${SITE_CODE:-BELUM-AKTIVASI}" \
    ${RELAY_KEY:+"SPBE_RELAY_KEY=$RELAY_KEY"}
}
tulis_edge_env
# .versi: written by bundle.sh, whose copy has no .git
VERSI="$(git -C "$SUMBER" describe --tags --always 2>/dev/null || cat "$SUMBER/.versi" 2>/dev/null || echo 0.0.0)"
printf '%s\n' "$VERSI" > "$APP/.versi"  # spbe-gate versi
tulis_env "$ETC/web.env" \
  "APP_ENV=prod" \
  "APP_VERSION=${VERSI#v}" \
  "DATABASE_URL=postgresql://$USER_SVC@localhost/$DB?host=/var/run/postgresql" \
  "EDGE_PROCESS_URL=http://127.0.0.1:8011" \
  "AGEN_URL=http://127.0.0.1:8472" \
  "AGEN_TOKEN_FILE=$ETC/serah-token" \
  "SESSION_SECRET=$SESSION" \
  "SUPERVISOR_PIN=" \
  "SPBE_DATA_DIR=$DATA/data"

edge_env() { dengan_env "$ETC/edge.env" "$@"; }

langkah "Memeriksa config"
(cd "$APP/edge" && edge_env .venv/bin/python -c 'import os; from spbe_edge.config import load_config; load_config(os.environ["SPBE_CONFIG"])') \
  || { echo "Config $ETC/config.yaml tidak sah (lihat pesan di atas). Perbaiki lalu jalankan lagi." >&2; exit 1; }

# ---------- PostgreSQL: peer auth over the local socket, no password anywhere ----------
langkah "Database"
# Ubuntu's postgresql@<ver>-<cluster> has no Restart=: a crash left the DB down and the gate with it
mkdir -p /etc/systemd/system/postgresql@.service.d
printf '[Service]\nRestart=on-failure\nRestartSec=5\n' > /etc/systemd/system/postgresql@.service.d/spbe-restart.conf
systemctl daemon-reload
systemctl enable --now postgresql >/dev/null 2>&1
runuser -u postgres -- psql -qtAc "SELECT 1 FROM pg_roles WHERE rolname = '$USER_SVC'" | grep -q 1 \
  || runuser -u postgres -- psql -q -c "CREATE ROLE $USER_SVC LOGIN"
runuser -u postgres -- psql -qtAc "SELECT 1 FROM pg_database WHERE datname = '$DB'" | grep -q 1 \
  || runuser -u postgres -- psql -q -c "CREATE DATABASE $DB OWNER $USER_SVC"
(cd "$APP/edge" && edge_env .venv/bin/alembic upgrade head)

langkah "Site dan lajur"
(cd "$APP/edge" && edge_env .venv/bin/python -m spbe_edge.provision --code "$KODE" --name "$NAMA")

# ---------- services ----------
langkah "Layanan"
# a usb_hid barrier relay (16c0:05df) is root-only by default; the edge runs as $USER_SVC
printf 'SUBSYSTEM=="hidraw", ATTRS{idVendor}=="16c0", ATTRS{idProduct}=="05df", GROUP="%s", MODE="0660"\n' \
  "$USER_SVC" > /etc/udev/rules.d/70-spbe-relay-usb.rules
udevadm control --reload && udevadm trigger --subsystem-match=hidraw || true
install -m 0644 "$SUMBER/deploy/pc-spbe/spbe-edge.service" "$SUMBER/deploy/pc-spbe/spbe-web.service" \
  "$SUMBER/deploy/pc-spbe/spbe-tls.service" /etc/systemd/system/
install -m 0755 "$SUMBER/deploy/pc-spbe/spbe-gate" /usr/local/bin/spbe-gate  # short commands, `spbe-gate`
systemctl daemon-reload
systemctl enable spbe-edge spbe-web spbe-tls >/dev/null 2>&1
systemctl restart spbe-edge spbe-web spbe-tls
for _ in $(seq 1 60); do curl -fs -o /dev/null http://127.0.0.1:8011/api/health && break; sleep 1; done
curl -fs -o /dev/null http://127.0.0.1:8011/api/health || { echo "Edge tidak menyala: journalctl -u spbe-edge." >&2; exit 1; }

if [ -t 0 ]; then
  langkah "Developer pertama (dilewati bila sudah ada)"
  (cd "$APP/apps/web" && dengan_env "$ETC/web.env" node tools/developer-pertama.mjs) || true
fi

bash "$SUMBER/deploy/pc-spbe/kunci.sh"

echo
IP="$(hostname -I | awk '{print $1}')"
case " $(hostname -I) " in *" 10.42.0.1 "*) IP=10.42.0.1 ;; esac  # the tablet joins the PC's hotspot (NetworkManager's address)
echo "Pemasangan selesai: SPBE $KODE, web https://$IP:8443/"
echo "  Tablet, sekali: unduh sertifikat dari http://$IP:8009/, pasang lewat Setelan > Sertifikat CA (kamera tablet butuh https)."
echo "  Status: spbe-gate status (semua perintah: spbe-gate)"
