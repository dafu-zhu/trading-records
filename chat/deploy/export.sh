#!/usr/bin/env bash
# Runs on the server's host (cron, deploy/install.sh), not in the mentor's container: writes what the container may
# read but cannot fetch itself. Read-only towards Tradesk.
#   data/fills/<day>.json   the day's round trips, asked from the Tradesk app container (tools/review/fills.py)
#   data/tradesk/           the tracked source files of the Tradesk checkout (git archive: no .env, no data)
# `export.sh [YYYY-MM-DD]`, default today in New York.
set -euo pipefail
cd "$(dirname "$0")/.."
TRADESK=${TRADESK_HOME:-$HOME/apps/tradesk}
day=${1:-$(TZ=America/New_York date +%F)}
mkdir -p data/fills
tmp=data/fills/.$day.tmp
if docker exec -i tradesk-app python - "$day" < ../tools/review/fills.py > "$tmp" 2>/dev/null && grep -q '"opened"' "$tmp"; then
  mv "$tmp" "data/fills/$day.json"   # a day without trades gets no file
else
  rm -f "$tmp"
fi
head=$(git -C "$TRADESK" rev-parse HEAD)
if [ "$(cat data/tradesk/.head 2>/dev/null)" != "$head" ]; then
  rm -rf data/tradesk.new && mkdir -p data/tradesk.new
  git -C "$TRADESK" archive HEAD -- core backend frontend/src docs strategy | tar -x -C data/tradesk.new
  echo "$head" > data/tradesk.new/.head
  rm -rf data/tradesk && mv data/tradesk.new data/tradesk
fi
