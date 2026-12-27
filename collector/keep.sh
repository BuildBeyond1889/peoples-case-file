#!/usr/bin/env bash
# The last good copy of each section, kept between runs in one folder (see national.yml).
#   keep.sh restore KEEP CACHE STARTERS   KEEP -> CACHE, then STARTERS (data/lastgood) for whatever is still missing
#   keep.sh save KEEP CACHE               CACHE -> KEEP
# Only finished builds are kept: *_build.json.gz, frs_owners.json.gz, labor/*.json.gz and wells/*_sums.json.gz. Never raw files.
set -euo pipefail
copy() {  # copy FROM TO: finished builds only, dates kept
  [ -d "$1" ] || return 0
  mkdir -p "$2"
  (cd "$1" && find . -maxdepth 2 -type f \( -path './*_build.json.gz' -o -path './frs_owners.json.gz' -o -path './labor/*.json.gz' -o -path './wells/*_sums.json.gz' \) -print) | while IFS= read -r f; do
    if [ "${3:-}" = missing ] && [ -e "$2/$f" ]; then continue; fi
    mkdir -p "$2/$(dirname "$f")"; cp -p "$1/$f" "$2/$f"; echo "$f"
  done
}
case "$1" in
  restore) copy "$2" "$3"; copy "$4" "$3" missing ;;
  save) copy "$3" "$2" ;;
  *) echo "keep.sh restore|save" >&2; exit 2 ;;
esac
