#!/usr/bin/env bash
# Builds the PC SPBE install bundle (T-53): this repo's HEAD, agen-lokasi's origin/main, the ONNX models and pasang.sh
# on top, with SHA256SUMS and a version stamp. Run on a build machine (Mac or Linux) that has
# edge/models/minifasnet_fused.onnx (make models); the other models are downloaded or checked by tools/models.py.
#   deploy/pc-spbe/bundle.sh <agen-lokasi checkout> <out.run | out.tar.gz>
# A .run output is one self-unpacking file (`sudo bash pasang-pc-spbe.run`); a .tar.gz the plain archive.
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
NAMA="pasang-pc-spbe-$VERSI_SG"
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
    # One file, one command on the PC (`sudo bash <file>.run`): a shell header that unpacks the tar.gz appended after
    # the __PAKET__ line and runs pasang.sh with the caller's terminal (Abel 2026-12-14)
    cat > "$KELUAR" <<'KEPALA'
#!/usr/bin/env bash
# PC SPBE installer (one file). Run: sudo bash <this file>
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Jalankan dengan sudo: sudo bash $0" >&2; exit 1; }
DIR="$(mktemp -d /var/tmp/pasang-pc-spbe.XXXXXX)"
BARIS="$(awk '/^__PAKET__$/ { print NR + 1; exit }' "$0")"
tail -n +"$BARIS" "$0" | tar -xz -C "$DIR"
cd "$DIR"/pasang-pc-spbe-*/
exec ./pasang.sh "$@"
__PAKET__
KEPALA
    cat "$KERJA/paket.tar.gz" >> "$KELUAR"
    ;;
  *) mv "$KERJA/paket.tar.gz" "$KELUAR" ;;
esac
echo "Bundel: $KELUAR ($NAMA, agen-lokasi $VERSI_AGEN)"
"${SHA[@]}" "$KELUAR"
