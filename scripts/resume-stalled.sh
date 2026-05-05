#!/usr/bin/env bash
# resume-stalled.sh — resume only the downloads that are actually stalled.
# Leaves completed sources (ddosecrets 239GB, barak, documentcloud, etc) alone.
set -u

WB=/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph
UA='Mozilla/5.0 (X11; Linux x86_64; rv:120.0) Gecko/20100101 Firefox/120.0'
LOG=$WB/logs/resume-$(date +%Y%m%d_%H%M%S).log
mkdir -p "$WB/logs"

log() { echo "[$(date -Is)] $*" | tee -a "$LOG"; }

log "=== resume-stalled.sh start ==="

# ========= 1. DOJ bulk-7z torrent (175 GiB, ~15 GiB done) =========
# Resume via its .torrent metadata file, landing in same dir so aria2 picks up existing data.
log "--- bulk-7z torrent resume ---"
(
  cd "$WB/raw/doj/bulk-7z" || exit 1
  aria2c --enable-dht=true --enable-peer-exchange=true --bt-enable-lpd=true \
    --seed-time=0 --max-connection-per-server=8 --max-upload-limit=1M \
    --continue=true --auto-file-renaming=false \
    --bt-tracker="udp://tracker.opentrackr.org:1337/announce,udp://exodus.desync.com:6969/announce,udp://tracker.openbittorrent.com:6969/announce" \
    --log-level=error --console-log-level=error \
    --log="$WB/logs/resume-bulk-7z.log" \
    "EpStein Dataset 1-12 Bulk PDF Only.7z.torrent" >> "$LOG" 2>&1
) &
BULK_PID=$!
log "bulk-7z resume PID=$BULK_PID"

# ========= 2. DS9 incomplete zip (~100 GiB still to go) =========
log "--- ds9-incomplete HTTP resume ---"
aria2c -x 16 -s 16 --user-agent="$UA" --continue=true --auto-file-renaming=false \
  --dir="$WB/raw/doj/ds9-incomplete" \
  --log-level=error --console-log-level=error \
  --log="$WB/logs/resume-ds9.log" \
  "https://archive.org/download/data-set-8_20251228/DataSet%2009%20-%20Incomplete.zip" >> "$LOG" 2>&1 &
DS9_PID=$!
log "ds9 resume PID=$DS9_PID"

# ========= 3. DS8 alt (DataSet 8.zip partial 10.7GB) =========
log "--- ds8-202601-alt resume ---"
aria2c -x 8 -s 8 --user-agent="$UA" --continue=true --auto-file-renaming=false \
  --dir="$WB/raw/doj/ds8-202601-alt" \
  --log-level=error --console-log-level=error \
  --log="$WB/logs/resume-ds8-alt.log" \
  "https://archive.org/download/data-set-8_20251228/DataSet%2008.zip" >> "$LOG" 2>&1 &
DS8_PID=$!
log "ds8-alt resume PID=$DS8_PID"

# ========= 4. FBI Vault parts 01-21 (Part 22 already has) =========
log "--- FBI Vault parts 01-21 ---"
for N in 01 02 03 04 05 06 07 08 09 10 11 12 13 14 15 16 17 18 19 20 21; do
  if [ ! -s "$WB/raw/fbi-vault/Jeffrey Epstein Part ${N} of 22.pdf" ]; then
    aria2c -x 4 --user-agent="$UA" --continue=true --auto-file-renaming=false \
      --dir="$WB/raw/fbi-vault" \
      --log-level=error --console-log-level=error \
      "https://archive.org/download/jeffrey-epstein-FBI-vault-files/Jeffrey%20Epstein%20Part%20${N}%20of%2022.pdf" >> "$LOG" 2>&1 &
  fi
done

# ========= 5. set-8-202601-1-to-8-and-12 (13.87 GB, empty dir) =========
log "--- set-8-202601-1-to-8-and-12 ---"
aria2c -x 8 -s 8 --user-agent="$UA" --continue=true --auto-file-renaming=false \
  --dir="$WB/raw/doj/set-8-202601-1-to-8-and-12" \
  --log-level=error --console-log-level=error \
  --log="$WB/logs/resume-set8-202601.log" \
  "https://archive.org/download/data-set-8_202601/DataSet%201%20to%208%20and%2012.zip" >> "$LOG" 2>&1 &
SET8_PID=$!
log "set8-202601 resume PID=$SET8_PID"

log "=== All resume jobs fired. Waiting... ==="
wait
log "=== resume-stalled.sh DONE ==="
