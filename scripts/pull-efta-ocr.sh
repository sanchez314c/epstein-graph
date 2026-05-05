#!/usr/bin/env bash
# pull-efta-ocr.sh — enumerate all EFTA items on Archive.org, pull OCR'd djvu.txt for each
set -u

WB=/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph
UA='Mozilla/5.0 (X11; Linux x86_64; rv:120.0) Gecko/20100101 Firefox/120.0'
LOG=$WB/logs/pull-efta-ocr.log
mkdir -p $WB/raw/efta-ocr $WB/logs

echo "[$(date -Is)] === EFTA OCR pull start ===" >> "$LOG"

# Step 1: enumerate EFTA identifiers via advancedsearch
curl -s -A "$UA" "https://archive.org/advancedsearch.php?q=identifier%3A(efta-0*+OR+efta-1*+OR+efta-2*+OR+EFTA0*)&fl%5B%5D=identifier&rows=2000&output=json" \
  | python3 -c "
import json, sys
d = json.load(sys.stdin)
for doc in d['response']['docs']:
    print(doc['identifier'])
" > $WB/raw/efta-ocr/efta_ids.txt

echo "[$(date -Is)] EFTA items found: $(wc -l < $WB/raw/efta-ocr/efta_ids.txt)" >> "$LOG"

# Step 2: metadata-driven URL builder — build full URLs for djvu.txt + PDF per item
> $WB/raw/efta-ocr/efta_ocr_urls.txt
> $WB/raw/efta-ocr/efta_pdf_urls.txt

while IFS= read -r id; do
  curl -s -A "$UA" "https://archive.org/metadata/$id" | python3 -c "
import json, sys, os
try:
    d = json.load(sys.stdin)
    ident = '$id'
    for f in d.get('files',[]):
        name = f.get('name','')
        if name.endswith('_djvu.txt'):
            print(f'https://archive.org/download/{ident}/{name}')
except Exception:
    pass
" >> $WB/raw/efta-ocr/efta_ocr_urls.txt

  curl -s -A "$UA" "https://archive.org/metadata/$id" | python3 -c "
import json, sys
try:
    d = json.load(sys.stdin)
    ident = '$id'
    for f in d.get('files',[]):
        name = f.get('name','')
        if name.endswith('.pdf') and 'jp2' not in name:
            print(f'https://archive.org/download/{ident}/{name}')
except Exception:
    pass
" >> $WB/raw/efta-ocr/efta_pdf_urls.txt
done < $WB/raw/efta-ocr/efta_ids.txt

echo "[$(date -Is)] OCR URLs: $(wc -l < $WB/raw/efta-ocr/efta_ocr_urls.txt), PDF URLs: $(wc -l < $WB/raw/efta-ocr/efta_pdf_urls.txt)" >> "$LOG"

# Step 3: download all OCR in parallel (small files, can be aggressive)
aria2c -i $WB/raw/efta-ocr/efta_ocr_urls.txt -j 16 -x 4 \
  -d $WB/raw/efta-ocr/djvu \
  --continue=true --auto-file-renaming=false \
  --user-agent="$UA" --retry-wait=2 --max-tries=3 --timeout=30 \
  --log-level=error --console-log-level=error >> "$LOG" 2>&1

# Step 4: also pull the PDFs (larger but we want them)
aria2c -i $WB/raw/efta-ocr/efta_pdf_urls.txt -j 8 -x 4 \
  -d $WB/raw/efta-ocr/pdf \
  --continue=true --auto-file-renaming=false \
  --user-agent="$UA" --retry-wait=3 --max-tries=3 --timeout=60 \
  --log-level=error --console-log-level=error >> "$LOG" 2>&1

echo "[$(date -Is)] === EFTA OCR pull DONE ===" >> "$LOG"
du -sh $WB/raw/efta-ocr/* >> "$LOG"
