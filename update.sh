#!/usr/bin/env bash
# Daily rebuild of the current seasons from fresh data.
#   ./update.sh            NFL, college football, NBA and NHL, current seasons
# Works from a fresh checkout: downloads go to .cache (not committed), and the
# few things a fresh checkout can't download (last season's rating seeds) come
# from seed/. Afterwards, `python3 tools/changed.py` lists what to upload.
set -euo pipefail
cd "$(dirname "$0")"
# A fresh machine may not have the Python packages yet (pyarrow reads the
# downloaded parquet files): install them first; a no-op when present.
python3 -m pip install -q -r requirements.txt
mkdir -p .cache
cp -rn seed/. .cache/ 2>/dev/null || true
. tools/seasons.sh
python3 pipeline/build.py nfl --season "$FB" --refresh
python3 pipeline/build.py cfb --season "$FB"
python3 pipeline/build.py nba --season "$NBA"
python3 pipeline/build.py nhl --season "$NHL"
