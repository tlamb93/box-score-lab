#!/usr/bin/env bash
# Build one sport's current or previous season on a clean machine (the GitHub
# Pages workflow runs one of these per job).
#   tools/build_one.sh nba current
#   tools/build_one.sh nba last
set -euo pipefail
cd "$(dirname "$0")/.."
. tools/seasons.sh
case "$1" in
  nfl|cfb) S=$FB ;;
  nba) S=$NBA ;;
  nhl) S=$NHL ;;
  *) echo "unknown sport: $1" >&2; exit 2 ;;
esac
mkdir -p .cache
cp -r seed/. .cache/
if [ "$2" = last ]; then
  S=$(( S - 1 ))
  # win chances start from the ratings of the season before: the NBA build uses
  # that schedule only when it is already here (a missing one isn't fatal)
  if [ "$1" = nba ]; then
    python3 -c "import sys; sys.path.insert(0, 'pipeline'); from sports import nba; nba._load('schedule', $S - 1, '.cache', False, False)" || echo "no schedule for $(( S - 1 ))"
  fi
fi
python3 pipeline/build.py "$1" --season "$S"
