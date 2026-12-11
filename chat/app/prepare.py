"""The mentor's reading material: one text folder per trading day, built from the engine's files.

  days/<day>/trades.json   the day's round trips: Tradesk writes them before every question (MENTOR_FILLS)
  days/<day>/journal.txt   the trigger engine's journal with ET clock times
  days/<day>/facts.txt     what tools/review/facts.py prints (levels, path, every trade with context, totals, retests)
  days/<day>/minutes.csv   NQ one-minute bars from 09:00 ET
The last two need the day's and the previous day's NQ prints in the engine's live folder; without them the folder
holds the trades and the journal only.

`refresh()` rebuilds a day only when its sources changed. `python prepare.py build DAY` builds one (a subprocess: numpy
and the day's prints stay out of the server's memory).
"""
import contextlib, csv, datetime as dt, glob, io, json, os, subprocess, sys, time
from zoneinfo import ZoneInfo

DATA = os.environ.get('MENTOR_DATA', '/data')
NQ = os.environ.get('MENTOR_NQ', '/src/nq')            # <day>.<contract>.bin, the core's live day files
JOURNAL = os.environ.get('MENTOR_JOURNAL', '/src/journal')  # <day>.jsonl
FILLS = os.environ.get('MENTOR_FILLS', '/src/tradelog')  # <day>.json {"day", "trades"}, written by Tradesk
REVIEW = os.path.join(os.environ.get('MENTOR_REPO', '/repo'), 'tools', 'review')
RAW, WORK = os.path.join(DATA, 'raw'), os.path.join(DATA, 'work')
NY = ZoneInfo('America/New_York')


def _sources(day):
    """(prev NQ file, day NQ file) or None, journal, fills: None when the day has no trade log"""
    fills = os.path.join(FILLS, day + '.json')
    if not os.path.exists(fills): return None
    files = sorted(glob.glob(os.path.join(NQ, '*.bin')))
    today = [f for f in files if os.path.basename(f).startswith(day)]
    before = [f for f in files if os.path.basename(f)[:10] < day]
    return (before[-1], today[-1]) if today and before else None, os.path.join(JOURNAL, day + '.jsonl'), fills


def _trades(day):
    try: return json.load(open(os.path.join(FILLS, day + '.json'))).get('trades') or []
    except (OSError, ValueError, AttributeError): return []


def days():
    """the days with at least one round trip, oldest first"""
    names = sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.join(FILLS, '????-??-??.json')))
    return [d for d in names if _trades(d)]


def summary(day):
    """{day, trades, pnl} of a day's trade log (realized dollars), None without trades"""
    ts = _trades(day)
    return {'day': day, 'trades': len(ts), 'pnl': round(sum(t.get('realized') or 0 for t in ts), 2)} if ts else None


def refresh(min_gap=60):
    """Build every day whose sources changed; a day is rebuilt at most once per `min_gap` seconds."""
    built = []
    for day in days():
        src = _sources(day)
        if not src: continue
        nq, journal, fills = src
        stamp = json.dumps([[os.path.basename(f), os.path.getsize(f), int(os.path.getmtime(f))] for f in (*(nq or ()), journal, fills) if os.path.exists(f)])
        mark = os.path.join(WORK, 'days', day, '.stamp')
        _copy_trades(day, fills)  # always current: a question right after a trade must see it
        if os.path.exists(mark) and (open(mark).read() == stamp or time.time() - os.path.getmtime(mark) < min_gap): continue
        r = subprocess.run([sys.executable, os.path.abspath(__file__), 'build', day], capture_output=True, text=True, timeout=300)
        if r.returncode == 0:
            open(mark, 'w').write(stamp); built.append(day)
        else:
            print('prepare', day, r.stderr[-800:], file=sys.stderr, flush=True)
    return built


def build(day):
    nq, journal, fills = _sources(day)
    out = os.path.join(WORK, 'days', day)
    _copy_trades(day, fills)
    rows = [json.loads(x) for x in open(journal) if x.strip()] if os.path.exists(journal) else []
    if not nq:
        _write(out, 'journal.txt', _journal(rows))
        _write(out, 'facts.txt', 'No NQ prints for this day on the server: only trades.json and journal.txt.\n')
        if os.path.exists(os.path.join(out, 'minutes.csv')): os.remove(os.path.join(out, 'minutes.csv'))
        return
    prev_file, day_file = nq
    raw = os.path.join(RAW, day)
    os.makedirs(raw, exist_ok=True)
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
    m, csv_rows = D.m1, io.StringIO()
    w = csv.writer(csv_rows); w.writerow(['time_et', 'open', 'high', 'low', 'close', 'volume', 'big_trades'])
    for i, t in enumerate(m['t']):
        w.writerow([dt.datetime.fromtimestamp(t, NY).strftime('%H:%M'), m['o'][i], m['h'][i], m['l'][i], m['c'][i], m['v'][i], m['bg'][i]])
    _write(out, 'minutes.csv', csv_rows.getvalue())
    _write(out, 'journal.txt', _journal(D.journal))


def _copy_trades(day, fills):
    out = os.path.join(WORK, 'days', day)
    os.makedirs(out, exist_ok=True)
    stamp, mark = f'{os.path.getsize(fills)} {os.path.getmtime(fills)}', os.path.join(out, '.trades')
    if os.path.exists(mark) and open(mark).read() == stamp: return
    _write(out, 'trades.json', json.dumps(json.load(open(fills)), indent=1))
    open(mark, 'w').write(stamp)


def _journal(rows):
    lines = []
    for r in rows:
        s = r.get('state') or {}
        t = dt.datetime.fromtimestamp(r['t'] / 1000, NY).strftime('%H:%M:%S.%f')[:-3]
        lines.append(f"{t} line {r.get('line')} {r.get('kind')}: {r.get('text')} | entry {s.get('price')} sl {s.get('sl')} tp {s.get('tp')} held {s.get('held')} {s.get('state')}")
    return '\n'.join(lines) + '\n'


def _write(folder, name, text):
    tmp = os.path.join(folder, '.' + name)
    open(tmp, 'w').write(text); os.replace(tmp, os.path.join(folder, name))


if __name__ == '__main__':
    if sys.argv[1] == 'build': build(sys.argv[2])
    else: print(refresh(0))
