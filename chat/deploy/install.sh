#!/usr/bin/env bash
# Run on the server in chat/ after `git pull`: builds and starts the container and installs the export's cron line
# (every 5 minutes). Tradesk must be deployed first: its docker-compose.yml creates the network `tradesk-mentor` and
# its backend writes the trade logs. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")/.."
TRADESK_DATA=${TRADESK_DATA:-$HOME/apps/tradesk/data}
[ -f "$HOME/.mentor_secrets" ] || { echo "missing ~/.mentor_secrets (README, step 1)" >&2; exit 1; }
[ -f data/lib/research/lob/deepm.py ] || { echo "missing data/lib/research/lob/deepm.py (README, step 2)" >&2; exit 1; }
docker network inspect tradesk-mentor >/dev/null 2>&1 || { echo "no network tradesk-mentor: deploy Tradesk first" >&2; exit 1; }
mkdir -p "$TRADESK_DATA/cache/mentor/tradelog" "$TRADESK_DATA/cache/mentor/review" "$TRADESK_DATA/cache/mentor/library"  # made here, not by Docker (root)
line="*/5 * * * * $PWD/deploy/export.sh >> $PWD/data/export.log 2>&1"
( crontab -l 2>/dev/null | grep -v -e "chat/deploy/export.sh" -e '^CRON_TZ=America/New_York$' || true; echo 'CRON_TZ=America/New_York'; echo "$line" ) | crontab -
deploy/export.sh
docker compose up -d --build --remove-orphans
