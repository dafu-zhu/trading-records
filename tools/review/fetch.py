"""Fetch one day's inputs from the Tradesk server into data/<day>/: the day's and the previous day's NQ prints, the
trigger journal and the round trips. `python fetch.py 2026-12-10 [ssh host, default na]`.
Safe to run during the session (the files are only read). Nothing here is committed."""
import json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP, CACHE = 'tradesk-app', 'apps/tradesk/data/cache'
FILLS = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fills.py')).read()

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
    fills = sh(f'docker exec -i {APP} python - {day}', input=FILLS)
    open(os.path.join(out, 'fills.json'), 'w').write(fills)
    json.dump(dict(prev=prev_file[:10], prev_file=prev_file, day_file=day_file), open(os.path.join(out, 'meta.json'), 'w'))
    print(out, len(json.loads(fills)['trades']), 'trades;', 'previous day', prev_file[:10])

if __name__ == '__main__':
    main(*sys.argv[1:])
