#!/usr/bin/env bash
# Installs SPBE Gate on a PC SPBE for production (T-51), after agen-lokasi; usage and the --perbarui-* update modes: deploy/pc-spbe/README.md
set -euo pipefail

NODE_VERSION=""  # from .nvmrc
UV_VERSION=0.12.13
PREFIX=/opt/spbe-gate
APP=$PREFIX/app
RILIS=$PREFIX/rilis  # one folder per release; $APP is a link to the one running
ETC=/etc/spbe-gate
DATA=/var/lib/spbe-gate
USER_SVC=spbegate
AGEN_ETC=/etc/perta-pas
AGEN_PY=/opt/agen-lokasi/.venv/bin/python
LOKET=http://127.0.0.1:8472/v1/agent/status
DB=spbe_edge
GRUP_PEMBARUAN=pembaruan  # agen-lokasi's group: the edge writes the tablet's "Cek pembaruan" request
PENGGUNAAN="Penggunaan: $0 [--config <berkas>] [--kode <kode SPBE> --nama <nama SPBE>]
       $0 --perbarui-bangun <versi> | --perbarui-pasang <versi> | --perbarui-kembali   (dari bundel baru)"

CONFIG=""
KODE=""
NAMA=""
MODE=""  # bangun | pasang | kembali: a site PC update step
ARG=""
while [ $# -gt 0 ]; do
  case "$1" in
    --config) [ $# -ge 2 ] || { echo "$PENGGUNAAN" >&2; exit 2; }; CONFIG="$2"; shift 2 ;;
    --kode) [ $# -ge 2 ] || { echo "$PENGGUNAAN" >&2; exit 2; }; KODE="$2"; shift 2 ;;
    --nama) [ $# -ge 2 ] || { echo "$PENGGUNAAN" >&2; exit 2; }; NAMA="$2"; shift 2 ;;
    --perbarui-bangun|--perbarui-pasang)
      [ $# -ge 2 ] && [ -z "$MODE" ] || { echo "$PENGGUNAAN" >&2; exit 2; }
      MODE="${1#--perbarui-}"; ARG="$2"; shift 2 ;;
    --perbarui-kembali) [ -z "$MODE" ] || { echo "$PENGGUNAAN" >&2; exit 2; }; MODE=kembali; shift ;;
    *) echo "$PENGGUNAAN" >&2; exit 2 ;;
  esac
done
if [ -n "$MODE" ] && [ -n "$CONFIG$KODE$NAMA" ]; then
  echo "--perbarui-* tidak dipakai bersama --config, --kode atau --nama." >&2
  exit 2
fi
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
langkah() { echo "==> $*"; }
sebagai() { runuser -u "$USER_SVC" -- "$@"; }
dengan_env() {  # dengan_env <env file> <command...>: as spbegate with that file's values (runuser -u keeps the env)
  # shellcheck disable=SC1090  # our own root-owned env file
  (set -a; . "$1"; set +a; shift; sebagai "$@")
}
# shellcheck source-path=SCRIPTDIR source=cctv-env.sh
. "$SUMBER/deploy/pc-spbe/cctv-env.sh"  # cctv_url, cctv_env_berubah: the gate photo's lines in edge.env
# shellcheck source-path=SCRIPTDIR source=wajah-env.sh
. "$SUMBER/deploy/pc-spbe/wajah-env.sh"  # ambang_wajah: Face ID's old threshold raised in config.yaml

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

# ---------- Node (one folder per version, $PREFIX/node a link to the one in use), uv ----------
pasang_node() {  # pasang_node <version>: $PREFIX/node-<version> with pnpm, beside the one running
  local dir="$PREFIX/node-$1" berkas="node-v$1-linux-$NODE_ARCH.tar.xz"
  if [ "$("$dir/bin/node" --version 2>/dev/null)" != "v$1" ]; then
    langkah "Node $1"
    curl -fsSL -o "$SEMENTARA/$berkas" "https://nodejs.org/dist/v$1/$berkas"
    curl -fsSL -o "$SEMENTARA/SHASUMS256.txt" "https://nodejs.org/dist/v$1/SHASUMS256.txt"
    (cd "$SEMENTARA" && grep " $berkas\$" SHASUMS256.txt | sha256sum -c --quiet -) || { echo "Checksum Node tidak cocok." >&2; return 1; }
    rm -rf "$dir.baru" "$dir"
    install -d -m 0755 "$dir.baru"
    tar -xJf "$SEMENTARA/$berkas" -C "$dir.baru" --strip-components=1 --no-same-owner
    mv -T "$dir.baru" "$dir"
  fi
  if [ "$(PATH="$dir/bin:$PATH" pnpm --version 2>/dev/null)" != "$PNPM_VERSION" ]; then
    langkah "pnpm $PNPM_VERSION"
    PATH="$dir/bin:$PATH" npm install -g --silent --prefix "$dir" "pnpm@$PNPM_VERSION"
  fi
}
arah_node() {  # arah_node <version>: $PREFIX/node points at node-<version>; a plain folder from before becomes node-<its version>
  [ -x "$PREFIX/node-$1/bin/node" ] || { echo "Node $1 tidak ada di $PREFIX/node-$1." >&2; return 1; }
  if [ -d "$PREFIX/node" ] && [ ! -L "$PREFIX/node" ]; then
    local lama
    lama="$("$PREFIX/node/bin/node" --version 2>/dev/null | tr -d v)"
    if [ -n "$lama" ] && [ ! -e "$PREFIX/node-$lama" ]; then mv -T "$PREFIX/node" "$PREFIX/node-$lama"; else rm -rf "$PREFIX/node"; fi
  fi
  ln -sfn "node-$1" "$PREFIX/node.baru"
  mv -Tf "$PREFIX/node.baru" "$PREFIX/node"
}
pasang_uv() {
  [ "$("$PREFIX/bin/uv" --version 2>/dev/null | cut -d' ' -f2)" != "$UV_VERSION" ] || return 0
  langkah "uv $UV_VERSION"
  local berkas="uv-$UV_ARCH-unknown-linux-gnu.tar.gz"
  local url="https://github.com/astral-sh/uv/releases/download/$UV_VERSION/$berkas"
  curl -fsSL -o "$SEMENTARA/$berkas" "$url"
  curl -fsSL -o "$SEMENTARA/$berkas.sha256" "$url.sha256"
  (cd "$SEMENTARA" && sha256sum -c --quiet "$berkas.sha256") || { echo "Checksum uv tidak cocok." >&2; return 1; }
  tar -xzf "$SEMENTARA/$berkas" -C "$SEMENTARA"
  install -m 0755 "$SEMENTARA/uv-$UV_ARCH-unknown-linux-gnu/uv" "$PREFIX/bin/uv"
}

# ---------- the app: copied, built and its models checked in a folder of its own ----------
bangun_app() {  # bangun_app <folder>: root-owned code the service user only reads; the gate runs on meanwhile
  local tujuan="$1"
  # `._*`: a Mac copy's metadata files (one beside a model broke onnxruntime); node_modules, .venv, build made here
  tar -C "$SUMBER" --exclude=./.git --exclude='*/node_modules' --exclude=./node_modules --exclude='*/.venv' \
    --exclude='*/.next' --exclude=./.devdata --exclude='*/.pgtest' --exclude='*/__pycache__' --exclude='._*' -cf - . \
    | tar -C "$tujuan" --no-same-owner -xf -
  chown -R root:root "$tujuan"
  (cd "$tujuan" && CI=true HUSKY=0 pnpm install --frozen-lockfile --silent && pnpm --dir apps/web build >/dev/null)
  install -d -m 0755 "$tujuan/apps/web/.next"
  install -d -m 0700 -o "$USER_SVC" -g "$USER_SVC" "$tujuan/apps/web/.next/cache"
  (cd "$tujuan/edge" && UV_PYTHON_INSTALL_DIR="$PREFIX/python" uv sync --frozen --no-dev --quiet)
  chmod -R a+rX "$PREFIX/python" "$tujuan"
  langkah "Model ONNX"
  "$tujuan/edge/.venv/bin/python" "$tujuan/tools/models.py" >/dev/null
  if [ ! -f "$tujuan/edge/models/minifasnet_fused.onnx" ]; then
    echo "edge/models/minifasnet_fused.onnx tidak ada: buat di mesin build (make models), salin ke repo ini, ulangi." >&2
    return 1
  fi
  chmod -R a+rX "$tujuan/edge/models"
}

pasang_layanan() {  # pasang_layanan <app folder>: that folder's units and short commands; the edge user in the update group
  install -m 0644 "$1/deploy/pc-spbe/spbe-edge.service" "$1/deploy/pc-spbe/spbe-web.service" \
    "$1/deploy/pc-spbe/spbe-tls.service" /etc/systemd/system/
  [ ! -f "$1/deploy/pc-spbe/spbe-rekam.service" ] || install -m 0644 "$1/deploy/pc-spbe/spbe-rekam.service" /etc/systemd/system/
  install -m 0755 "$1/deploy/pc-spbe/spbe-gate" /usr/local/bin/spbe-gate  # short commands, `spbe-gate`
  if getent group "$GRUP_PEMBARUAN" >/dev/null; then usermod -aG "$GRUP_PEMBARUAN" "$USER_SVC"; fi
  systemctl daemon-reload
}

tunggu_edge() {  # the edge's health answers with its database up within 90 s
  local sehat='import json, sys; sys.exit(json.load(sys.stdin).get("db") is not True)'
  for _ in $(seq 1 90); do
    curl -fs -m 5 http://127.0.0.1:8011/api/health 2>/dev/null | python3 -c "$sehat" 2>/dev/null && return 0
    sleep 1
  done
  return 1
}

# ---------- a site PC update (design 2026-12-16; flags and exit codes: deploy/pc-spbe/README.md) ----------
POLA_VERSI='^(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})$'
POLA_RILIS='^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$'  # a release folder: X.Y.Z, or the install from before updates

berjalan() {  # the release running: the link's target, or the version of the plain folder from before updates
  if [ -L "$APP" ]; then basename "$(readlink "$APP")"; elif [ -f "$APP/.versi" ]; then sed 's/^v//' "$APP/.versi"; fi
}

setel_versi() {  # setel_versi <APP_VERSION>: web.env's line replaced, every other line (secrets) kept
  [ -f "$ETC/web.env" ] || { echo "$ETC/web.env tidak ada: PC belum pernah dipasang." >&2; return 1; }
  grep -v '^APP_VERSION=' "$ETC/web.env" > "$SEMENTARA/web.env" || true
  printf 'APP_VERSION=%s\n' "$1" >> "$SEMENTARA/web.env"
  install -m 0600 -o root -g root "$SEMENTARA/web.env" "$ETC/web.env"
}

jadikan_rilis() {  # the install from before updates: $APP, a plain folder, becomes $RILIS/<its .versi> and $APP a link to it
  [ -d "$APP" ] && [ ! -L "$APP" ] || return 0
  local nama
  nama="$(sed 's/^v//' "$APP/.versi" 2>/dev/null | tr -c 'A-Za-z0-9._\n-' '-' | head -c 64)"
  printf '%s' "$nama" | grep -Eqx "$POLA_RILIS" || nama=awal
  install -d -m 0755 "$RILIS"
  [ ! -e "$RILIS/$nama" ] || nama="$nama-awal"  # a build of the same version waits there: never overwrite it
  rm -rf "${RILIS:?}/$nama"
  mv -T "$APP" "$RILIS/$nama"
  ln -sfn "rilis/$nama" "$APP"
  echo "Pemasangan lama dipindah ke $RILIS/$nama"
}

tukar_ke() {  # tukar_ke <release>: $APP, Node, units and APP_VERSION of that release; services stopped first
  local rel="$RILIS/$1"
  systemctl stop spbe-tls spbe-web spbe-edge
  jadikan_rilis
  ln -sfn "rilis/$1" "$PREFIX/app.baru"
  mv -Tf "$PREFIX/app.baru" "$APP"
  arah_node "$(tr -d ' \nv' < "$rel/.nvmrc")"
  pasang_layanan "$rel"
  setel_versi "$(sed 's/^v//' "$rel/.versi")"
}

sisakan() {  # sisakan <release>: only the one running and <release> stay, and the Node versions they use
  local d n simpan
  simpan=" $(berjalan) $1 "
  for d in "$RILIS"/*/; do
    [ -d "$d" ] || continue
    n="$(basename "$d")"
    case "$simpan" in *" $n "*) ;; *) echo "Rilis lama dihapus: $n"; rm -rf "${RILIS:?}/$n" ;; esac
  done
  simpan=" $(basename "$(readlink "$PREFIX/node" 2>/dev/null)" 2>/dev/null) node-$NODE_VERSION "
  for d in "$RILIS"/*/.nvmrc; do [ -f "$d" ] && simpan="$simpan node-$(tr -d ' \nv' < "$d") "; done
  for d in "$PREFIX"/node-*/; do
    [ -d "$d" ] || continue
    n="$(basename "$d")"
    case "$simpan" in *" $n "*) ;; *) rm -rf "${PREFIX:?}/$n" ;; esac
  done
}

SEBELUMNYA="$RILIS/.sebelumnya"  # the release --perbarui-kembali goes back to

layanan_sehat() {  # the edge's health with its database, and the other two services up
  tunggu_edge && systemctl is-active -q spbe-web spbe-tls
}

perbarui_bangun() {  # build stage, the gate untouched; exit 0 built, any other failed
  local versi="$ARG"
  printf '%s' "$versi" | grep -Eqx "$POLA_VERSI" || { echo "Versi tidak sah: $versi" >&2; exit 2; }
  [ "$(sed 's/^v//' "$SUMBER/.versi" 2>/dev/null)" = "$versi" ] \
    || { echo "Bundel ini bukan $versi (.versi: $(cat "$SUMBER/.versi" 2>/dev/null))." >&2; exit 1; }
  [ "$(berjalan)" != "$versi" ] || { echo "Versi $versi sudah berjalan." >&2; exit 4; }
  { [ -f "$ETC/web.env" ] && id "$USER_SVC" >/dev/null 2>&1; } || { echo "PC belum pernah dipasang: jalankan installer biasa dulu." >&2; exit 1; }
  sisakan "$versi"
  install -d -m 0755 "$RILIS" "$PREFIX/bin"
  berjalan > "$SEBELUMNYA"  # a rollback from here on is to what runs now (a failed build changes nothing)
  langkah "Membangun $versi di $RILIS/$versi (gate tetap jalan)"
  rm -rf "${RILIS:?}/$versi"
  install -d -m 0755 "$RILIS/$versi"
  pasang_node "$NODE_VERSION"
  pasang_uv
  PATH="$PREFIX/node-$NODE_VERSION/bin:$PREFIX/bin:$PATH" bangun_app "$RILIS/$versi"
  printf 'v%s\n' "$versi" > "$RILIS/$versi/.versi"
  touch "$RILIS/$versi/.siap"
  echo "Siap dipasang: $versi"
}

perbarui_cctv() {  # CCTV already set up here: its MediaMTX, template and unit to the release under $APP; no prompt, never fatal
  if [ -s /etc/spbe-cctv/relay-hash ] && [ -f "$APP/deploy/pc-spbe/cctv.sh" ]; then
    bash "$APP/deploy/pc-spbe/cctv.sh" "-" < /dev/null \
      || echo "PERINGATAN: kamera CCTV tidak diperbarui; gate tetap berjalan (journalctl -u spbe-cctv -n 20)." >&2
  fi
}

REKAMAN="$DATA/data/rekaman"  # the ANPR cameras' recording (edge recording.py): at most 100 GB, oldest deleted
rekam_ulang() {  # the recording on the release under $APP, restarted on its code; a release without it: off. Never fatal
  if [ -f "$APP/deploy/pc-spbe/spbe-rekam.service" ]; then
    systemctl enable spbe-rekam >/dev/null 2>&1 || true
    systemctl restart spbe-rekam || echo "PERINGATAN: rekaman kamera tidak menyala; gate tetap berjalan (journalctl -u spbe-rekam -n 20)." >&2
  else
    systemctl disable --now spbe-rekam >/dev/null 2>&1 || true
  fi
}
rekaman_env() {  # edge.env gets SPBE_RECORDING__DIR when it has none; status 0 only when added
  [ -f "$ETC/edge.env" ] || return 1
  if grep -q '^SPBE_RECORDING__DIR=' "$ETC/edge.env"; then return 1; fi
  { cat "$ETC/edge.env"; printf 'SPBE_RECORDING__DIR=%s\n' "$REKAMAN"; } > "$SEMENTARA/edge.env.rekaman"
  install -m 0600 -o root -g root "$SEMENTARA/edge.env.rekaman" "$ETC/edge.env"
}

perbarui_pasang() {  # exit 0 up, 3 migration failed; any other (2 bad version, 5 not built: nothing stopped, 11 not healthy) = layanan
  printf '%s' "$ARG" | grep -Eqx "$POLA_VERSI" || { echo "Versi tidak sah: $ARG" >&2; exit 2; }
  [ -f "$RILIS/$ARG/.siap" ] || { echo "$RILIS/$ARG belum dibangun (--perbarui-bangun dulu)." >&2; exit 5; }
  systemctl stop spbe-tls spbe-web spbe-edge
  jadikan_rilis
  local lama
  lama="$(berjalan)"
  [ "$lama" = "$ARG" ] || printf '%s\n' "$lama" > "$SEBELUMNYA"  # a rerun after a failure keeps the real previous one
  langkah "Memasang $ARG (sebelumnya: $(cat "$SEBELUMNYA"))"
  tukar_ke "$ARG"
  (cd "$APP/edge" && dengan_env "$ETC/edge.env" .venv/bin/alembic upgrade head) || { echo "Migrasi database gagal." >&2; exit 3; }
  cctv_env_berubah || true  # the gate photo's lines: a PC updated from the cloud gets them too (an older edge ignores them)
  rekaman_env || true  # the ANPR cameras' recording, for a PC installed before it
  ambang_wajah || echo "PERINGATAN: ambang Face ID di $ETC/config.yaml tidak diperbarui." >&2
  systemctl start spbe-edge spbe-web spbe-tls
  layanan_sehat || { echo "Layanan tidak menyala: journalctl -u spbe-edge -u spbe-web -u spbe-tls." >&2; exit 11; }
  rekam_ulang
  perbarui_cctv
  sisakan "$(cat "$SEBELUMNYA")"
  echo "Terpasang: $ARG"
}

perbarui_kembali() {  # back to the release before the last pasang (none: the one running), no migration; exit 0 up, any other failed
  local ke
  ke="$(cat "$SEBELUMNYA" 2>/dev/null || true)"
  if [ -n "$ke" ] && [ "$ke" != "$(berjalan)" ]; then
    printf '%s' "$ke" | grep -Eqx "$POLA_RILIS" || { echo "Nama rilis tidak sah di $SEBELUMNYA: $ke" >&2; exit 2; }
    [ -x "$RILIS/$ke/edge/.venv/bin/spbe-edge" ] || { echo "Rilis $ke tidak ada di $RILIS." >&2; exit 3; }
    langkah "Kembali ke $ke (sebelumnya: $(berjalan))"
    tukar_ke "$ke"
  else
    langkah "Tidak ada yang ditukar: $(berjalan) tetap, layanan dinyalakan"
    systemctl stop spbe-tls spbe-web spbe-edge
  fi
  systemctl start spbe-edge spbe-web spbe-tls
  layanan_sehat || { echo "Layanan tidak menyala: journalctl -u spbe-edge -u spbe-web -u spbe-tls." >&2; exit 11; }
  rekam_ulang  # the recording of the release now under $APP (none before it: stopped)
  perbarui_cctv  # CCTV back to the release now under $APP too
  echo "Berjalan: $(berjalan)"
}

case "$MODE" in
  bangun) perbarui_bangun; exit 0 ;;
  pasang) perbarui_pasang; exit 0 ;;
  kembali) perbarui_kembali; exit 0 ;;
esac

# ---------- the first install, or a rerun by hand ----------
if [ -n "$CONFIG" ] && [ ! -f "$CONFIG" ]; then
  echo "Berkas config tidak ada: $CONFIG" >&2
  exit 1
fi
if ! id pertapas >/dev/null 2>&1 || [ ! -f "$AGEN_ETC/serah-token" ] || [ ! -x "$AGEN_PY" ]; then
  echo "agen-lokasi belum terpasang. Pasang dulu: sudo ./install.sh --url https://perangkat.<domain> --spbe (repo agen-lokasi)." >&2
  exit 1
fi

langkah "Paket sistem"
export DEBIAN_FRONTEND=noninteractive
# alsa-utils: aplay, the gate speaker; ffmpeg, python3-jinja2, python3-argon2: the gate CCTV (cctv.sh)
PAKET="postgresql libatomic1 curl xz-utils ca-certificates openssl alsa-utils ffmpeg python3-jinja2 python3-argon2"
# shellcheck disable=SC2086
if ! dpkg -s $PAKET >/dev/null 2>&1; then
  apt-get update -qq
  # shellcheck disable=SC2086
  apt-get install -y -qq $PAKET >/dev/null
fi
install -d -m 0755 "$PREFIX" "$PREFIX/bin"
pasang_node "$NODE_VERSION"
arah_node "$NODE_VERSION"
export PATH="$PREFIX/node/bin:$PREFIX/bin:$PATH"
pasang_uv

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
ambang_wajah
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
  langkah "Aktivasi PC (kode dari halaman Lokasi di BPT Auto)"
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
    echo "Server tidak mengirim identitas SPBE. Isi sesuai data SPBE di halaman Lokasi BPT Auto."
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
systemctl stop spbe-tls spbe-web spbe-edge spbe-rekam 2>/dev/null || true
rm -rf "$APP"  # a link to an update's release: only the link goes, the next update prunes the folder
install -d -m 0755 "$APP"
bangun_app "$APP"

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
ANTHROPIC_KEY="$(nilai "$ETC/edge.env" SPBE_ANTHROPIC_KEY)"  # anpr.claude, by hand the same way
tulis_edge_env() {
  tulis_env "$ETC/edge.env" \
    "SPBE_CONFIG=$ETC/config.yaml" \
    "SPBE_SERAH__TOKEN_FILE=$ETC/serah-token" \
    "SPBE_DB__URL=postgresql+asyncpg://$USER_SVC@/$DB?host=/var/run/postgresql" \
    "FACE_TEMPLATE_KEY=$FACE_KEY" \
    "SPBE_EVIDENCE__DIR=$DATA/data/frames" \
    "SPBE_RECORDING__DIR=$REKAMAN" \
    "SPBE_SITE__CODE=${SITE_CODE:-BELUM-AKTIVASI}" \
    ${RELAY_KEY:+"SPBE_RELAY_KEY=$RELAY_KEY"} \
    ${ANTHROPIC_KEY:+"SPBE_ANTHROPIC_KEY=$ANTHROPIC_KEY"}
  cctv_env_berubah || true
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

langkah "Site dan jalur"
(cd "$APP/edge" && edge_env .venv/bin/python -m spbe_edge.provision --code "$KODE" --name "$NAMA")

# ---------- services ----------
langkah "Layanan"
# a usb_hid barrier relay (16c0:05df) is root-only by default; the edge runs as $USER_SVC
printf 'SUBSYSTEM=="hidraw", ATTRS{idVendor}=="16c0", ATTRS{idProduct}=="05df", GROUP="%s", MODE="0660"\n' \
  "$USER_SVC" > /etc/udev/rules.d/70-spbe-relay-usb.rules
udevadm control --reload && udevadm trigger --subsystem-match=hidraw || true
pasang_layanan "$SUMBER"
systemctl enable spbe-edge spbe-web spbe-tls >/dev/null 2>&1
systemctl restart spbe-edge spbe-web spbe-tls
tunggu_edge || { echo "Edge tidak menyala: journalctl -u spbe-edge." >&2; exit 1; }
rekam_ulang

if [ -t 0 ]; then
  langkah "Developer pertama (dilewati bila sudah ada)"
  (cd "$APP/apps/web" && dengan_env "$ETC/web.env" node tools/developer-pertama.mjs) || true
fi

bash "$SUMBER/deploy/pc-spbe/cctv.sh" "$KODE" \
  || echo "PERINGATAN: kamera CCTV gagal dipasang; gate tetap berjalan. Perbaiki lalu jalankan installer lagi." >&2
# the camera may be new from cctv.sh: the edge's photo per pass takes it after a restart
if cctv_env_berubah; then
  systemctl restart spbe-edge
  tunggu_edge || echo "PERINGATAN: edge belum menyala lagi: journalctl -u spbe-edge." >&2
fi

bash "$SUMBER/deploy/pc-spbe/kunci.sh"

echo
IP="$(hostname -I | awk '{print $1}')"
case " $(hostname -I) " in *" 10.42.0.1 "*) IP=10.42.0.1 ;; esac  # the tablet joins the PC's hotspot (NetworkManager's address)
echo "Pemasangan selesai: SPBE $KODE, web https://$IP:8443/"
echo "  Tablet, sekali: unduh sertifikat dari http://$IP:8009/, pasang lewat Setelan > Sertifikat CA (kamera tablet butuh https)."
echo "  Status: spbe-gate status (semua perintah: spbe-gate)"
