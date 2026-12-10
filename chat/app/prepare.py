"""The mentor's reading material: one text folder per trading day, built from the engine's files.

  days/<day>/facts.txt     what tools/review/facts.py prints (levels, path, every trade with context, totals, retests)
  days/<day>/minutes.csv   NQ one-minute bars from 09:00 ET
  days/<day>/journal.txt   the trigger engine's journal with ET clock times
  days/<day>/trades.json   the day's round trips (fills)

`refresh()` rebuilds a day only when its sources changed. `python prepare.py build DAY` builds one (a subprocess: numpy
and the day's prints stay out of the server's memory).
"""
import contextlib, csv, datetime as dt, glob, io, json, os, subprocess, sys, time
from zoneinfo import ZoneInfo

DATA = os.environ.get('MENTOR_DATA', '/data')
NQ = os.environ.get('MENTOR_NQ', '/src/nq')            # <day>.<contract>.bin, the core's live day files
JOURNAL = os.environ.get('MENTOR_JOURNAL', '/src/journal')  # <day>.jsonl
FILLS = os.path.join(DATA, 'fills')                    # <day>.json, written on the host by deploy/export.sh
REVIEW = os.path.join(os.environ.get('MENTOR_REPO', '/repo'), 'tools', 'review')
RAW, WORK = os.path.join(DATA, 'raw'), os.path.join(DATA, 'work')
NY = ZoneInfo('America/New_York')


def _sources(day):
    """prev file, day file, journal, fills: None when the day cannot be built"""
    files = sorted(glob.glob(os.path.join(NQ, '*.bin')))
    today = [f for f in files if os.path.basename(f).startswith(day)]
    before = [f for f in files if os.path.basename(f)[:10] < day]
    fills = os.path.join(FILLS, day + '.json')
    if not today or not before or not os.path.exists(fills): return None
    return before[-1], today[-1], os.path.join(JOURNAL, day + '.jsonl'), fills


def days():
    return sorted({os.path.basename(f)[:-5] for f in glob.glob(os.path.join(FILLS, '*.json'))})


def refresh(min_gap=60):
    """Build every day whose sources changed; a day is rebuilt at most once per `min_gap` seconds."""
    built = []
    for day in days():
        src = _sources(day)
        if not src: continue
        stamp = json.dumps([[os.path.basename(f), os.path.getsize(f), int(os.path.getmtime(f))] for f in src if os.path.exists(f)])
        mark = os.path.join(WORK, 'days', day, '.stamp')
        if os.path.exists(mark) and (open(mark).read() == stamp or time.time() - os.path.getmtime(mark) < min_gap): continue
        r = subprocess.run([sys.executable, os.path.abspath(__file__), 'build', day], capture_output=True, text=True, timeout=300)
        if r.returncode == 0:
            open(mark, 'w').write(stamp); built.append(day)
        else:
            print('prepare', day, r.stderr[-800:], file=sys.stderr, flush=True)
    return built


def build(day):
    prev_file, day_file, journal, fills = _sources(day)
    raw, out = os.path.join(RAW, day), os.path.join(WORK, 'days', day)
    os.makedirs(raw, exist_ok=True); os.makedirs(out, exist_ok=True)
    for src, name in ((prev_file, None), (day_file, None), (journal, 'journal.jsonl'), (fills, 'fills.json')):
        dst = os.path.join(raw, name or os.path.basename(src))
        if os.path.lexists(dst): os.remove(dst)
        if os.path.exists(src): os.symlink(src, dst)
    json.dump(dict(prev=os.path.basename(prev_file)[:10], prev_file=os.path.basename(prev_file), day_file=os.path.basename(day_file)),
              open(os.path.join(raw, 'meta.json'), 'w'))
    os.environ['REVIEW_DATA'] = RAW
    sys.path.insert(0, REVIEW)
    import core, facts
    D = core.Day(day)
    facts.Day = lambda _: D
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): facts.main(day)
    _write(out, 'facts.txt', buf.getvalue())
    m, rows = D.m1, io.StringIO()
    w = csv.writer(rows); w.writerow(['time_et', 'open', 'high', 'low', 'close', 'volume', 'big_trades'])
    for i, t in enumerate(m['t']):
        w.writerow([dt.datetime.fromtimestamp(t, NY).strftime('%H:%M'), m['o'][i], m['h'][i], m['l'][i], m['c'][i], m['v'][i], m['bg'][i]])
    _write(out, 'minutes.csv', rows.getvalue())
    lines = []
    for r in D.journal:
        s = r.get('state') or {}
        t = dt.datetime.fromtimestamp(r['t'] / 1000, NY).strftime('%H:%M:%S.%f')[:-3]
        lines.append(f"{t} line {r.get('line')} {r.get('kind')}: {r.get('text')} | entry {s.get('price')} sl {s.get('sl')} tp {s.get('tp')} held {s.get('held')} {s.get('state')}")
    _write(out, 'journal.txt', '\n'.join(lines) + '\n')
    _write(out, 'trades.json', json.dumps(json.load(open(fills)), indent=1))


def _write(folder, name, text):
    tmp = os.path.join(folder, '.' + name)
    open(tmp, 'w').write(text); os.replace(tmp, os.path.join(folder, name))


if __name__ == '__main__':
    if sys.argv[1] == 'build': build(sys.argv[2])
    else: print(refresh(0))
