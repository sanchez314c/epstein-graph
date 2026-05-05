#!/usr/bin/env bash
# pull-everything.sh — comprehensive multi-source Epstein corpus fetch
# Fires all missing sources in parallel targeting 00-WORKBENCH.
set -u

WB=/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph
UA='Mozilla/5.0 (X11; Linux x86_64; rv:120.0) Gecko/20100101 Firefox/120.0'
LOG=$WB/logs/pull-everything.log
mkdir -p $WB/logs

log() { echo "[$(date -Is)] $*" | tee -a "$LOG"; }

aria2_http() {
  local dir="$1" url="$2" opts="${3:-}"
  mkdir -p "$dir"
  # shellcheck disable=SC2086
  aria2c -x 8 -s 8 --user-agent="$UA" --continue=true --auto-file-renaming=false \
    --dir="$dir" --log-level=error --console-log-level=error \
    $opts "$url" >> "$LOG" 2>&1
}

# ========= 1. DOJ mega pulls (WB path this time) =========
log "=== DOJ mega pulls ==="
aria2_http "$WB/raw/doj/ds8"                "https://archive.org/download/data-set-8_20251228/DataSet%2008.zip" &
aria2_http "$WB/raw/doj/ds9-deleted"        "https://archive.org/download/data-set-8_20251228/DataSet%2009%20-%20Deleted%20files.zip" &
aria2_http "$WB/raw/doj/ds9-incomplete"     "https://archive.org/download/data-set-8_20251228/DataSet%2009%20-%20Incomplete.zip" "-x 16 -s 16" &
aria2_http "$WB/raw/doj/ds11"               "https://archive.org/download/data-set-8_20251228/DataSet%2011.zip" "-x 16 -s 16" &

# DOJ archive metadata
aria2_http "$WB/raw/doj/metadata"           "https://archive.org/download/data-set-8_20251228/data-set-8_20251228_archive.torrent" &
aria2_http "$WB/raw/doj/metadata"           "https://archive.org/download/data-set-8_20251228/data-set-8_20251228_files.xml" &
aria2_http "$WB/raw/doj/metadata"           "https://archive.org/download/data-set-8_20251228/data-set-8_20251228_meta.sqlite" &

# ========= 2. Alternate DOJ mega-bundles =========
log "=== Alternate DOJ mega bundles ==="
# ep-stein-dataset-1-12-bulk-pdf-only.-7z (484KB index 7z)
aria2_http "$WB/raw/doj/bulk-7z"            "https://archive.org/download/ep-stein-dataset-1-12-bulk-pdf-only.-7z/ep-stein-dataset-1-12-bulk-pdf-only.7z" &

# epstein-pdf (Nov 2025 doc dump w/ OCR 13.8GB)
aria2_http "$WB/raw/doj/epstein-pdf-nov2025" "https://archive.org/download/epstein-pdf/epstein-pdf.zip" &

# data-set-8_202601 (EPSTEIN FILES 1 TO 8 AND 12, 13.87GB)
aria2_http "$WB/raw/doj/set-8-202601-1-to-8-and-12" "https://archive.org/download/data-set-8_202601/DataSet%201%20to%208%20and%2012.zip" &

# ========= 3. FBI Vault via archive.org =========
log "=== FBI Vault archive.org mirror ==="
for N in 01 02 03 04 05 06 07 08 09 10 11 12 13 14 15 16 17 18 19 20 21 22; do
  aria2_http "$WB/raw/fbi-vault"            "https://archive.org/download/jeffrey-epstein-FBI-vault-files/Jeffrey%20Epstein%20Part%20${N}%20of%2022.pdf" &
done

# ========= 4. DocumentCloud 1,048 URLs bulk =========
log "=== DocumentCloud bulk (1,048 URLs) ==="
if [ -f $WB/raw/documentcloud/epstein_all_urls.txt ]; then
  mkdir -p $WB/raw/documentcloud/pdfs
  aria2c -i $WB/raw/documentcloud/epstein_all_urls.txt -j 6 -x 4 \
    -d $WB/raw/documentcloud/pdfs \
    --continue=true --auto-file-renaming=false \
    --user-agent="$UA" --retry-wait=3 --max-tries=3 --timeout=60 \
    --log-level=error --console-log-level=error >> "$LOG" 2>&1 &
fi

# ========= 5. DDoSecrets Epstein emails torrent =========
log "=== DDoSecrets Epstein emails torrent ==="
aria2c --enable-dht=true --enable-peer-exchange=true --bt-enable-lpd=true \
  --seed-time=0 --max-connection-per-server=8 --max-upload-limit=1M \
  --bt-tracker="udp://tracker.opentrackr.org:1337/announce,udp://exodus.desync.com:6969/announce" \
  --dir=$WB/raw/ddosecrets-epstein-emails \
  --log-level=error --console-log-level=error \
  "https://data.ddosecrets.org/Epstein%20files/Epstein%20emails.torrent" >> "$LOG" 2>&1 &

# DDoSecrets Barak emails
log "=== DDoSecrets Barak emails ==="
# Try direct HTTP index grab + torrent
mkdir -p $WB/raw/ddosecrets-barak-emails
aria2c -x 4 --user-agent="$UA" --continue=true --dir="$WB/raw/ddosecrets-barak-emails" \
  --log-level=error --console-log-level=error \
  "https://data.ddosecrets.org/Ehud%20Barak%20emails/Ehud%20Barak%20emails.torrent" >> "$LOG" 2>&1 &

# ========= 6. New direct PDFs from source-hunt agent =========
log "=== Tier-4 direct PDFs (new sources) ==="
DIR_MISC=$WB/raw/misc/new-sources
mkdir -p $DIR_MISC

# DOJ / FBI
aria2_http "$DIR_MISC/doj-oig"              "https://oig.justice.gov/sites/default/files/reports/23-085.pdf" &
aria2_http "$DIR_MISC/doj-opr-acosta"       "https://www.justice.gov/opr/page/file/1336471/dl" &
aria2_http "$DIR_MISC/doj-acosta-npa"       "https://reason.com/wp-content/uploads/2021/08/Non-Prosecution-Agreement-1433.pdf" &
aria2_http "$DIR_MISC/doj-maxwell-interview" "https://www.justice.gov/storage/audio-files/Interview%20Transcript/Interview%20Transcript%20-%20Maxwell%202025.07.24-cft%20(Redacted).pdf" &
aria2_http "$DIR_MISC/doj-maxwell-interview" "https://www.justice.gov/storage/audio-files/Interview%20Transcript/Interview%20Transcript%20-%20Maxwell%202025.07.25-cft%20(Redacted).pdf" &

# Senate / Wyden
aria2_http "$DIR_MISC/senate-wyden"         "https://www.finance.senate.gov/imo/media/doc/memorandum_to_senator_wyden_on_jpmc-epstein_redactedpdf.pdf" &
aria2_http "$DIR_MISC/senate-wyden"         "https://www.finance.senate.gov/imo/media/doc/wyden_letter_to_irs_on_failure_to_audit_epstein_transactionspdf.pdf" &
aria2_http "$DIR_MISC/senate-wyden"         "https://www.finance.senate.gov/imo/media/doc/letter_from_senator_wyden_to_secretary_bessent_on_epstein_documentspdf.pdf" &
aria2_http "$DIR_MISC/senate-whitehouse"    "https://www.whitehouse.senate.gov/wp-content/uploads/2025/11/Jeffrey-Epstein-SARS-.pdf" &
aria2_http "$DIR_MISC/senate-schiff"        "https://www.schiff.senate.gov/wp-content/uploads/2025/12/Letter-to-DOJ-IG-re-Epstein-Files.pdf" &
aria2_http "$DIR_MISC/house-judiciary"      "https://www.congress.gov/119/meeting/house/118612/documents/HHRG-119-JU00-20250917-SD052-U52.pdf" &
aria2_http "$DIR_MISC/house-judiciary"      "https://docs.house.gov/meetings/JU/JU00/20250917/118612/HHRG-119-JU00-20250917-SD055-U55.pdf" &

# USVI courts
aria2_http "$DIR_MISC/usvi-courts"          "https://usvidoj.com/wp-content/uploads/2021/02/Motion-Emergency-Motion.pdf" &
aria2_http "$DIR_MISC/usvi-courts"          "https://cdnsm5-hosted.civiclive.com/UserFiles/Servers/Server_12810747/File/Opinions/2022/Memorandum%20Opinion%20ST-2021-RV-05%2015U.pdf" &

# SDNY filings
aria2_http "$DIR_MISC/sdny"                 "https://www.nysd.uscourts.gov/sites/default/files/2022-01/21CV6702%20JAN%2011%202022%200900.pdf" &
aria2_http "$DIR_MISC/sdny"                 "https://www.nysd.uscourts.gov/sites/default/files/2026-01/Maxwell%2020cr330%20-%20Opinion%20%26%20Order%201.21.26.pdf" &
aria2_http "$DIR_MISC/sdny"                 "https://nysd.uscourts.gov/sites/default/files/2025-12/PAE%20Maxwell%20Opinion%202025.12.09%20%28As%20Docketed%29.pdf" &

# Supreme Court
aria2_http "$DIR_MISC/scotus"               "https://www.supremecourt.gov/DocketPDF/24/24-1073/337362/20250117133905126_22-1426.pdf" &

# PBPD investigation
aria2_http "$DIR_MISC/pbpd"                 "https://ia801303.us.archive.org/4/items/epstein-docs_20240108/Haley%20Robson%20Redacted%20Probable%20Cause%20Affadavit_text.pdf" &

# ========= 7. Archive.org 'epstein-docs_20240108' (6.6GB aggregate) =========
log "=== Archive.org epstein-docs_20240108 full 6.6GB item ==="
# Get metadata first, fetch all PDFs
curl -s -A "$UA" "https://archive.org/metadata/epstein-docs_20240108" | python3 -c "
import json,sys
d=json.load(sys.stdin)
for f in d.get('files',[]):
    name=f.get('name','')
    if name.endswith('.pdf') or name.endswith('.zip'):
        print(f'https://archive.org/download/epstein-docs_20240108/{name}')
" > $WB/raw/misc/epstein-docs-urls.txt 2>> "$LOG"
log "epstein-docs urls: $(wc -l < $WB/raw/misc/epstein-docs-urls.txt)"
aria2c -i $WB/raw/misc/epstein-docs-urls.txt -j 4 -x 4 \
  -d $WB/raw/misc/epstein-docs-aggregate \
  --continue=true --auto-file-renaming=false \
  --user-agent="$UA" --retry-wait=3 --max-tries=3 --timeout=60 \
  --log-level=error --console-log-level=error >> "$LOG" 2>&1 &

# ========= 8. epsteindocs Case 18-2868 (4.9GB curated) =========
log "=== Archive.org epsteindocs (Case 18-2868, 4.9GB) ==="
curl -s -A "$UA" "https://archive.org/metadata/epsteindocs" | python3 -c "
import json,sys
d=json.load(sys.stdin)
for f in d.get('files',[]):
    name=f.get('name','')
    if name.endswith('.pdf') or name.endswith('.zip') or name.endswith('.mp3'):
        print(f'https://archive.org/download/epsteindocs/{name}')
" > $WB/raw/misc/epsteindocs-urls.txt 2>> "$LOG"
aria2c -i $WB/raw/misc/epsteindocs-urls.txt -j 4 -x 4 \
  -d $WB/raw/misc/epsteindocs \
  --continue=true --auto-file-renaming=false \
  --user-agent="$UA" --retry-wait=3 --max-tries=3 --timeout=60 \
  --log-level=error --console-log-level=error >> "$LOG" 2>&1 &

# ========= 9. Wait for all =========
log "=== All fired. Waiting for completion (this may take hours) ==="
wait
log "=== pull-everything.sh DONE ==="
