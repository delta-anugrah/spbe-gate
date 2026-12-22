#!/usr/bin/env bash
# One-command PC SPBE install: asks lanes and devices, writes the config, runs both installers (deploy/pc-spbe/README.md).
set -euo pipefail

URL_BAWAAN=https://device-bptauto.smagri.id
ETC=/etc/spbe-gate
KAMERA_SIM=/opt/spbe-gate/kamera-sim  # an empty image folder: a "sim" camera that never sees anything
AGEN_APP=/opt/agen-lokasi
PENANDA_AGEN=$AGEN_APP/.versi-bundel
LOG_AGEN=/var/log/pasang-pc-spbe-agen.log
PY_EDGE=/opt/spbe-gate/app/edge/.venv/bin/python  # has PyYAML for the summary on a rerun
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
judul() { echo; echo "Langkah $1: $2"; echo; }

TTY=""
if [ -t 0 ] && [ -t 1 ]; then TTY=1; fi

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

pilih() {  # pilih <var> <question> <choice>...: sets <var> to the chosen index from 0; the first choice is the default
  local _var="$1" _judul="$2" _i=0 _k _n _r
  shift 2
  local _opsi=("$@")
  _n=${#_opsi[@]}
  if [ -z "$TTY" ]; then  # no terminal (tests, piped answers): a typed number
    echo "$_judul:"
    for ((_k = 0; _k < _n; _k++)); do echo "    $((_k + 1)). ${_opsi[_k]}"; done
    while :; do
      read -r -p "    Pilih nomor [1]: " _k || gagal "Masukan berakhir sebelum semua pertanyaan dijawab."
      _k="${_k:-1}"
      if [[ "$_k" =~ ^[0-9]+$ ]] && [ "$_k" -ge 1 ] && [ "$_k" -le "$_n" ]; then break; fi
      echo "    Isi angka 1 sampai $_n."
    done
    printf -v "$_var" '%s' "$(( _k - 1 ))"
    return
  fi
  echo "$_judul:"
  while :; do
    for ((_k = 0; _k < _n; _k++)); do
      if [ "$_k" -eq "$_i" ]; then
        printf '\r\033[K    \033[7m > %s \033[0m\n' "${_opsi[_k]}"
      else
        printf '\r\033[K       %s\n' "${_opsi[_k]}"
      fi
    done
    IFS= read -rsn1 _r || gagal "Masukan berakhir sebelum semua pertanyaan dijawab."
    [ -n "$_r" ] || break  # Enter
    if [ "$_r" = $'\e' ]; then
      IFS= read -rsn2 _r || true
      case "$_r" in
        *A) _i=$(( (_i + _n - 1) % _n )) ;;
        *B) _i=$(( (_i + 1) % _n )) ;;
      esac
    fi
    printf '\033[%dA' "$_n"
  done
  # the list folds into one answered line
  printf '\033[%dA\r\033[J%s: %s\n' "$(( _n + 1 ))" "$_judul" "${_opsi[_i]}"
  printf -v "$_var" '%s' "$_i"
}

terjangkau() {  # terjangkau <host> <port>: a TCP connect within 3 seconds
  # shellcheck disable=SC2016  # $1 and $2 are the inner bash's arguments
  timeout 3 bash -c 'exec 3<>"/dev/tcp/$1/$2"' _ "$1" "$2" 2>/dev/null
}

cek_jangkau() {  # cek_jangkau <host> <port>: 0 to keep the answer, 1 to ask again
  local _pilih
  printf '    Memeriksa sambungan ke %s:%s ... ' "$1" "$2"
  if terjangkau "$1" "$2"; then
    echo "tersambung."
    return 0
  fi
  echo "tidak tersambung."
  echo "    Alatnya mungkin mati, kabelnya lepas, atau alamatnya salah."
  pilih _pilih "    Lanjut bagaimana" "Isi ulang alamatnya" "Pakai alamat ini, alat dinyalakan nanti"
  [ "$_pilih" = 1 ]
}

host_sah() { [[ "$1" =~ ^[A-Za-z0-9]([A-Za-z0-9.-]{0,252})$ ]]; }

tanya_host() {  # tanya_host <var> <prompt> [<default>]: an IP or host name
  local _host
  while :; do
    tanya _host "$2" "${3:-}"
    if host_sah "$_host"; then break; fi
    echo "    Isi alamat IP, contoh 10.43.0.31 (alamat alat, README \"Network\")."
  done
  printf -v "$1" '%s' "$_host"
}

# Same address = one shared reader or module (next antenna or coil); parallel arrays as bash 3.2 has no maps.
DEV_JENIS=() DEV_ALAMAT=() DEV_ID=() DEV_BARIS=() DEV_BERIKUT=()
DEV_ESP32=()  # an ESP32 board: 1; DEV_NAIK/TURUN/LOOP its last lane's relays and loop (a shared portal's default)
DEV_LOOPS=() DEV_NAIK=() DEV_TURUN=() DEV_LOOP=()
LALU_io="" LANES=""  # LALU_io: the previous lane module as host:port, "sim" or empty

cari_perangkat() {  # cari_perangkat io <host:port>: prints its index, or nothing
  local i
  for ((i = 0; i < ${#DEV_ID[@]}; i++)); do
    if [ "${DEV_JENIS[$i]}" = "$1" ] && [ "${DEV_ALAMAT[$i]}" = "$2" ]; then echo "$i"; return; fi
  done
}

perangkat() {  # perangkat io <lane>: sets PAKAI (module id), NOMOR (barrier coil), TURUN (lowering relay, empty: none) and LOOP (loop input)
  local jenis="$1" h port unit i nama port_awal awal lalu hl pil opsi esp="" loops
  nama="Modul IO (pembuka palang dan sensor loop)"; port_awal=502; awal=0; lalu="$LALU_io"
  hl=""
  [ -z "$lalu" ] || [ "$lalu" = sim ] || hl="${lalu%:*}"
  while :; do
    opsi=("Belum ada alat (simulasi)" "Modul Modbus TCP (isi alamat IP)" "Relay WiFi ESP32 (isi alamat IP)")
    [ -z "$hl" ] || opsi=("Sama dengan jalur sebelumnya ($lalu)" "${opsi[@]}")
    pilih pil "  $nama" "${opsi[@]}"
    [ -z "$hl" ] || pil=$(( pil - 1 ))  # -1 = the previous lane device
    if [ "$pil" -eq -1 ]; then h="$hl"; port="${lalu##*:}"; break; fi
    if [ "$pil" -eq 0 ]; then h=sim; port=1; break; fi
    esp=""; port_awal=502
    if [ "$pil" -eq 2 ]; then esp=1; port_awal=80; fi
    tanya_host h "    Alamat IP" "$hl"
    port="$port_awal"
    for ((i = 0; i < ${#DEV_ID[@]}; i++)); do  # a known host offers its port again
      if [ "${DEV_JENIS[$i]}" = "$jenis" ] && [ "${DEV_ALAMAT[$i]%:*}" = "$h" ]; then port="${DEV_ALAMAT[$i]##*:}"; fi
    done
    tanya_angka port "    Port (biarkan bawaan bila ragu)" "$port" 1 65535
    [ -n "$(cari_perangkat "$jenis" "$h:$port")" ] && break  # already checked for an earlier lane
    cek_jangkau "$h" "$port" && break
  done
  if [ "$h" = sim ]; then lalu=sim; else lalu="$h:$port"; fi
  LALU_io="$lalu"
  i="$(cari_perangkat "$jenis" "$h:$port")"
  if [ -z "$i" ]; then
    i=${#DEV_ID[@]}
    DEV_JENIS[i]="$jenis"
    DEV_ALAMAT[i]="$h:$port"
    DEV_ID[i]="$jenis-$(( $(printf '%s\n' "${DEV_JENIS[@]}" | grep -cx "$jenis") ))"
    DEV_BERIKUT[i]=$awal
    DEV_ESP32[i]=""
    if [ "$h" = sim ]; then
      DEV_BARIS[i]="    - { id: ${DEV_ID[i]}, driver: sim, host: 127.0.0.1, port: 1, unit: 1 }"
    elif [ -n "$esp" ]; then
      echo "    Loop detector di ESP32 menurunkan palang sendiri setelah truk lewat; 0 = belum ada (palang turun lewat tombol Selesai di tablet)."
      tanya_angka loops "    Jumlah loop detector yang tersambung ke ESP32" 2 0 8
      DEV_ESP32[i]=1; DEV_LOOPS[i]=$loops; DEV_NAIK[i]=1; DEV_TURUN[i]=2; DEV_LOOP[i]=1
      # the key itself goes in edge.env (SPBE_RELAY_KEY), never in config.yaml
      DEV_BARIS[i]="    - { id: ${DEV_ID[i]}, driver: esp32_http, host: $h, port: $port, unit: 0, key_env: SPBE_RELAY_KEY, loops: $loops }"
    else
      tanya_angka unit "    ID unit Modbus (tertulis di modul, biasanya 1)" 1 0 255
      DEV_BARIS[i]="    - { id: ${DEV_ID[i]}, driver: modbus_tcp, host: $h, port: $port, unit: $unit }"
    fi
  fi
  PAKAI="${DEV_ID[i]}"
  TURUN=""
  if [ -n "${DEV_ESP32[i]}" ]; then
    relay_esp32 "$i"
    return
  fi
  NOMOR="${DEV_BERIKUT[i]}"
  LOOP="$NOMOR"
  if [ "$h" = sim ]; then
    :  # a simulated device has no plugs to ask about
  else
    echo "    Nomor di modul dihitung dari 0: \"Relay 1\" dan \"DI1\" = 0, \"Relay 2\" dan \"DI2\" = 1, dst."
    tanya_angka NOMOR "    Nomor relay pembuka palang" "$NOMOR" 0 255
    tanya_angka LOOP "    Nomor input sensor loop (deteksi truk)" "$NOMOR" 0 255
  fi
  DEV_BERIKUT[i]=$(( NOMOR + 1 ))
}

relay_esp32() {  # relay_esp32 <device index>: sets NOMOR, TURUN and LOOP for a lane on an ESP32 board
  local i="$1" n="${DEV_LOOPS[$1]}"
  echo "    Nomor relay ESP32 dihitung dari 1 (\"Relay 1\" = 1). Jalur masuk dan keluar lewat satu gate: nomor relay dan loop sama."
  while :; do
    tanya_angka NOMOR "    Nomor relay pembuka palang" "${DEV_NAIK[i]}" 1 4
    tanya_angka TURUN "    Nomor relay penurun palang" "${DEV_TURUN[i]}" 1 4
    [ "$NOMOR" != "$TURUN" ] && break
    echo "    Relay pembuka dan penurun harus beda."
  done
  if [ "$n" -gt 0 ]; then
    tanya_angka LOOP "    Nomor loop detector di ESP32 (\"Loop 1\" = 1)" "${DEV_LOOP[i]}" 1 "$n"
  else
    LOOP="$NOMOR"  # no loop on the board: unused, but unique per portal and equal on a shared one
  fi
  DEV_NAIK[i]=$NOMOR; DEV_TURUN[i]=$TURUN; DEV_LOOP[i]=$LOOP
}

baris_perangkat() {  # baris_perangkat io: the YAML list lines of that kind
  local i
  for ((i = 0; i < ${#DEV_ID[@]}; i++)); do
    [ "${DEV_JENIS[$i]}" != "$1" ] || printf '%s\n' "${DEV_BARIS[$i]}"
  done
}

kamera() {  # kamera <var> <question> <label of none> [tablet]: a camera's YAML flow text, or "sim"; tablet offers the tablet camera first, the default
  local _pil _url _kh _kp _tablet=0
  local _opsi=("$3" "Kamera RTSP (isi URL)" "Webcam USB (isi nomor)")
  if [ -n "${4:-}" ]; then _opsi=("Kamera tablet (kamera depan tablet)" "${_opsi[@]}"); _tablet=1; fi
  while :; do
    pilih _pil "  $2" "${_opsi[@]}"
    if [ "$_tablet" -eq 1 ] && [ "$_pil" -eq 0 ]; then printf -v "$1" '%s' "{ url: tablet, driver: tablet }"; return; fi
    _pil=$(( _pil - _tablet ))
    if [ "$_pil" -eq 0 ]; then printf -v "$1" '%s' sim; return; fi
    if [ "$_pil" -eq 2 ]; then
      tanya_angka _url "    Nomor webcam (yang pertama = 0)" 0 0 99
      printf -v "$1" "{ url: '%s', driver: webcam }" "$_url"
      return
    fi
    tanya _url "    URL RTSP (contoh rtsp://admin:sandi@10.43.0.11:554/stream1)"
    if ! [[ "$_url" =~ ^rtsps?://[^[:space:]\'\"]+$ ]]; then
      echo "    URL harus diawali rtsp:// tanpa spasi atau tanda kutip."
      continue
    fi
    _kh="${_url#*://}"; _kh="${_kh%%/*}"; _kh="${_kh##*@}"
    _kp=554
    if [[ "$_kh" =~ :([0-9]+)$ ]]; then _kp="${BASH_REMATCH[1]}"; _kh="${_kh%:*}"; fi
    cek_jangkau "$_kh" "$_kp" && break
  done
  printf -v "$1" "{ url: '%s', driver: rtsp }" "$_url"
}

tambah_lajur() {  # tambah_lajur <IN|OUT> <n>
  local id="$1-$2" anpr wajah wajib=false
  echo
  echo "  -- Jalur $id ($([ "$1" = IN ] && echo masuk || echo keluar)) --"
  perangkat io "$id"
  local io="{ module: $PAKAI, barrier_coil: $NOMOR, loop_input: $LOOP }"
  [ -z "$TURUN" ] || io="{ module: $PAKAI, barrier_coils: [$NOMOR], close_coils: [$TURUN], loop_input: $LOOP }"
  kamera anpr "Kamera plat nomor" "Belum ada (simulasi)"
  [ "$anpr" = sim ] && anpr="{ url: $KAMERA_SIM, driver: file }"
  wajah=null
  if [ "$1" = IN ]; then
    kamera wajah "Kamera wajah pengemudi" "Belum ada (tanpa cek wajah)" tablet
    if [ "$wajah" = sim ]; then wajah=null; else wajib=true; fi
  fi
  LANES+="  - id: $id
    direction: $1
    purpose: MIXED
    anpr_camera: $anpr
    face_camera: $wajah
    io: $io
    face_required: $wajib
"
}

tulis_config() {  # tulis_config <file>: asks every lane and device, writes the template with them
  local masuk keluar i
  echo "  Tekan Enter untuk memakai nilai dalam kurung siku."
  [ -z "$TTY" ] || echo "  Pada daftar pilihan: geser dengan panah atas/bawah, lalu tekan Enter."
  echo
  while :; do
    tanya_angka masuk "  Jumlah jalur MASUK" 1 0 8
    tanya_angka keluar "  Jumlah jalur KELUAR" 1 0 8
    [ $(( masuk + keluar )) -ge 1 ] && break
    echo "    Minimal satu jalur."
  done
  for ((i = 1; i <= masuk; i++)); do tambah_lajur IN "$i"; done
  for ((i = 1; i <= keluar; i++)); do tambah_lajur OUT "$i"; done
  # other template sections stay; ENVIRON (not -v) so a backslash in a camera URL is not read as an escape
  BARU_LANES="$LANES" BARU_IO="$(baris_perangkat io)" awk '
    /^lanes:/ { printf "lanes:\n%s\ndevices:\n  io_modules:\n%s\n\n",
                ENVIRON["BARU_LANES"], ENVIRON["BARU_IO"]; skip = 1; next }
    /^timeouts:/ { skip = 0 }
    !skip' "$TEMPLAT" > "$1"
}

ringkas_config() {  # ringkas_config <file>: each lane and its devices in plain words, camera passwords hidden
  local py=python3
  [ ! -x "$PY_EDGE" ] || py="$PY_EDGE"
  "$py" - "$1" "$KAMERA_SIM" 2>/dev/null <<'PY' && return
import re, sys
import yaml

cfg = yaml.safe_load(open(sys.argv[1]))
dev = cfg.get("devices") or {}
alat = {d["id"]: d for d in dev.get("io_modules") or []}


def nyata(d):
    return d is not None and d.get("driver") != "sim"


def alamat(d):
    return f"{d.get('host')}:{d.get('port')}" if nyata(d) else "simulasi (belum ada alat)"


def kamera(k, kosong):
    if not k:
        return kosong
    if k.get("driver") == "file" and k.get("url") == sys.argv[2]:
        return "simulasi (belum ada kamera)"
    if k.get("driver") == "tablet":
        return "kamera tablet (kamera depan tablet)"
    if k.get("driver") == "webcam":
        return f"webcam USB nomor {k.get('url')}"
    return re.sub(r"(://[^:/@]*):[^@/]*@", r"\1:***@", str(k.get("url")))


baris = []
for ln in cfg.get("lanes") or []:
    io = ln.get("io") or {}
    m = alat.get(io.get("module"))
    masuk = ln.get("direction") == "IN"
    baris.append(f"  Jalur {ln.get('id')} ({'masuk' if masuk else 'keluar'})")
    baris.append("    RFID          : diatur di web, menu Developer > Perangkat > tab Reader RFID")
    naik = '+'.join(str(c) for c in io.get('barrier_coils') or [io.get('barrier_coil')])
    turun = '+'.join(str(c) for c in io.get('close_coils') or [])
    relay = f"relay naik {naik}, turun {turun}" if turun else f"relay {naik}"
    loop = f"input loop {io.get('loop_input')}"
    if m and m.get("driver") == "esp32_http" and not m.get("loops"):
        loop = "tanpa loop (palang turun lewat tombol Selesai di tablet)"
    palang = f" (unit {m.get('unit')}), {relay}, {loop}"
    baris.append(f"    Palang & loop : {alamat(m)}" + (palang if nyata(m) else ""))
    baris.append(f"    Kamera plat   : {kamera(ln.get('anpr_camera'), 'tidak ada')}")
    if masuk:
        baris.append(f"    Kamera wajah  : {kamera(ln.get('face_camera'), 'tidak ada (tanpa cek wajah)')}")
    baris.append("")
# an existing config is never rewritten here: say what a technician adds by hand (README "Loop detectors")
for d in alat.values():
    if d.get("driver") != "esp32_http":
        continue
    if not d.get("loops"):
        baris.append(f"  Perhatian: ESP32 {d.get('id')} tanpa 'loops:' di config.yaml, jadi palang tidak turun sendiri.")
        baris.append("    Bila loop detector tersambung: tambahkan 'loops: 2' pada baris modul ini, dan 'loop_input: 1'")
        baris.append("    pada jalur IN dan OUT yang lewat gate yang sama (README deploy/pc-spbe, Loop detectors).")
    if not d.get("key_env"):
        baris.append(f"  Perhatian: ESP32 {d.get('id')} tanpa 'key_env: SPBE_RELAY_KEY': kiriman loop dari ESP32 ditolak.")
print("\n".join(baris).rstrip())
PY
  # shortcut: without PyYAML the raw lanes and devices are shown, camera passwords still hidden
  sed -n '/^lanes:/,/^timeouts:/p' "$1" | sed '/^timeouts:/d; s#\(://[^:/@]*\):[^@/]*@#\1:***@#g'
}

if [ -n "$HANYA_CONFIG" ]; then
  tulis_config "$HANYA_CONFIG"
  echo
  ringkas_config "$HANYA_CONFIG"
  echo
  echo "Config ditulis ke $HANYA_CONFIG."
  exit 0
fi

# ---------- full install ----------
[ "$(id -u)" -eq 0 ] || gagal "Jalankan sebagai root: sudo $0"
echo "Pemasangan PC SPBE"
[ -f "$DIR/VERSI" ] && sed 's/^/  /' "$DIR/VERSI"
if [ -f "$DIR/SHA256SUMS" ]; then
  printf '  Memeriksa keutuhan berkas pemasangan ... '
  (cd "$DIR" && sha256sum -c --quiet SHA256SUMS) || gagal "Berkas pemasangan rusak atau berubah (SHA256SUMS tidak cocok). Unduh ulang."
  echo "utuh."
fi

SEMENTARA="$(mktemp -d)"
trap 'rm -rf "$SEMENTARA"' EXIT

judul 1/4 "Server"
URL_LAMA="$(python3 -c 'import json; print(json.load(open("/etc/perta-pas/pasang.json"))["server"])' 2>/dev/null || true)"
while :; do
  tanya URL "  Alamat server PERTA PAS (tekan Enter bila sudah benar)" "${URL_LAMA:-$URL_BAWAAN}"
  [[ "$URL" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?/?$ ]] && break
  echo "    Alamat harus diawali https://, contoh $URL_BAWAAN"
done

judul 2/4 "Jalur gate dan alatnya"
CONFIG_BARU=""
if [ -f "$ETC/config.yaml" ] && ! cmp -s "$ETC/config.yaml" "$TEMPLAT"; then
  echo "  PC ini sudah punya isian jalur:"
  echo
  ringkas_config "$ETC/config.yaml"
  echo
  pilih PAKAI_LAMA "  Pakai isian ini" "Ya, pakai isian ini" "Tidak, isi ulang dari awal"
  if [ "$PAKAI_LAMA" = 1 ]; then CONFIG_BARU="$SEMENTARA/config.yaml"; echo; fi
else
  CONFIG_BARU="$SEMENTARA/config.yaml"
fi
[ -z "$CONFIG_BARU" ] || tulis_config "$CONFIG_BARU"

judul 3/4 "Periksa sebelum memasang"
echo "  Server : $URL"
echo
ringkas_config "${CONFIG_BARU:-$ETC/config.yaml}"
echo
if systemctl is-active --quiet spbe-edge 2>/dev/null; then
  echo "  Perhatian: gate sedang berjalan. Gate berhenti sekitar 5 menit selama aplikasi dipasang ulang."
  echo
fi
pilih LANJUT "  Lanjut memasang" "Ya, pasang sekarang" "Batal"
[ "$LANJUT" = 0 ] || gagal "Dibatalkan. Tidak ada yang diubah."

judul 4/4 "Memasang (sekitar 10 menit, butuh internet)"
# ---------- agen-lokasi: asks nothing, so its long output goes to a log ----------
VERSI_AGEN="$(sed -n 's/^agen_lokasi=//p' "$DIR/VERSI" 2>/dev/null || true)"
if [ -n "$VERSI_AGEN" ] && [ "$(cat "$PENANDA_AGEN" 2>/dev/null)" = "$VERSI_AGEN" ] && [ "$URL_LAMA" = "$URL" ] \
  && systemctl is-enabled --quiet agen-lokasi 2>/dev/null; then
  echo "==> agen-lokasi $VERSI_AGEN sudah terpasang, dilewati"
elif [ -x "$AGEN/install.sh" ]; then
  printf '==> agen-lokasi (penghubung PC ke server) ... '
  if ! "$AGEN/install.sh" --url "$URL" --spbe > "$LOG_AGEN" 2>&1; then
    echo "gagal."
    tail -n 15 "$LOG_AGEN" | sed 's/^/    /'
    gagal "Pemasangan agen-lokasi gagal. Catatan lengkap: $LOG_AGEN"
  fi
  echo "selesai."
  [ -z "$VERSI_AGEN" ] || printf '%s\n' "$VERSI_AGEN" > "$PENANDA_AGEN"
elif systemctl is-enabled --quiet agen-lokasi 2>/dev/null; then
  echo "==> agen-lokasi sudah terpasang (tidak ada di bundel), dilewati"
else
  gagal "agen-lokasi tidak ada di $AGEN dan belum terpasang. Pakai bundel dari deploy/pc-spbe/bundle.sh."
fi

# ---------- spbe-gate: asks the activation code and the first Developer itself, so its output stays on screen ----------
install -d -m 0755 "$KAMERA_SIM"
echo "==> spbe-gate (aplikasi gate; kode aktivasi dan Developer pertama ditanyakan di bawah)"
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
for s in agen-lokasi spbe-edge spbe-web spbe-tls spbe-rekam; do
  printf '  %-12s %s\n' "$s" "$(systemctl is-active "$s" 2>/dev/null || true)"
done
echo "  Aktivasi PC  $AKTIF"
if grep -q 'driver: *esp32_http' "$ETC/config.yaml" 2>/dev/null; then
  if grep -q '^SPBE_RELAY_KEY=.' "$ETC/edge.env" 2>/dev/null; then
    echo "  Kunci ESP32  SPBE_RELAY_KEY terisi"
  else
    echo "  Kunci ESP32  BELUM: tambahkan SPBE_RELAY_KEY=<kunci firmware ESP32> ke $ETC/edge.env,"
    echo "               lalu sudo systemctl restart spbe-edge (tanpa kunci, kiriman loop ESP32 ditolak)"
  fi
fi
IP="$(hostname -I | awk '{print $1}')"
case " $(hostname -I) " in *" 10.42.0.1 "*) IP=10.42.0.1 ;; esac  # the tablet joins the PC's hotspot (NetworkManager's address)
echo "  Tablet       https://$IP:8443/ (sekali dulu: unduh sertifikat dari http://$IP:8009/, pasang lewat Setelan > Sertifikat CA)"
echo "  Cek lengkap  sudo bash /opt/spbe-gate/app/deploy/pc-spbe/cek.sh"
echo "=============================================="
