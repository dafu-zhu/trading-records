#!/usr/bin/env bash
# Runs on the server's host (cron, deploy/install.sh), not in the mentor's container: keeps what the container reads
# but cannot fetch itself. Read-only towards Tradesk.
#   this repository         `git pull`, so new records (pages/, records.json) show in Tradesk's Records tab
#   data/tradesk/           the tracked source files of the Tradesk checkout (git archive: no .env, no data)
# The day's round trips are not here: Tradesk writes them before every question (its backend, app/mentor.py).
set -euo pipefail
cd "$(dirname "$0")/.."
TRADESK=${TRADESK_HOME:-$HOME/apps/tradesk}
git -C .. pull --ff-only -q || echo "$(date -Is) git pull failed" >&2
head=$(git -C "$TRADESK" rev-parse HEAD)
if [ "$(cat data/tradesk/.head 2>/dev/null)" != "$head" ]; then
  rm -rf data/tradesk.new && mkdir -p data/tradesk.new
  git -C "$TRADESK" archive HEAD -- core backend frontend/src docs strategy | tar -x -C data/tradesk.new
  echo "$head" > data/tradesk.new/.head
  rm -rf data/tradesk && mv data/tradesk.new data/tradesk
fi
