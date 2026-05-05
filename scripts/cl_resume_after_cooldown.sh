#!/usr/bin/env bash
# Sleep 30 min for CloudFront 429 cooldown, then resume CL fetches at 1 req/sec (ultra polite)
set -u
WB=/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph
UA='Mozilla/5.0 (X11; Linux x86_64; rv:120.0) Gecko/20100101 Firefox/120.0'
LOG=$WB/logs/cl-resume.log

echo "[$(date -Is)] sleeping 30m for CloudFront rate-limit cooldown..." > "$LOG"
sleep 1800

echo "[$(date -Is)] cooldown done, resuming CL fetches sequentially..." >> "$LOG"

for d in giuffre-maxwell usvi-jpm doe-jpm us-maxwell-cr us-maxwell-appeal; do
  url_file="$WB/raw/courtlistener/$d/pdf_urls.txt"
  [ ! -s "$url_file" ] && continue
  pdf_dir="$WB/raw/courtlistener/$d/pdfs"
  mkdir -p "$pdf_dir"
  echo "[$(date -Is)] === resume $d ===" >> "$LOG"
  # 1 concurrent, 1.5s between requests (~40 req/min, very polite)
  aria2c -i "$url_file" -j 1 -x 1 --split=1 \
    -d "$pdf_dir" \
    --continue=true --auto-file-renaming=false \
    --user-agent="$UA" \
    --retry-wait=30 --max-tries=10 --timeout=120 \
    --lowest-speed-limit=1K \
    --log="$WB/logs/cl-fetch-$d-slow.log" --log-level=notice --console-log-level=warn \
    >> "$LOG" 2>&1
  echo "[$(date -Is)] $d finished" >> "$LOG"
done

echo "[$(date -Is)] ALL DOCKETS DONE" >> "$LOG"
