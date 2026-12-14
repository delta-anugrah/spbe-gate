#!/usr/bin/env bash
# Installs a PC SPBE in one command: asks the lanes and devices, writes the config, then runs agen-lokasi's and
# spbe-gate's installers. Run as root from an unpacked bundle (deploy/pc-spbe/bundle.sh) or from this repo.
#   sudo ./pasang.sh                       full install (safe to run again)
#   ./pasang.sh --hanya-config <berkas>    only ask and write the config to <berkas> (no root, nothing installed)
set -euo pipefail

URL_BAWAAN=https://device-bptauto.smagri.id
ETC=/etc/spbe-gate
KAMERA_SIM=/opt/spbe-gate/kamera-sim  # an empty image folder: a "sim" camera that never sees anything
AGEN_APP=/opt/agen-lokasi
PENANDA_AGEN=$AGEN_APP/.versi-bundel
LOKET=http://127.0.0.1:8472/v1/agent/status

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -f "$DIR/spbe-gate/edge/config.example.yaml" ]; then
  SG="$DIR/spbe-gate"  # unpacked bundle
else
  SG="$(cd "$DIR/../.." && pwd)"  # this repo
fi
AGEN="$DIR/agen-lokasi"
TEMPLAT="$SG/edge/config.example.yaml"

gagal() { echo "$*" >&2; exit 1; }

HANYA_CONFIG=""
case "${1:-}" in
  "") ;;
  --hanya-config) [ $# -eq 2 ] || gagal "Penggunaan: $0 [--hanya-config <berkas>]"; HANYA_CONFIG="$2" ;;
  *) gagal "Penggunaan: $0 [--hanya-config <berkas>]" ;;
esac
[ -f "$TEMPLAT" ] || gagal "Templat config tidak ditemukan: $TEMPLAT"

# ---------- questions ----------
tanya() {  # tanya <var> <prompt> [<default>]: reads one answer; an empty answer takes the default
  # locals start with _ in these helpers: bash scope is dynamic, so a local named like the caller's <var> hides it
  local _jawab
  if [ -n "${3:-}" ]; then
    read -r -p "$2 [$3]: " _jawab || gagal "Masukan berakhir sebelum semua pertanyaan dijawab."
    _jawab="${_jawab:-$3}"
  else
    _jawab=""
    while [ -z "$_jawab" ]; do
      read -r -p "$2: " _jawab || gagal "Masukan berakhir sebelum semua pertanyaan dijawab."
    done
  fi
  printf -v "$1" '%s' "$_jawab"
}

tanya_angka() {  # tanya_angka <var> <prompt> <default> <min> <max>
  local _angka
  while :; do
    tanya _angka "$2" "$3"
    if [[ "$_angka" =~ ^[0-9]+$ ]] && [ "$_angka" -ge "$4" ] && [ "$_angka" -le "$5" ]; then break; fi
    echo "  Isi angka $4 sampai $5."
  done
  printf -v "$1" '%s' "$_angka"
}

terjangkau() {  # terjangkau <host> <port>: a TCP connect within 3 seconds
  # shellcheck disable=SC2016  # $1 and $2 are the inner bash's arguments
  timeout 3 bash -c 'exec 3<>"/dev/tcp/$1/$2"' _ "$1" "$2" 2>/dev/null
}

cek_jangkau() {  # cek_jangkau <host> <port>: 0 to keep the answer, 1 to ask again
  local _pilih
  echo "  Memeriksa $1:$2 ..."
  if terjangkau "$1" "$2"; then
    echo "  Terhubung."
    return 0
  fi
  echo "  Tidak bisa terhubung ke $1:$2 (perangkat mati, kabel, atau IP salah)."
  tanya _pilih "  Ulangi isian (u) atau pakai saja, perangkat dinyalakan nanti (p)" u
  [ "$_pilih" = p ] || [ "$_pilih" = P ]
}

host_sah() { [[ "$1" =~ ^[A-Za-z0-9]([A-Za-z0-9.-]{0,252})$ ]]; }

tanya_host() {  # tanya_host <var> <prompt> <default>: an IP/host name, or "sim"
  local _host
  while :; do
    tanya _host "$2" "$3"
    if [ "$_host" = sim ] || host_sah "$_host"; then break; fi
    echo "  Isi alamat IP (contoh 192.168.1.20) atau 'sim'."
  done
  printf -v "$1" '%s' "$_host"
}

# Lanes naming the same address share one reader or module, each on the next antenna or coil.
# Parallel arrays, no associative ones: bash 3.2 (macOS) runs this too for --hanya-config.
DEV_JENIS=() DEV_ALAMAT=() DEV_ID=() DEV_BARIS=() DEV_BERIKUT=()
LALU_rfid="" LALU_io="" LANES=""

cari_perangkat() {  # cari_perangkat <rfid|io> <host:port>: prints its index, or nothing
  local i
  for ((i = 0; i < ${#DEV_ID[@]}; i++)); do
    if [ "${DEV_JENIS[$i]}" = "$1" ] && [ "${DEV_ALAMAT[$i]}" = "$2" ]; then echo "$i"; return; fi
  done
}

perangkat() {  # perangkat <rfid|io> <lane>: sets PAKAI (device id) and NOMOR (antenna, or barrier coil), LOOP for io
  local jenis="$1" h port unit i nama port_awal awal lalu
  if [ "$jenis" = rfid ]; then
    nama="RFID reader"; port_awal=8888; awal=1; lalu="$LALU_rfid"
  else
    nama="Modul IO (palang & loop, Modbus TCP)"; port_awal=502; awal=0; lalu="$LALU_io"
  fi
  while :; do
    tanya_host h "$nama jalur $2: IP, atau 'sim' bila belum ada" "$lalu"
    if [ "$h" = sim ]; then port=1; break; fi
    port="$port_awal"
    for ((i = 0; i < ${#DEV_ID[@]}; i++)); do  # a known host offers its port again
      if [ "${DEV_JENIS[$i]}" = "$jenis" ] && [ "${DEV_ALAMAT[$i]%:*}" = "$h" ]; then port="${DEV_ALAMAT[$i]##*:}"; fi
    done
    tanya_angka port "  Port" "$port" 1 65535
    [ -n "$(cari_perangkat "$jenis" "$h:$port")" ] && break  # already checked for an earlier lane
    cek_jangkau "$h" "$port" && break
  done
  if [ "$jenis" = rfid ]; then LALU_rfid="$h"; else LALU_io="$h"; fi
  i="$(cari_perangkat "$jenis" "$h:$port")"
  if [ -z "$i" ]; then
    i=${#DEV_ID[@]}
    DEV_JENIS[i]="$jenis"
    DEV_ALAMAT[i]="$h:$port"
    DEV_ID[i]="$jenis-$(( $(printf '%s\n' "${DEV_JENIS[@]}" | grep -cx "$jenis") ))"
    DEV_BERIKUT[i]=$awal
    if [ "$h" = sim ] && [ "$jenis" = rfid ]; then
      DEV_BARIS[i]="    - { id: ${DEV_ID[i]}, driver: sim, host: 127.0.0.1, port: 1 }"
    elif [ "$h" = sim ]; then
      DEV_BARIS[i]="    - { id: ${DEV_ID[i]}, driver: sim, host: 127.0.0.1, port: 1, unit: 1 }"
    elif [ "$jenis" = rfid ]; then
      DEV_BARIS[i]="    - { id: ${DEV_ID[i]}, driver: chainway_ur4, host: $h, port: $port }"
    else
      tanya_angka unit "  Unit ID Modbus (slave id)" 1 0 255
      DEV_BARIS[i]="    - { id: ${DEV_ID[i]}, driver: modbus_tcp, host: $h, port: $port, unit: $unit }"
    fi
  fi
  PAKAI="${DEV_ID[i]}"
  if [ "$jenis" = rfid ]; then
    tanya_angka NOMOR "  Nomor antena RFID jalur $2" "${DEV_BERIKUT[i]}" 1 64
  else
    echo "  Nomor alamat Modbus mulai 0: label \"Relay 1\" / \"DI1\" di modul = 0."
    tanya_angka NOMOR "  Relay (coil) pembuka palang jalur $2" "${DEV_BERIKUT[i]}" 0 255
    tanya_angka LOOP "  Input loop detector jalur $2" "$NOMOR" 0 255
  fi
  DEV_BERIKUT[i]=$(( NOMOR + 1 ))
}

baris_perangkat() {  # baris_perangkat <rfid|io>: the YAML list lines of that kind
  local i
  for ((i = 0; i < ${#DEV_ID[@]}; i++)); do
    [ "${DEV_JENIS[$i]}" != "$1" ] || printf '%s\n' "${DEV_BARIS[$i]}"
  done
}

kamera() {  # kamera <var> <prompt>: a camera's YAML flow text, or "sim"
  local _url _kh _kp
  while :; do
    tanya _url "$2: URL RTSP (rtsp://...), nomor webcam (0), atau 'sim' bila belum ada"
    if [ "$_url" = sim ] || [[ "$_url" =~ ^[0-9]+$ ]]; then break; fi
    if ! [[ "$_url" =~ ^rtsps?://[^[:space:]\'\"]+$ ]]; then
      echo "  URL harus diawali rtsp:// tanpa spasi atau tanda kutip."
      continue
    fi
    _kh="${_url#*://}"; _kh="${_kh%%/*}"; _kh="${_kh##*@}"
    _kp=554
    if [[ "$_kh" =~ :([0-9]+)$ ]]; then _kp="${BASH_REMATCH[1]}"; _kh="${_kh%:*}"; fi
    cek_jangkau "$_kh" "$_kp" && break
  done
  case "$_url" in
    sim) printf -v "$1" '%s' "sim" ;;
    *[!0-9]*) printf -v "$1" "{ url: '%s', driver: rtsp }" "$_url" ;;
    *) printf -v "$1" "{ url: '%s', driver: webcam }" "$_url" ;;
  esac
}

tambah_lajur() {  # tambah_lajur <IN|OUT> <n>
  local id="$1-$2" anpr wajah wajib=false
  echo
  echo "--- Jalur $id ($([ "$1" = IN ] && echo masuk || echo keluar)) ---"
  perangkat rfid "$id"
  local rfid="{ reader: $PAKAI, antenna: $NOMOR, min_rssi: -65 }"
  perangkat io "$id"
  local io="{ module: $PAKAI, barrier_coil: $NOMOR, loop_input: $LOOP }"
  kamera anpr "Kamera plat (ANPR) jalur $id"
  [ "$anpr" = sim ] && anpr="{ url: $KAMERA_SIM, driver: file }"
  wajah=null
  if [ "$1" = IN ]; then
    kamera wajah "Kamera wajah jalur $id"
    if [ "$wajah" = sim ]; then wajah=null; else wajib=true; fi
  fi
  LANES+="  - id: $id
    direction: $1
    purpose: MIXED
    rfid: $rfid
    anpr_camera: $anpr
    face_camera: $wajah
    io: $io
    face_required: $wajib
"
}

tulis_config() {  # tulis_config <file>: asks every lane and device, writes the template with them
  local masuk keluar i
  echo "Isi jalur gate dan perangkatnya. Tekan Enter untuk memakai nilai dalam kurung siku."
  while :; do
    tanya_angka masuk "Jumlah jalur MASUK (IN)" 1 0 8
    tanya_angka keluar "Jumlah jalur KELUAR (OUT)" 1 0 8
    [ $(( masuk + keluar )) -ge 1 ] && break
    echo "  Minimal satu jalur."
  done
  for ((i = 1; i <= masuk; i++)); do tambah_lajur IN "$i"; done
  for ((i = 1; i <= keluar; i++)); do tambah_lajur OUT "$i"; done
  # the template's other sections (site, central, timeouts, anpr, face) stay as they are; ENVIRON, not -v,
  # so a backslash in a camera URL is not read as an escape
  BARU_LANES="$LANES" BARU_RFID="$(baris_perangkat rfid)" BARU_IO="$(baris_perangkat io)" awk '
    /^lanes:/ { printf "lanes:\n%s\ndevices:\n  rfid_readers:\n%s\n  io_modules:\n%s\n\n",
                ENVIRON["BARU_LANES"], ENVIRON["BARU_RFID"], ENVIRON["BARU_IO"]; skip = 1; next }
    /^timeouts:/ { skip = 0 }
    !skip' "$TEMPLAT" > "$1"
}

ringkas_config() {  # the lanes and devices of a config, camera passwords hidden
  sed -n '/^lanes:/,/^timeouts:/p' "$1" | sed '/^timeouts:/d; s#\(://[^:/@]*\):[^@/]*@#\1:***@#g'
}

if [ -n "$HANYA_CONFIG" ]; then
  tulis_config "$HANYA_CONFIG"
  echo "Config ditulis ke $HANYA_CONFIG."
  exit 0
fi

# ---------- full install ----------
[ "$(id -u)" -eq 0 ] || gagal "Jalankan sebagai root: sudo $0"
if [ -f "$DIR/SHA256SUMS" ]; then
  echo "==> Memeriksa keutuhan bundel"
  (cd "$DIR" && sha256sum -c --quiet SHA256SUMS) || gagal "Bundel rusak atau berubah (SHA256SUMS tidak cocok). Unduh ulang."
fi
[ -f "$DIR/VERSI" ] && sed 's/^/  /' "$DIR/VERSI"

SEMENTARA="$(mktemp -d)"
trap 'rm -rf "$SEMENTARA"' EXIT

URL_LAMA="$(python3 -c 'import json; print(json.load(open("/etc/perta-pas/pasang.json"))["server"])' 2>/dev/null || true)"
while :; do
  tanya URL "Alamat server perangkat" "${URL_LAMA:-$URL_BAWAAN}"
  [[ "$URL" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?/?$ ]] && break
  echo "  Alamat harus https://<nama host>."
done

CONFIG_BARU=""
if [ -f "$ETC/config.yaml" ] && ! cmp -s "$ETC/config.yaml" "$TEMPLAT"; then
  echo
  echo "Config yang terpasang ($ETC/config.yaml):"
  ringkas_config "$ETC/config.yaml"
  tanya PAKAI_LAMA "Pakai config ini? (y = ya, t = isi ulang)" y
  if [ "$PAKAI_LAMA" = t ] || [ "$PAKAI_LAMA" = T ]; then CONFIG_BARU="$SEMENTARA/config.yaml"; fi
else
  CONFIG_BARU="$SEMENTARA/config.yaml"
fi
if [ -n "$CONFIG_BARU" ]; then
  echo
  tulis_config "$CONFIG_BARU"
  echo
  echo "Ringkasan:"
  ringkas_config "$CONFIG_BARU"
fi

echo
echo "Server: $URL"
if systemctl is-active --quiet spbe-edge 2>/dev/null; then
  echo "Gate sedang berjalan: layanan berhenti selama aplikasi dibangun ulang (sekitar 5 menit)."
fi
tanya LANJUT "Lanjut memasang? (y/t)" y
[ "$LANJUT" = y ] || [ "$LANJUT" = Y ] || gagal "Dibatalkan. Tidak ada yang diubah."

# ---------- agen-lokasi ----------
VERSI_AGEN="$(sed -n 's/^agen_lokasi=//p' "$DIR/VERSI" 2>/dev/null || true)"
if [ -n "$VERSI_AGEN" ] && [ "$(cat "$PENANDA_AGEN" 2>/dev/null)" = "$VERSI_AGEN" ] && [ "$URL_LAMA" = "$URL" ] \
  && systemctl is-enabled --quiet agen-lokasi 2>/dev/null; then
  echo "==> agen-lokasi $VERSI_AGEN sudah terpasang, dilewati"
elif [ -x "$AGEN/install.sh" ]; then
  echo "==> agen-lokasi"
  "$AGEN/install.sh" --url "$URL" --spbe
  [ -z "$VERSI_AGEN" ] || printf '%s\n' "$VERSI_AGEN" > "$PENANDA_AGEN"
elif systemctl is-enabled --quiet agen-lokasi 2>/dev/null; then
  echo "==> agen-lokasi sudah terpasang (tidak ada di bundel), dilewati"
else
  gagal "agen-lokasi tidak ada di $AGEN dan belum terpasang. Pakai bundel dari deploy/pc-spbe/bundle.sh."
fi

# ---------- spbe-gate (asks the activation code and the first Developer itself) ----------
install -d -m 0755 "$KAMERA_SIM"
echo "==> spbe-gate"
if [ -n "$CONFIG_BARU" ]; then
  "$SG/deploy/pc-spbe/install.sh" --config "$CONFIG_BARU"
else
  "$SG/deploy/pc-spbe/install.sh"
fi

# ---------- summary ----------
printf 'Authorization: Bearer %s\n' "$(tr -d '\n' < /etc/perta-pas/serah-token)" > "$SEMENTARA/loket.h"
AKTIF="$(curl -fsS --max-time 5 -H "@$SEMENTARA/loket.h" "$LOKET" 2>/dev/null \
  | python3 -c 'import json, sys; print("ya" if json.load(sys.stdin).get("activated") else "belum")' 2>/dev/null || echo "tidak diketahui")"
echo
echo "=============================================="
echo "PC SPBE terpasang."
for s in agen-lokasi spbe-edge spbe-web; do
  printf '  %-12s %s\n' "$s" "$(systemctl is-active "$s" 2>/dev/null || true)"
done
echo "  Aktivasi PC  $AKTIF"
echo "  Tablet       http://$(hostname -I | awk '{print $1}'):8010/"
echo "=============================================="
