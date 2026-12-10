#!/usr/bin/env bash
# Run on the server in chat/ after `git pull`: builds and starts the container and installs the export's cron line
# (every 5 minutes on weekdays 09:00-16:55 New York). Safe to run again.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f "$HOME/.mentor_secrets" ] || { echo "missing ~/.mentor_secrets (README, step 2)" >&2; exit 1; }
[ -f data/lib/research/lob/deepm.py ] || { echo "missing data/lib/research/lob/deepm.py (README, step 3)" >&2; exit 1; }
mkdir -p data/fills
line="*/5 9-16 * * 1-5 $PWD/deploy/export.sh >> $PWD/data/export.log 2>&1"
( crontab -l 2>/dev/null | grep -v -e "chat/deploy/export.sh" -e '^CRON_TZ=America/New_York$' || true; echo 'CRON_TZ=America/New_York'; echo "$line" ) | crontab -
deploy/export.sh
docker compose up -d --build
[ -f data/auth.json ] || echo "no password yet: docker exec -it mentor-chat python -m app.auth set-password"
