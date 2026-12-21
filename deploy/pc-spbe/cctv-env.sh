# shellcheck shell=bash
# Sourced by install.sh (first install and --perbarui-pasang): the edge's gate CCTV photo settings in edge.env.
# Needs ETC, DATA, SEMENTARA and SUMBER; CCTV_ETC (default /etc/spbe-cctv) is cctv.sh's folder. Tested by
# edge/tests/test_cctv_env.py.

cctv_url() {  # MediaMTX's kamera_url exactly (cctv.sh's IP, code and KAMERA_PATH); CCTV not set up: empty
  local dir="${CCTV_ETC:-/etc/spbe-cctv}" ip kode jalur
  ip="$(sed -n 's/^KAMERA_IP=//p' "$dir/setelan" 2>/dev/null | tail -n 1 || true)"
  kode="$(cat "$dir/kamera-kode" 2>/dev/null || true)"
  jalur="$(sed -n 's/^KAMERA_PATH=\([^ ]*\).*/\1/p' "$SUMBER/deploy/pc-spbe/cctv.sh")"  # one source: cctv.sh
  if [ -n "$ip" ] && [ -n "$kode" ] && [ -n "$jalur" ]; then printf 'rtsp://admin:%s@%s:554/%s' "$kode" "$ip" "$jalur"; fi
}

cctv_env_berubah() {  # edge.env's SPBE_CCTV__* lines rewritten, every other line kept, 0600 root; status 0 only when it changed
  local env="$ETC/edge.env" baru="$SEMENTARA/edge.env.cctv" url
  [ -f "$env" ] || return 1
  url="$(cctv_url)"
  {
    grep -v '^SPBE_CCTV__' "$env" || true
    printf 'SPBE_CCTV__FOTO_DIR=%s\n' "$DATA/data/foto-gate"
    if [ -n "$url" ]; then printf 'SPBE_CCTV__URL=%s\n' "$url"; fi
  } > "$baru"
  if cmp -s "$baru" "$env"; then return 1; fi
  install -m 0600 -o root -g root "$baru" "$env"
}
