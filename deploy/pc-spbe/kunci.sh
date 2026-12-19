#!/usr/bin/env bash
# Locks a PC SPBE down (firewall, SSH, GRUB, power keys); run by install.sh, rerun-safe (README "Locked down").
set -euo pipefail

[ "$(id -u)" = 0 ] || { echo "Jalankan sebagai root: sudo bash $0" >&2; exit 1; }
HOTSPOT_NET=10.42.0.0/24  # the tablet's own Wi-Fi on the PC (jaringan.sh)
langkah() { echo "==> $*"; }

# ---------- firewall: the tablet's two ports, the ESP32 bridge, inbox and loop door (8037, 8038, 8039, hotspot only), SSH; nothing else comes in ----------
langkah "Firewall"
command -v ufw >/dev/null || apt-get install -y -qq ufw >/dev/null
# rules by address; strict rp_filter drops a faked hotspot address from the LAN (`*`: Ubuntu sets each card to 2)
printf 'net.ipv4.conf.all.rp_filter = 1\nnet.ipv4.conf.default.rp_filter = 1\nnet.ipv4.conf.*.rp_filter = 1\n' \
  > /etc/sysctl.d/60-spbe-gate.conf
systemctl restart systemd-sysctl
PORT_SSH="$(sshd -T 2>/dev/null | awk '$1 == "port" {print $2}' || true)"
for p in ${PORT_SSH:-22}; do
  ufw limit "$p/tcp" comment "SSH" >/dev/null
done
if [ -f /etc/systemd/network/20-hotspot.network ]; then
  # the tablet is on the hotspot: only it reaches the gate; DHCP for it, its internet through the PC (NAT)
  ufw allow from "$HOTSPOT_NET" to any port 8443 proto tcp comment "gate https" >/dev/null
  ufw allow from "$HOTSPOT_NET" to any port 8009 proto tcp comment "gate CA" >/dev/null
  # the ESP32 bridge: nothing listens until a Developer opens it on Perangkat > Palang (edge esp32_bridge.py)
  ufw allow from "$HOTSPOT_NET" to any port 8037 proto tcp comment "esp32 dev bridge" >/dev/null
  # the ESP32 inbox: what the board sends the PC, listening only while a Developer opened it (esp32_traffic.py)
  ufw allow from "$HOTSPOT_NET" to any port 8038 proto tcp comment "esp32 inbox" >/dev/null
  # the ESP32's loop pushes (edge esp32_loop.py), checked by its own X-Key; listening while a board has loops
  ufw allow from "$HOTSPOT_NET" to any port 8039 proto tcp comment "esp32 loop" >/dev/null
  # a client asking for an address has none yet (0.0.0.0); only the hotspot runs a DHCP server
  ufw allow proto udp from any port 68 to any port 67 comment "hotspot DHCP" >/dev/null
  ufw allow from "$HOTSPOT_NET" to any port 53 comment "hotspot DNS" >/dev/null  # the PC's resolver (jaringan.sh)
  ufw route allow from "$HOTSPOT_NET" comment "hotspot internet" >/dev/null
  # an earlier run without the hotspot opened them to every network
  ufw delete allow 8443/tcp >/dev/null 2>&1 || true
  ufw delete allow 8009/tcp >/dev/null 2>&1 || true
  ASAL="hotspot $HOTSPOT_NET, plus 8037 (jembatan ESP32), 8038 (kotak masuk ESP32) dan 8039 (loop ESP32)"
else
  # no hotspot: the tablet joins the SPBE's LAN
  ufw allow 8443/tcp comment "gate https" >/dev/null
  ufw allow 8009/tcp comment "gate CA" >/dev/null
  ufw delete allow from "$HOTSPOT_NET" to any port 8037 proto tcp >/dev/null 2>&1 || true  # a hotspot taken away
  ufw delete allow from "$HOTSPOT_NET" to any port 8038 proto tcp >/dev/null 2>&1 || true
  ufw delete allow from "$HOTSPOT_NET" to any port 8039 proto tcp >/dev/null 2>&1 || true
  ASAL="semua jaringan"
fi
ufw default deny incoming >/dev/null
ufw default allow outgoing >/dev/null
ufw --force enable >/dev/null
echo "Firewall aktif: masuk ditutup kecuali SSH (port ${PORT_SSH:-22}) dan gate 8443/8009 dari $ASAL."

# ---------- SSH: no root; no password once a key is there (else the team would be locked out) ----------
langkah "SSH"
SSHD=/etc/ssh/sshd_config.d/10-spbe-gate.conf  # 10-: sshd takes the first value, before 50-cloud-init.conf
# the team's keys (ssh-tim.pub, public keys only) go to the installing user, so no ssh-copy-id step
TIM="$(dirname "${BASH_SOURCE[0]}")/ssh-tim.pub"
if [ -n "${SUDO_USER:-}" ] && [ -f "$TIM" ]; then
  RUMAH="$(getent passwd "$SUDO_USER" | cut -d: -f6)"
  install -d -m 0700 -o "$SUDO_USER" -g "$(id -gn "$SUDO_USER")" "$RUMAH/.ssh"
  touch "$RUMAH/.ssh/authorized_keys"
  while IFS= read -r k; do
    case "$k" in ssh-*|ecdsa-*|sk-*) grep -qxF -- "$k" "$RUMAH/.ssh/authorized_keys" || printf '%s\n' "$k" >> "$RUMAH/.ssh/authorized_keys" ;; esac
  done < "$TIM"
  chown "$SUDO_USER:$(id -gn "$SUDO_USER")" "$RUMAH/.ssh/authorized_keys"
  chmod 0600 "$RUMAH/.ssh/authorized_keys"
fi
# only the installing user's own key counts: another user's key would lock this one out
KEY_SSH=(/home/*/.ssh/authorized_keys)
if [ -n "${SUDO_USER:-}" ]; then KEY_SSH=("$(getent passwd "$SUDO_USER" | cut -d: -f6)/.ssh/authorized_keys"); fi
if grep -qsE '^(ssh-|ecdsa-|sk-)' "${KEY_SSH[@]}"; then
  printf 'PermitRootLogin no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n' > "$SSHD.baru"
  PESAN_SSH="SSH hanya dengan key, root ditolak."
else
  printf 'PermitRootLogin no\n' > "$SSHD.baru"
  PESAN_SSH="PERINGATAN: belum ada key SSH, jadi login sandi tetap boleh. Jalankan installer lewat sudo (key tim dari ssh-tim.pub)."
fi
mv "$SSHD.baru" "$SSHD"
chmod 0644 "$SSHD"
if sshd -t; then
  systemctl try-reload-or-restart ssh >/dev/null 2>&1 || true
  echo "$PESAN_SSH"
else
  rm -f "$SSHD"
  echo "PERINGATAN: config SSH ditolak sshd -t, dibatalkan (SSH seperti semula)." >&2
fi

# ---------- power button and Ctrl+Alt+Del: no shutdown by a passer-by (a long press still cuts power) ----------
langkah "Tombol power dan Ctrl+Alt+Del"
install -d -m 0755 /etc/systemd/logind.conf.d /etc/systemd/system.conf.d
printf '[Login]\nHandlePowerKey=ignore\nHandleRebootKey=ignore\n' > /etc/systemd/logind.conf.d/spbe-gate.conf
printf '[Manager]\nCtrlAltDelBurstAction=none\n' > /etc/systemd/system.conf.d/spbe-gate.conf
systemctl mask ctrl-alt-del.target >/dev/null 2>&1
systemctl daemon-reexec
systemctl try-restart systemd-logind
echo "Tombol power dan Ctrl+Alt+Del tidak mematikan PC."

# ---------- GRUB: boots by itself, but its menu cannot be edited (init=/bin/bash) and has no recovery shell ----------
langkah "Menu boot (GRUB)"
GRUB_SANDI=/etc/grub.d/01_spbe-gate
LINUX=/etc/grub.d/10_linux
KELAS='CLASS="--class gnu-linux --class gnu --class os'
if ! command -v update-grub >/dev/null || [ ! -f "$LINUX" ]; then
  echo "PERINGATAN: GRUB tidak ada di PC ini, dilewati." >&2
elif [ -f "$GRUB_SANDI" ]; then
  echo "Sandi GRUB sudah dipasang, tidak diubah."
elif [ ! -t 0 ]; then
  echo "PERINGATAN: sandi GRUB belum dipasang; jalankan installer ini di terminal untuk mengetiknya." >&2
elif ! grep -q "^$KELAS\"\$" "$LINUX" && ! grep -q "^$KELAS --unrestricted\"\$" "$LINUX"; then
  echo "PERINGATAN: $LINUX tidak seperti biasa, sandi GRUB tidak dipasang (PC bisa tidak menyala sendiri)." >&2
else
  echo "Sandi GRUB: hanya untuk mengubah menu boot. Simpan di kantor, jangan di PC."
  while :; do
    read -r -s -p "Sandi GRUB (min. 12 karakter): " S1; echo
    read -r -s -p "Ulangi sandi GRUB: " S2; echo
    [ "$S1" = "$S2" ] && [ "${#S1}" -ge 12 ] && break
    echo "Tidak sama atau kurang dari 12 karakter. Ulangi."
  done
  HASH="$(printf '%s\n%s\n' "$S1" "$S2" | grub-mkpasswd-pbkdf2 | awk '/grub\.pbkdf2/ {print $NF}')"
  unset S1 S2
  [ -n "$HASH" ] || { echo "grub-mkpasswd-pbkdf2 gagal." >&2; exit 1; }
  # every normal entry boots without the password; editing an entry, the console and other entries need it
  sed -i "s/^$KELAS\"\$/$KELAS --unrestricted\"/" "$LINUX"
  # fails open: if an upgrade puts back 10_linux without --unrestricted, no password rather than a PC stuck at boot
  printf '#!/bin/sh\ngrep -q -- --unrestricted %s || exit 0\ncat <<EOF\nset superusers="spbe"\npassword_pbkdf2 spbe %s\nEOF\n' "$LINUX" "$HASH" > "$GRUB_SANDI"
  chmod 0700 "$GRUB_SANDI"
  install -d -m 0755 /etc/default/grub.d
  printf 'GRUB_DISABLE_RECOVERY="true"\n' > /etc/default/grub.d/90-spbe-gate.cfg
  update-grub >/dev/null 2>&1
  # a Linux entry that asks for the password would stop the PC at boot: put everything back
  if grep -E "^\s*menuentry .*gnu-linux" /boot/grub/grub.cfg | grep -qv -- --unrestricted; then
    rm -f "$GRUB_SANDI" /etc/default/grub.d/90-spbe-gate.cfg
    sed -i "s/^$KELAS --unrestricted\"\$/$KELAS\"/" "$LINUX"
    update-grub >/dev/null 2>&1
    echo "PERINGATAN: entri boot masih butuh sandi, sandi GRUB dibatalkan." >&2
  else
    echo "Sandi GRUB terpasang; menu recovery dihapus."
  fi
fi
if [ -f "$GRUB_SANDI" ]; then
  # after every apt run: an upgrade that restored 10_linux gets --unrestricted back, so the password returns
  cat > /usr/local/sbin/spbe-grub-pulih <<'PULIH'
#!/bin/sh
L=/etc/grub.d/10_linux
[ -f /etc/grub.d/01_spbe-gate ] || exit 0
grep -q -- --unrestricted "$L" && exit 0
sed -i 's/^\(CLASS="--class gnu-linux --class gnu --class os\)"$/\1 --unrestricted"/' "$L"
grep -q -- --unrestricted "$L" && update-grub >/dev/null 2>&1
exit 0
PULIH
  chmod 0755 /usr/local/sbin/spbe-grub-pulih
  printf 'DPkg::Post-Invoke { "/usr/local/sbin/spbe-grub-pulih || true"; };\n' > /etc/apt/apt.conf.d/99spbe-grub
fi
