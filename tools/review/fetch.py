"""Fetch one day's inputs from the Tradesk server into data/<day>/: the day's and the previous day's NQ prints, the
trigger journal and the round trips. `python fetch.py 2026-12-10 [ssh host, default na]`.
Safe to run during the session (the files are only read). Nothing here is committed."""
import json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP, CACHE = 'tradesk-app', 'apps/tradesk/data/cache'
FILLS = r'''
import json, sys
from zoneinfo import ZoneInfo
from app import config
from app.broker import active as bk, execution, trades, tradelog
day = "%s"
orders = sorted(bk.orders_on(day), key=lambda o: o.get("created_at") or "")
sources = {r["ref"]: r["source"] for r in execution.log_on(day)}
rt = trades.round_trips(orders, [], day, ZoneInfo("America/New_York"), lambda o: config.und(o.get("chain_symbol")))["trades"]
by_id = {o["id"]: o for o in orders}
for tr in rt:
    tr["sent"] = [list(tradelog._sent_by(by_id[i], sources)) for i in tr.pop("orders")]
json.dump({"trades": rt}, sys.stdout)
'''

def main(day, host='na'):
    out = os.path.join(ROOT, 'data', day); os.makedirs(out, exist_ok=True)
    sh = lambda cmd, **k: subprocess.run(['ssh', host, cmd], check=True, capture_output=True, text=True, **k).stdout
    files = sorted(os.path.basename(f) for f in sh(f'ls {CACHE}/live/futures/NQ/*.bin').split())
    today = [f for f in files if f.startswith(day)]
    before = [f for f in files if f[:10] < day]
    if not today or not before: sys.exit(f'no NQ prints for {day} (or the day before) on {host}')
    day_file, prev_file = today[-1], before[-1]
    for f in (prev_file, day_file):
        subprocess.run(['scp', '-q', f'{host}:{CACHE}/live/futures/NQ/{f}', out], check=True)
    subprocess.run(['scp', '-q', f'{host}:{CACHE}/trigger/journal/{day}.jsonl', os.path.join(out, 'journal.jsonl')])
    fills = sh(f'docker exec -i {APP} python -', input=FILLS % day)
    open(os.path.join(out, 'fills.json'), 'w').write(fills)
    json.dump(dict(prev=prev_file[:10], prev_file=prev_file, day_file=day_file), open(os.path.join(out, 'meta.json'), 'w'))
    print(out, len(json.loads(fills)['trades']), 'trades;', 'previous day', prev_file[:10])

if __name__ == '__main__':
    main(*sys.argv[1:])
