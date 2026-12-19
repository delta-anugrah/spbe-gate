#!/usr/bin/env bash
# Builds the PC SPBE install bundle (T-53, usage and contents: deploy/pc-spbe/README.md).
set -euo pipefail

[ $# -eq 2 ] || { echo "Penggunaan: $0 <checkout agen-lokasi> <keluaran.run|keluaran.tar.gz>" >&2; exit 2; }
AGEN_REPO="$1"
KELUAR="$2"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

git -C "$AGEN_REPO" rev-parse --verify -q origin/main >/dev/null || { echo "Bukan checkout agen-lokasi dengan origin/main: $AGEN_REPO" >&2; exit 1; }
[ -f "$REPO/edge/models/minifasnet_fused.onnx" ] || { echo "edge/models/minifasnet_fused.onnx tidak ada: buat dulu (make models)." >&2; exit 1; }
if [ -n "$(git -C "$REPO" status --porcelain -- deploy edge/spbe_edge apps packages)" ]; then
  echo "Peringatan: ada perubahan yang belum di-commit; bundel memakai HEAD ($(git -C "$REPO" rev-parse --short HEAD))." >&2
fi
python3 "$REPO/tools/models.py" >/dev/null

VERSI_SG="$(git -C "$REPO" describe --tags --always)"
VERSI_AGEN="$(git -C "$AGEN_REPO" rev-parse --short origin/main)"
NAMA="setup-pc-spbe-$VERSI_SG"
# a release: HEAD is exactly a vX.Y.Z tag and the output a .tar.gz; it gets manifest.json (contract kontrak-pembaruan-v1 section 1)
RILIS=""
TAG="$(git -C "$REPO" describe --tags --exact-match HEAD 2>/dev/null || true)"
if [[ "$KELUAR" == *.tar.gz ]] && [[ "$TAG" =~ ^v(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})$ ]]; then
  RILIS="${TAG#v}"
  NAMA="setup-pc-spbe-$RILIS"
  [ "$(basename "$KELUAR")" = "$NAMA.tar.gz" ] || { echo "Bundel rilis harus bernama $NAMA.tar.gz." >&2; exit 1; }
  git -C "$REPO" merge-base --is-ancestor HEAD origin/dev || { echo "Tag $TAG bukan bagian dari origin/dev: tidak ada manifest rilis." >&2; exit 1; }
  AGEN_TAG="$(git -C "$AGEN_REPO" describe --tags --exact-match origin/main 2>/dev/null || true)"
  [[ "$AGEN_TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "agen-lokasi origin/main belum punya tag vX.Y.Z: rilis butuh versi agen." >&2; exit 1; }
fi
KERJA="$(mktemp -d)"
trap 'rm -rf "$KERJA"' EXIT
B="$KERJA/$NAMA"
mkdir -p "$B/spbe-gate/edge" "$B/agen-lokasi"

git -C "$REPO" archive HEAD | tar -x -C "$B/spbe-gate"
git -C "$AGEN_REPO" archive origin/main | tar -x -C "$B/agen-lokasi"
# COPYFILE_DISABLE: no `._*` metadata files from a Mac (one beside a model broke onnxruntime)
COPYFILE_DISABLE=1 tar -C "$REPO/edge" --exclude='._*' --exclude='*.part' -cf - models | tar -C "$B/spbe-gate/edge" -xf -
printf '%s\n' "$VERSI_SG" > "$B/spbe-gate/.versi"
cp "$B/spbe-gate/deploy/pc-spbe/pasang.sh" "$B/pasang.sh"
printf 'spbe_gate=%s\nagen_lokasi=%s\ndibuat=%s\n' "$VERSI_SG" "$VERSI_AGEN" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$B/VERSI"

SHA=(sha256sum)
command -v sha256sum >/dev/null || SHA=(shasum -a 256)
(cd "$B" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 "${SHA[@]}" > "$KERJA/SHA256SUMS")
mv "$KERJA/SHA256SUMS" "$B/SHA256SUMS"

COPYFILE_DISABLE=1 tar --no-xattrs -C "$KERJA" -czf "$KERJA/paket.tar.gz" "$NAMA"
case "$KELUAR" in
  *.run)
    # self-unpacking: the header unpacks the tar.gz after __PAKET__ and runs pasang.sh on the caller terminal
    cat > "$KELUAR" <<'KEPALA'
#!/usr/bin/env bash
# PC SPBE installer (one file). Run: sudo bash <this file>
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Jalankan dengan sudo: sudo bash $0" >&2; exit 1; }
DIR="$(mktemp -d /var/tmp/setup-pc-spbe.XXXXXX)"
BARIS="$(awk '/^__PAKET__$/ { print NR + 1; exit }' "$0")"
tail -n +"$BARIS" "$0" | tar -xz -C "$DIR"
cd "$DIR"/setup-pc-spbe-*/
exec ./pasang.sh "$@"
__PAKET__
KEPALA
    cat "$KERJA/paket.tar.gz" >> "$KELUAR"
    ;;
  *) mv "$KERJA/paket.tar.gz" "$KELUAR" ;;
esac
echo "Bundel: $KELUAR ($NAMA, agen-lokasi $VERSI_AGEN)"
"${SHA[@]}" "$KELUAR"
if [ -n "$RILIS" ]; then
  MANIFEST="$(dirname "$KELUAR")/manifest.json"
  PY=(uv run --no-project --python 3.12 python)  # manifest.py needs 3.11+ (macOS python3 is 3.9)
  "${PY[@]}" "$REPO/tools/manifest.py" buat "$KELUAR" "$RILIS" "$(git -C "$REPO" rev-parse HEAD)" dev \
    "$("${PY[@]}" "$REPO/tools/manifest.py" db-head "$REPO/edge/migrations/versions")" "${AGEN_TAG#v}" > "$MANIFEST"
  "${PY[@]}" "$REPO/tools/manifest.py" periksa "$MANIFEST" "$KELUAR"
  echo "Manifest: $MANIFEST (belum ditandatangani: tools/tanda.py sign)"
fi
