#!/usr/bin/env bash
# Checks an installed PC SPBE: services, activation, edge health, HTTPS for the tablet, clock and disk. Exit 1 on a failure; --mesin: KODE|label lines (README)
set -uo pipefail

MESIN=0
case "${1:-}" in
  "") ;;
  --mesin) MESIN=1 ;;
  *) echo "Penggunaan: $0 [--mesin]" >&2; exit 2 ;;
esac
[ "$(id -u)" = 0 ] || { echo "Jalankan dengan sudo: sudo bash $0" >&2; exit 2; }
TLS="${TLS_DIR:-/etc/spbe-gate/tls}"
GAGAL=0
baris() {
  if [ "$MESIN" = 1 ]; then
    printf '%s|%s\n' "$1" "$(printf '%s' "$2" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9' '-' | cut -c1-36)"
  else
    printf '  %-6s %-18s %s\n' "$1" "$2" "$3"
  fi
  [ "$1" = OK ] || [ "$1" = INFO ] || GAGAL=1
}

[ "$MESIN" = 1 ] || echo "Cek PC SPBE ($(hostname), $(date '+%d-%m-%Y %H:%M'))"
for s in agen-lokasi spbe-edge spbe-web spbe-tls; do
  st="$(systemctl is-active "$s" 2>/dev/null)"
  if [ "$st" = active ]; then baris OK "$s" "berjalan"; else baris GAGAL "$s" "$st (lihat: journalctl -u $s -n 50)"; fi
done

H="$(mktemp)"
trap 'rm -f "$H"' EXIT
printf 'Authorization: Bearer %s\n' "$(tr -d '\n' < /etc/perta-pas/serah-token 2>/dev/null)" > "$H"
AGEN="$(curl -fsS --max-time 5 -H "@$H" http://127.0.0.1:8472/v1/agent/status 2>/dev/null)"
if [ -z "$AGEN" ]; then
  baris GAGAL "aktivasi" "agen-lokasi tidak menjawab"
else
  # one line per finding, as "KODE|label|text"; read without a pipe so GAGAL survives the loop
  while IFS='|' read -r k l t; do baris "$k" "$l" "$t"; done < <(python3 - "$AGEN" <<'PY'
import json, sys
from datetime import datetime
a = json.loads(sys.argv[1])
def lokal(t, f="%d-%m-%Y %H:%M"):
    return datetime.fromisoformat(t).astimezone().strftime(f) if t else "belum pernah"
if a.get("activated"):
    spbe = a.get("spbe") or {}
    print(f"OK|aktivasi|{a.get('name')} untuk SPBE {spbe.get('code', '?')}, sertifikat sampai {lokal(a.get('certificate_expires_at'), '%d-%m-%Y')}")
else:
    print("GAGAL|aktivasi|belum diaktivasi (buka Aktivasi PC di spbe-gate)")
print(f"OK|lapor terakhir|{lokal(a.get('last_report_at'))}, antrian {a.get('queue_size', 0)}")
for alarm in a.get("alarms") or []:
    print(f"GAGAL|alarm agen|{alarm}")
PY
)
fi

EDGE="$(curl -fsS --max-time 5 http://127.0.0.1:8011/api/health 2>/dev/null)"
if [ -z "$EDGE" ]; then
  baris GAGAL "edge" "tidak menjawab di port 8011"
else
  while IFS='|' read -r k l t; do baris "$k" "$l" "$t"; done < <(python3 - "$EDGE" <<'PY'
import json, sys
e = json.loads(sys.argv[1])
print(("OK" if e.get("db") else "GAGAL") + "|database|" + ("tersambung" if e.get("db") else "tidak tersambung"))
for lane, ok in (e.get("cameras") or {}).items():
    print(("OK" if ok else "GAGAL") + f"|kamera wajah {lane}|" + ("siap" if ok else "tidak ada gambar (cek kabel, daya, dan URL kamera)"))
for mod, ok in (e.get("io") or {}).items():
    print(("OK" if ok else "GAGAL") + f"|modul IO {mod}|" + ("tersambung" if ok else "tidak tersambung (cek kabel dan IP)"))
for code, ok in (e.get("rfid") or {}).items():
    print(("OK" if ok else "GAGAL") + f"|reader RFID {code}|" + ("tersambung" if ok else "tidak tersambung (cek kabel, daya, IP dan port)"))
for code, ok in (e.get("anpr") or {}).items():
    print(("OK" if ok else "GAGAL") + f"|kamera plat {code}|" + ("siap" if ok else "tidak ada gambar (cek kabel, daya, IP dan sandi kamera)"))
PY
)
fi

IP="$(hostname -I | awk '{print $1}')"
case " $(hostname -I) " in *" 10.42.0.1 "*) IP=10.42.0.1 ;; esac  # the tablet's address on the hotspot
SAN="$(openssl x509 -in "$TLS/server.crt" -noout -ext subjectAltName 2>/dev/null)"
DIPAKAI="$(hostname -I | tr " " "\n" | grep -E "^[0-9.]+$")"  # the tablet uses IPv4 on the LAN
# with a hotspot the tablet uses only its address, so a new modem (another LAN address) is no failure
[ "$IP" != 10.42.0.1 ] || DIPAKAI=10.42.0.1
for ip in $DIPAKAI; do
  case "$SAN" in
    *"IP Address:$ip"*) baris OK "sertifikat" "mencakup $ip" ;;
    *) baris GAGAL "sertifikat" "tidak mencakup $ip (sudo systemctl restart spbe-tls)" ;;
  esac
done
KODE="$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 --cacert "$TLS/ca.crt" "https://$IP:8443/" 2>/dev/null)"
case "$KODE" in
  2??|3??) baris OK "https tablet" "https://$IP:8443/ menjawab ($KODE)" ;;
  *) baris GAGAL "https tablet" "https://$IP:8443/ tidak menjawab ($KODE)" ;;
esac
KODE="$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "http://$IP:8009/" 2>/dev/null)"
if [ "$KODE" = 200 ]; then baris OK "halaman sertifikat" "http://$IP:8009/"; else baris GAGAL "halaman sertifikat" "http://$IP:8009/ menjawab $KODE"; fi

if [ "$(timedatectl show -p NTPSynchronized --value 2>/dev/null)" = yes ]; then
  baris OK "jam" "tersinkron NTP"
else
  baris GAGAL "jam" "belum tersinkron (sudo systemctl restart systemd-timesyncd)"
fi
ALAMAT="$(ip -o -4 addr show)"
if grep ' 10\.43\.0\.1/' <<< "$ALAMAT" >/dev/null; then baris OK "jaringan alat" "10.43.0.1"; else baris GAGAL "jaringan alat" "10.43.0.1 tidak ada (jalankan installer lagi)"; fi
if [ -f /etc/systemd/network/20-hotspot.network ]; then
  if systemctl is-active --quiet hostapd && grep ' 10\.42\.0\.1/' <<< "$ALAMAT" >/dev/null; then
    baris OK "hotspot tablet" "$(sed -n 's/^ssid=//p' /etc/hostapd/hostapd.conf 2>/dev/null) di 10.42.0.1"
  else
    baris GAGAL "hotspot tablet" "mati (journalctl -u hostapd -u systemd-networkd)"
  fi
else
  baris INFO "hotspot tablet" "tidak ada (tablet lewat LAN klien)"
fi
# output kept first: grep -q quits early and pipefail would count the writer's SIGPIPE as a failure
UFW="$(ufw status 2>/dev/null)"
SSHD_T="$(sshd -T 2>/dev/null)"
if grep -q '^Status: active' <<< "$UFW"; then baris OK "firewall" "aktif"; else baris GAGAL "firewall" "mati (jalankan installer lagi)"; fi
if grep -qx 'passwordauthentication no' <<< "$SSHD_T"; then
  baris OK "ssh" "hanya key"
else
  baris GAGAL "ssh" "login sandi masih boleh (pasang key dengan ssh-copy-id, lalu installer lagi)"
fi
if [ -f /etc/grub.d/01_spbe-gate ] && grep -q -- --unrestricted /etc/grub.d/10_linux; then baris OK "menu boot" "bersandi"; else baris GAGAL "menu boot" "tanpa sandi (jalankan installer lagi di terminal)"; fi
TS_IP="$(ip -4 -o addr show dev tailscale0 2>/dev/null | awk '$4 ~ /^100\./ { split($4, a, "/"); print a[1]; exit }' || true)"
CCTV_DENGAR="$(ss -Hltn 'sport = :8554' 2>/dev/null | awk '{ print $4 }' || true)"
if [ ! -f /etc/systemd/system/spbe-cctv.service ]; then
  baris INFO "CCTV relay" "tidak dipasang"
elif [ -z "$TS_IP" ]; then
  baris GAGAL "CCTV relay" "gagal (VPN tailscale0 belum tersambung)"
elif ! systemctl is-active --quiet spbe-cctv; then
  baris GAGAL "CCTV relay" "gagal (journalctl -u spbe-cctv -n 20)"
elif ! grep -qxF "$TS_IP:8554" <<< "$CCTV_DENGAR"; then
  # mulai reads the tailnet IP once at start: a re-registered node leaves MediaMTX on the old one
  baris GAGAL "CCTV relay" "gagal (alamat VPN berubah: sudo systemctl restart spbe-cctv)"
else
  baris OK "CCTV relay" "aktif"
fi
PAKAI="$(df --output=pcent / | tail -1 | tr -dc '0-9')"
if [ ! -f /etc/systemd/system/spbe-rekam.service ]; then
  baris INFO "rekaman" "tidak dipasang"
elif systemctl is-active --quiet spbe-rekam; then
  baris OK "rekaman" "aktif, $(du -sh /var/lib/spbe-gate/data/rekaman 2>/dev/null | cut -f1 || echo 0) dari maks 100G"
else
  baris GAGAL "rekaman" "mati (journalctl -u spbe-rekam -n 20)"
fi
if [ "${PAKAI:-100}" -lt 90 ]; then baris OK "disk" "terpakai $PAKAI%"; else baris GAGAL "disk" "terpakai $PAKAI%, hampir penuh"; fi

if [ "$MESIN" = 0 ]; then
  echo
  if [ "$GAGAL" = 0 ]; then echo "Semua cek lulus."; else echo "Ada cek yang gagal, lihat baris GAGAL di atas."; fi
fi
exit "$GAGAL"
