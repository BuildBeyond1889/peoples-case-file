#!/usr/bin/env bash
# The month's unchanged national downloads, kept in a public release (see national.yml).
#   raw_archive.sh TAG NAT CACHE
# Only the sources in national.PUBLISHED_RAW: files that list people are never in it, whatever meta.json says about them.
# A file over GitHub's 2 GB limit goes up in parts (put together with: cat NAME.part-* > NAME). SHA256SUMS.txt goes up last:
# a release without it was cut short, and the next run puts up the whole set again.
set -euo pipefail
TAG=$1 NAT=$2 CACHE=$3 HERE=$(cd "$(dirname "$0")" && pwd) PART=${PART:-1900M}
if gh release view "$TAG" --json assets --jq '.assets[].name' 2>/dev/null | tr -d '\r' | grep -qx SHA256SUMS.txt; then echo "raw archive $TAG is complete"; exit 0; fi
# GitHub sometimes answers an upload with a server error, so each one gets four tries.
up() { local i; for i in 1 2 3 4; do gh release upload "$TAG" "$@" --clobber && return 0; [ "$i" = 4 ] || sleep $((i * ${WAIT:-20})); done; return 1; }
OUT=$(mktemp -d)
python "$HERE/raw_archive.py" "$NAT" "$CACHE" "$OUT"
gh release view "$TAG" >/dev/null 2>&1 || gh release create "$TAG" --title "National raw files $TAG" --notes "Unchanged national downloads used by the national layer this month. SHA256SUMS.txt covers every file here; national-raw-manifest.json has every source, with the SHA-256 of files that are not published because they name people or give contact details. A file too big for one upload is in parts: cat NAME.part-* > NAME."
while IFS= read -r f; do
  f=${f%$'\r'}
  (cd "$CACHE" && sha256sum "$f") >> "$OUT/SHA256SUMS.txt"
  if [ "$(stat -c %s "$CACHE/$f")" -gt "$(numfmt --from=iec "$PART")" ]; then
    split -b "$PART" -d "$CACHE/$f" "$OUT/$f.part-"
    (cd "$OUT" && sha256sum "$f".part-*) >> "$OUT/SHA256SUMS.txt"
    up "$OUT/$f".part-*
    rm -f "$OUT/$f".part-*
  else
    up "$CACHE/$f"
  fi
  echo "archived $f"
done < "$OUT/files.txt"
up "$OUT/national-raw-manifest.json"
up "$OUT/SHA256SUMS.txt"
