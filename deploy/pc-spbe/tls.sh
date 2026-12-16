#!/usr/bin/env bash
# The PC SPBE's own CA and a server certificate for its LAN addresses, so the tablet opens the gate over HTTPS (camera).
set -euo pipefail

DIR="${TLS_DIR:-/etc/spbe-gate/tls}"
GRUP="${TLS_GROUP:-spbegate}"
# the addresses the tablet may use; TLS_IPS overrides them (tests, a Mac has no hostname -I)
IPS="${TLS_IPS:-$(hostname -I 2>/dev/null || true) 127.0.0.1}"
# the hotspot's address always, even when the Wi-Fi comes up after this runs at boot: the tablet uses only it
[ -n "${TLS_IPS:-}" ] || [ ! -f /etc/systemd/network/20-hotspot.network ] || IPS="10.42.0.1 $IPS"
NAMA="$(hostname -s 2>/dev/null || hostname)"
HARI_LEAF=825
SISA_MIN=$(( 60 * 86400 ))  # renew a leaf with fewer than 60 days left

install -d -m 0750 "$DIR"
chgrp "$GRUP" "$DIR" 2>/dev/null || true
KERJA="$(mktemp -d)"
trap 'rm -rf "$KERJA"' EXIT
# an own config, not the system one: Android installs only a certificate marked CA
printf '[req]\ndistinguished_name=dn\nx509_extensions=ca\n[dn]\n[ca]\nbasicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n' \
  > "$KERJA/ca.cnf"
if [ ! -f "$DIR/ca.key" ] || [ ! -f "$DIR/ca.crt" ]; then  # kept for good: the tablet trusts it once
  openssl req -x509 -config "$KERJA/ca.cnf" -newkey rsa:2048 -nodes -sha256 -days 3650 \
    -subj "/CN=SPBE Gate CA $NAMA" -keyout "$DIR/ca.key" -out "$DIR/ca.crt" 2>/dev/null
  chmod 0600 "$DIR/ca.key"
  chmod 0644 "$DIR/ca.crt"
fi

SAN="DNS:localhost,DNS:$NAMA,DNS:$NAMA.local"
for ip in $IPS; do
  [[ "$ip" =~ ^[0-9.]+$|^[0-9a-fA-F:]+$ ]] && [[ ",$SAN," != *",IP:$ip,"* ]] && SAN="$SAN,IP:$ip"
done
if [ -f "$DIR/server.crt" ] && [ "$(cat "$DIR/san" 2>/dev/null)" = "$SAN" ] \
  && openssl x509 -checkend "$SISA_MIN" -noout -in "$DIR/server.crt" >/dev/null; then
  exit 0  # same addresses, not expiring: nothing to do
fi

printf 'subjectAltName=%s\nbasicConstraints=CA:FALSE\nkeyUsage=digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\n' \
  "$SAN" > "$KERJA/ext"
openssl req -config "$KERJA/ca.cnf" -newkey rsa:2048 -nodes -sha256 -subj "/CN=$NAMA" -keyout "$KERJA/server.key" -out "$KERJA/server.csr" 2>/dev/null
openssl x509 -req -sha256 -days "$HARI_LEAF" -in "$KERJA/server.csr" -CA "$DIR/ca.crt" -CAkey "$DIR/ca.key" \
  -CAcreateserial -CAserial "$KERJA/ca.srl" -extfile "$KERJA/ext" -out "$KERJA/server.crt" 2>/dev/null
install -m 0640 "$KERJA/server.key" "$DIR/server.key"
chgrp "$GRUP" "$DIR/server.key" 2>/dev/null || true
install -m 0644 "$KERJA/server.crt" "$DIR/server.crt"
printf '%s' "$SAN" > "$DIR/san"
echo "Sertifikat HTTPS dibuat untuk: $SAN"
