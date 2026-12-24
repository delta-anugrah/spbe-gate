#!/usr/bin/env bash
# Runs the agen-lokasi activation command again after an empty or refused code or a lost connection (T-55); install.sh calls it on a terminal only
set -uo pipefail

[ $# -gt 0 ] || { echo "Penggunaan: $0 <perintah aktivasi...>" >&2; exit 2; }
COBA_MAKS=5
GALAT="$(mktemp)"
trap 'rm -f "$GALAT"' EXIT
salah=0
while :; do
  "$@" 2> "$GALAT" && exit 0
  pesan="$(cat "$GALAT")"
  # the texts are agen-lokasi aktivasi.py KOSONG, PESAN[403] and the status 0 message
  case "$pesan" in
    *"kosong atau terlalu panjang"*)
      echo "Kode aktivasi belum diketik. Ketik kode dari halaman Lokasi di BPT Auto, lalu tekan Enter." >&2 ;;
    *"tidak sah atau sudah tidak berlaku"*)
      salah=$((salah + 1))
      if [ "$salah" -ge "$COBA_MAKS" ]; then printf '%s\n' "$pesan" >&2; exit 1; fi
      echo "Kode aktivasi ditolak server (percobaan $salah dari $COBA_MAKS). Periksa kodenya, lalu ketik lagi." >&2 ;;
    *"Tidak dapat terhubung ke server"*)
      printf '%s\n' "$pesan" >&2
      echo "Server tidak dapat dihubungi. Periksa koneksi internet PC ini." >&2
      read -r -p "Coba lagi? [Y/n] " jawab || exit 1
      case "$jawab" in [nN]*) exit 1 ;; esac ;;
    *) printf '%s\n' "$pesan" >&2; exit 1 ;;
  esac
done
