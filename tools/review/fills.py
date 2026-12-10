"""An ET trade date's round trips, as JSON on stdout. Runs inside the Tradesk app container (it only reads):
`docker exec -i tradesk-app python - 2026-12-10 < fills.py`. fetch.py and the mentor chat's export use it."""
import json, sys
from zoneinfo import ZoneInfo
from app import config
from app.broker import active as bk, execution, trades, tradelog
day = sys.argv[1]
orders = sorted(bk.orders_on(day), key=lambda o: o.get("created_at") or "")
sources = {r["ref"]: r["source"] for r in execution.log_on(day)}
rt = trades.round_trips(orders, [], day, ZoneInfo("America/New_York"), lambda o: config.und(o.get("chain_symbol")))["trades"]
by_id = {o["id"]: o for o in orders}
for tr in rt:
    tr["sent"] = [list(tradelog._sent_by(by_id[i], sources)) for i in tr.pop("orders")]
json.dump({"trades": rt}, sys.stdout)
