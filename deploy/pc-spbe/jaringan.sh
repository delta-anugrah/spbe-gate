#!/usr/bin/env bash
# Device network 10.43.0.1 and tablet hotspot 10.42.0.1 on any modem; jaringan.sh <kode> (README "Network").
set -euo pipefail

[ "$(id -u)" = 0 ] || { echo "Jalankan sebagai root: sudo bash $0 <kode SPBE>" >&2; exit 1; }
KODE="${1:?kode SPBE}"
ALAT_IP=10.43.0.1 ALAT_NET=10.43.0.0/24       # the devices: same addresses at every SPBE (README, "Network")
HOTSPOT_IP=10.42.0.1 HOTSPOT_NET=10.42.0.0/24  # the tablet
langkah() { echo "==> $*"; }

# Wi-Fi as the update's internet (README "Update over Wi-Fi"): hostapd would drop it mid-download, so touch nothing
for d in /sys/class/net/*; do
  if [ -d "$d/wireless" ] && systemctl is-active --quiet "wpa_supplicant@${d##*/}"; then
    echo "PERINGATAN: Wi-Fi ${d##*/} sedang dipakai untuk internet; jaringan alat dan hotspot tidak diubah." >&2
    echo "Setelah selesai, nyalakan hotspot lagi (deploy/pc-spbe/README.md, Update over Wi-Fi)." >&2
    exit 0
  fi
done

# ---------- the devices' address on the LAN cable, beside the modem's DHCP address ----------
langkah "Jaringan alat ($ALAT_IP)"
# whole outputs kept in variables: a reader quitting early would kill a writer under pipefail
RUTE="$(ip -o route show default)"
LAN="$(awk '!d {for (i = 1; i < NF; i++) if ($i == "dev") d = $(i + 1)} END {print d}' <<< "$RUTE")"
[ -n "$LAN" ] || LAN="$(ip -o link show | awk -F': ' '!d && $2 ~ /^en/ {d = $2} END {print d}')"
ALAMAT="$(ip -o -4 addr show)"
# the port's networkd file, whatever netplan named it: a drop-in beside it adds the address, the modem's DHCP stays
BERKAS="$(networkctl status "$LAN" 2>/dev/null | awk -F': ' '$1 ~ /Network File$/ {print $2}')"
if [ -z "$LAN" ]; then
  echo "PERINGATAN: tidak ada port LAN, jaringan alat dilewati." >&2
elif [ -z "$BERKAS" ] || [ "$BERKAS" = n/a ]; then
  echo "PERINGATAN: $LAN tidak diatur systemd-networkd, jaringan alat dilewati." >&2
elif awk -v d="$LAN" '$2 != d {print $4}' <<< "$ALAMAT" | grep '^10\.43\.0\.' >/dev/null; then
  echo "PERINGATAN: 10.43.0.x sudah dipakai interface lain, jaringan alat dilewati." >&2
elif awk -v d="$LAN" -v ip="$ALAT_IP/" '$2 == d && index($4, ip) != 1 {print $4}' <<< "$ALAMAT" | grep '^10\.43\.0\.' >/dev/null; then
  echo "PERINGATAN: modem klien memakai 10.43.0.x, bentrok dengan alamat alat. Ganti subnet modem." >&2
else
  rm -f /etc/systemd/network/*.network.d/spbe-alat.conf  # one drop-in only, also after the port's file was renamed
  install -d -m 0755 "/etc/systemd/network/${BERKAS##*/}.d"
  printf '[Network]\nAddress=%s/24\n' "$ALAT_IP" > "/etc/systemd/network/${BERKAS##*/}.d/spbe-alat.conf"
  networkctl reload
  for _ in $(seq 1 10); do ip -o -4 addr show dev "$LAN" | grep " $ALAT_IP/" >/dev/null && break; sleep 1; done
  ip -o -4 addr show dev "$LAN" | grep " $ALAT_IP/" >/dev/null || { echo "Alamat $ALAT_IP tidak terpasang di $LAN." >&2; exit 1; }
  echo "Alat dijangkau lewat $LAN di $ALAT_NET (PC $ALAT_IP)."
fi

# ---------- the tablet's hotspot: hostapd + systemd-networkd's DHCP server and NAT ----------
langkah "Hotspot tablet ($HOTSPOT_IP)"
WIFI=""
for d in /sys/class/net/*; do
  if [ -z "$WIFI" ] && [ -d "$d/wireless" ]; then WIFI="${d##*/}"; fi
done
if [ -z "$WIFI" ]; then
  echo "PERINGATAN: tidak ada Wi-Fi di PC ini, hotspot dilewati (tablet lewat LAN klien)."
  exit 0
fi
if systemctl is-active --quiet NetworkManager; then
  echo "PERINGATAN: NetworkManager aktif; hotspot dibuat manual (README, Network)." >&2
  exit 0
fi
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1  # no "services to restart" chatter
dpkg -s hostapd >/dev/null 2>&1 || { apt-get update -qq; apt-get install -y -qq hostapd >/dev/null; }

HOSTAPD=/etc/hostapd/hostapd.conf
BARU=""
if [ ! -f "$HOSTAPD" ]; then
  SANDI="$(python3 -c 'import secrets; print(secrets.token_urlsafe(9))')"
  BARU="SPBE-GATE-$KODE"
  install -m 0600 /dev/null "$HOSTAPD"  # 0600 before the password is in it
  printf '%s\n' "interface=$WIFI" driver=nl80211 "ssid=$BARU" country_code=ID hw_mode=g channel=6 ieee80211n=1 \
    wpa=2 wpa_key_mgmt=WPA-PSK rsn_pairwise=CCMP "wpa_passphrase=$SANDI" > "$HOSTAPD"
fi
chmod 0600 "$HOSTAPD"
sed -i "s/^interface=.*/interface=$WIFI/" "$HOSTAPD"  # the Wi-Fi card's name may differ from the first install
# clients cannot reach each other: someone who learnt the Wi-Fi password cannot talk to the tablet or a relay
grep -q '^ap_isolate=1$' "$HOSTAPD" || echo ap_isolate=1 >> "$HOSTAPD"

printf '%s\n' "[Match]" "Name=$WIFI" "[Link]" "RequiredForOnline=no" "[Network]" "Address=$HOTSPOT_IP/24" \
  "DHCPServer=yes" "IPMasquerade=ipv4" "[DHCPServer]" "PoolOffset=100" "PoolSize=100" "DNS=1.1.1.1 8.8.8.8" \
  > /etc/systemd/network/20-hotspot.network

# forwarding: the tablet reaches the internet only, never the client's or the devices' networks
cat > /etc/spbe-hotspot.nft <<NFT
table inet hotspot
delete table inet hotspot
table inet hotspot {
	chain forward {
		type filter hook forward priority filter; policy accept;
		ip saddr $HOTSPOT_NET ip daddr { 10.0.0.0/8, 100.64.0.0/10, 169.254.0.0/16, 172.16.0.0/12, 192.168.0.0/16 } drop
		ip daddr $HOTSPOT_NET ip saddr != $HOTSPOT_NET ct state != { established, related } drop
	}
}
NFT
printf '%s\n' "[Unit]" "Description=Firewall hotspot tablet" "Before=network-pre.target" "Wants=network-pre.target" \
  "[Service]" "Type=oneshot" "ExecStart=/usr/sbin/nft -f /etc/spbe-hotspot.nft" "RemainAfterExit=yes" \
  "[Install]" "WantedBy=multi-user.target" > /etc/systemd/system/spbe-hotspot-fw.service

systemctl daemon-reload
systemctl unmask hostapd >/dev/null 2>&1 || true  # Ubuntu ships it masked
systemctl enable spbe-hotspot-fw hostapd >/dev/null 2>&1
systemctl restart spbe-hotspot-fw hostapd
networkctl reload
networkctl reconfigure "$WIFI"
for _ in $(seq 1 15); do ip -o -4 addr show dev "$WIFI" | grep " $HOTSPOT_IP/" >/dev/null && break; sleep 1; done
if ! ip -o -4 addr show dev "$WIFI" | grep " $HOTSPOT_IP/" >/dev/null; then
  # a card that cannot be an access point: undo, so the firewall and the certificate do not count on a hotspot
  systemctl disable --now hostapd spbe-hotspot-fw >/dev/null 2>&1 || true
  nft delete table inet hotspot 2>/dev/null || true
  rm -f /etc/systemd/network/20-hotspot.network
  networkctl reload
  echo "PERINGATAN: hotspot tidak jalan di $WIFI (journalctl -u hostapd), dilewati: tablet lewat LAN klien." >&2
  exit 0
fi
SSID="$(sed -n 's/^ssid=//p' "$HOSTAPD")"
echo "Hotspot $SSID di $WIFI ($HOTSPOT_IP)."
if [ -n "$BARU" ]; then
  echo "  Sandi Wi-Fi tablet: $SANDI  (catat; nanti: sudo grep wpa_passphrase $HOSTAPD)"
fi
