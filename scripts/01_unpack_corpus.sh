#!/usr/bin/env bash
# 01_unpack_corpus.sh — unzip/7z-extract all accumulated raw archives into corpus/ tree
# organized by source bucket. Non-destructive to raw/.
set -u

WB=/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph
CORPUS=$WB/corpus
LOG=$WB/logs/unpack.log
mkdir -p $CORPUS $WB/logs

log() { echo "[$(date -Is)] $*" | tee -a "$LOG"; }

unpack_zip() {
  local zip_path="$1" out_dir="$2"
  [[ -f "$zip_path" ]] || { log "skip missing: $zip_path"; return; }
  mkdir -p "$out_dir"
  if [[ -f "$out_dir/.unpacked" ]]; then
    log "already unpacked: $zip_path"
    return
  fi
  log "unzip $zip_path -> $out_dir"
  unzip -q -o "$zip_path" -d "$out_dir" && date -Is > "$out_dir/.unpacked"
}

unpack_7z() {
  local seven_path="$1" out_dir="$2"
  [[ -f "$seven_path" ]] || { log "skip missing: $seven_path"; return; }
  mkdir -p "$out_dir"
  if [[ -f "$out_dir/.unpacked" ]]; then return; fi
  log "7z $seven_path -> $out_dir"
  7z x -o"$out_dir" "$seven_path" -y >> "$LOG" 2>&1 && date -Is > "$out_dir/.unpacked"
}

log "=== UNPACK START ==="

# DOJ DS1-12 zips
for N in 1 2 3 4 5 6 7 8 9-deleted 9-incomplete 10 11 12; do
  for zip in $WB/raw/doj/ds$N/*.zip $WB/raw/doj/ds$N-*/*.zip; do
    [[ -f "$zip" ]] || continue
    unpack_zip "$zip" "$CORPUS/doj/ds$N"
  done
done

# epstein-pdf zip (13.8GB Nov 2025 dump)
for zip in $WB/raw/doj/epstein-pdf-nov2025/*.zip; do
  [[ -f "$zip" ]] || continue
  unpack_zip "$zip" "$CORPUS/doj/epstein-pdf-nov2025"
done

# House Oversight Dropbox zips
for d in $WB/raw/house-oversight/*; do
  [[ -d "$d" ]] || continue
  for zip in "$d"/*.zip; do
    [[ -f "$zip" ]] || continue
    unpack_zip "$zip" "$CORPUS/house-oversight/$(basename "$d")"
  done
done

# Florida FOIA 7z inside torrent
for s7 in "$WB/raw/ddosecrets/Epstein files 2026-02-11/Jeffrey Epstein/Florida FOIA releases.7z" \
          "$WB/raw/ddosecrets/Epstein files 2026-02-11/Jeffrey Epstein/Customs and Border Protection (CBP).7z"; do
  if [[ -f "$s7" ]]; then
    name=$(basename "$s7" | sed 's/\.7z$//; s/ /_/g')
    unpack_7z "$s7" "$CORPUS/ddosecrets/$name"
  fi
done

# bulk-7z if fetched
for s7 in $WB/raw/doj/bulk-7z/*.7z; do
  [[ -f "$s7" ]] || continue
  unpack_7z "$s7" "$CORPUS/doj/bulk-7z"
done

# efta_niema 546GB zip
for zip in $WB/raw/efta-niema-546gb/*.zip; do
  [[ -f "$zip" ]] || continue
  unpack_zip "$zip" "$CORPUS/efta-niema"
done

log "=== UNPACK DONE ==="
du -sh $CORPUS/* 2>/dev/null >> "$LOG"
