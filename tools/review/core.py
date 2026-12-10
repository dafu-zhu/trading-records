"""One trading day for a review: NQ prints, 40-tick range bars, Deep-M zones, price speed, tick wiggles, minutes, big
trades, the previous day's value area, and the day's round trips with their stop / take-profit lines.

Needs numpy and the Tradesk repo (research/lob/deepm.py): run with Tradesk's research/.venv python.
Data comes from fetch.py into data/<day>/ (not committed: the prints are licensed market data).
"""
import datetime as dt, glob, json, os, sys
from zoneinfo import ZoneInfo
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get('REVIEW_DATA', os.path.join(ROOT, 'data'))  # one folder per day (fetch.py)
TRADESK = os.environ.get('TRADESK', os.path.expanduser('~/GitHub/tradesk'))
sys.path.insert(0, os.path.join(TRADESK, 'research'))
from lob import deepm  # noqa: E402

NY = ZoneInfo('America/New_York')
REC = np.dtype([('index', '<i8'), ('ms', '<i8'), ('sec', '<i4'), ('x', '<i4'), ('v', '<i4'), ('sd', 'i1')])  # core/src/live/day.rs
TICKS, FAST = 40, 1.5


def hms(t): return dt.datetime.fromtimestamp(t, NY).strftime('%H:%M:%S')
def iso(s): return dt.datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()


class Day:
    def __init__(self, day: str, start=(9, 0)):
        self.day, self.dir = day, os.path.join(DATA, day)
        meta = json.load(open(os.path.join(self.dir, 'meta.json')))
        self.prev = meta['prev']
        a = np.concatenate([np.fromfile(os.path.join(self.dir, f), dtype=REC) for f in (meta['prev_file'], meta['day_file'])])
        self.ms, self.ts = a['ms'].astype(np.int64), a['ms'] / 1000.0
        self.px, self.vol, self.sd = a['x'].astype(np.int64), a['v'].astype(np.int64), a['sd'].astype(np.int64)
        self.P = self.px / 4.0
        self._bars(start)
        self._minutes(start)
        self.Y = self.va(self.at(9, 30, day=self.prev), self.at(16, 0, day=self.prev))
        self.Y['close'] = self.price(self.at(16, 0, day=self.prev))
        self._trades()

    # ---- clock and prices
    def at(self, h, m=0, s=0, day=None):
        y, mo, d = map(int, (day or self.day).split('-'))
        return dt.datetime(y, mo, d, h, m, s, tzinfo=NY).timestamp()

    def clock(self, text):  # "10:01:19" on the review day
        return self.at(*map(int, text.split(':')))

    def price(self, t): return float(self.P[np.searchsorted(self.ts, t, side='right') - 1])

    def span(self, t0, t1):
        """high, time of high, low, time of low over [t0, t1]"""
        i, j = np.searchsorted(self.ts, t0), np.searchsorted(self.ts, t1, side='right')
        seg = self.P[i:j]
        return float(seg.max()), float(self.ts[i + int(seg.argmax())]), float(seg.min()), float(self.ts[i + int(seg.argmin())])

    def volume(self, t0, t1):
        i, j = np.searchsorted(self.ts, t0), np.searchsorted(self.ts, t1)
        return int(self.vol[i:j].sum()), int((self.vol[i:j] * self.sd[i:j]).sum())

    # ---- range bars (the chain runs from the day before, as the app's does), zones, speed, wiggles
    def _bars(self, start):
        px, ts, P = self.px, self.ts, self.P
        B = deepm.bars((self.ms * 1_000_000, px, self.vol, self.vol * self.sd), TICKS)
        st = [0]; lo = hi = int(px[0])
        for i, x in enumerate(px.tolist()):
            if x > lo + TICKS or x < hi - TICKS: st.append(i); lo = hi = x
            elif x < lo: lo = x
            elif x > hi: hi = x
        st = np.array(st); en = np.r_[st[1:], len(px)]
        assert len(st) == len(B['o'])
        k0 = int(np.searchsorted(ts[st], self.at(*start)))
        w0 = max(0, k0 - 30)
        up, dn = np.zeros(len(st), int), np.zeros(len(st), int)
        for j in range(w0, len(st)):
            seg = px[st[j]:en[j]]; ch = np.r_[False, seg[1:] != seg[:-1]]
            up[j], dn[j] = int((ch & (seg > seg[0])).sum()), int((ch & (seg < seg[0])).sum())
        def line(c):
            out = [None] * len(c)
            for i in range(20, len(c)): out[i] = round(float(np.percentile(c[i - 20:i], 90)), 1)
            return out[k0 - w0:]
        self.s0 = int(ts[st[k0]]) - 60
        secs = np.arange(self.s0, int(ts[-1]) + 1)
        ps = P[np.searchsorted(ts, secs + 1, side='left') - 1]
        self.speed = np.full(len(secs), np.nan); self.speed[10:] = (ps[10:] - ps[:-10]) / 10
        b = dict(t=[], r=[], e=[], o=[], h=[], l=[], c=[], sp=[], sm=[], up=[], dn=[], ru=line(up[w0:]), rd=line(dn[w0:]))
        prev = 0
        for j in range(k0, len(st)):
            r, e = float(ts[st[j]]), float(ts[en[j] - 1]); seg = P[st[j]:en[j]]
            t = max(int(r), prev + 1); prev = t
            b['t'].append(t); b['r'].append(round(r, 3)); b['e'].append(round(e, 3))
            b['o'].append(float(seg[0])); b['h'].append(float(seg.max())); b['l'].append(float(seg.min())); b['c'].append(float(seg[-1]))
            v = self.speed_at(int(e)); b['sp'].append(None if v is None else round(v, 2))
            ss = [x for x in (self.speed_at(s) for s in range(int(r), int(e) + 1)) if x is not None]
            b['sm'].append(round(max(ss, key=abs), 2) if ss else None)
            b['up'].append(int(up[j])); b['dn'].append(int(dn[j]))
        self.bars, self.nb, self._r = b, len(b['t']), np.array(b['r'])
        # zone: [first bar, last bar, low, high, dir, formed at (epoch s)]
        self.zones = []
        for z in deepm.zones(B, deepm.MAX_SEC):
            end = z['end'] if z['end'] is not None else len(st) - 1
            if z['t'] >= k0 - 25 and end >= k0:
                self.zones.append([max(z['x'] - k0, 0), end - k0, z['lo'] / 4, z['hi'] / 4, z['dir'], float(ts[en[z['t']] - 1])])

    def speed_at(self, sec):
        i = int(sec) - self.s0
        return float(self.speed[i]) if 0 <= i < len(self.speed) and not np.isnan(self.speed[i]) else None

    def fast_seconds(self, t0, t1): return sum(1 for s in range(int(t0), int(t1)) if abs(self.speed_at(s) or 0) >= FAST)

    def bar(self, t): return max(0, int(np.searchsorted(self._r, t, side='right')) - 1)

    def zones_at(self, t):
        """zones formed before t and still alive then"""
        b = self.bar(t)
        return [z for z in self.zones if z[5] < t and z[1] >= b]

    # ---- minutes and big trades (same-side prints <= 5 ms apart, price never back, 40+ contracts)
    def _minutes(self, start):
        ts, P, px, vol, sd, ms = self.ts, self.P, self.px, self.vol, self.sd, self.ms
        t0 = self.at(*start)
        big, i, n = [], int(np.searchsorted(ts, t0)), len(px)
        while i < n:
            j, s, tot = i, sd[i], vol[i]
            while j + 1 < n and s != 0 and sd[j + 1] == s and ms[j + 1] - ms[j] <= 5 and (px[j + 1] - px[j]) * s >= 0:
                j += 1; tot += vol[j]
            if tot >= 40: big.append(float(ts[i]))
            i = j + 1
        self.big = np.array(big)
        m = dict(t=[], o=[], h=[], l=[], c=[], v=[], bg=[])
        for x in range(int(t0), int(ts[-1]) // 60 * 60 + 60, 60):
            i, j = np.searchsorted(ts, x), np.searchsorted(ts, x + 60)
            if j <= i: continue
            seg = P[i:j]
            m['t'].append(x); m['o'].append(float(seg[0])); m['h'].append(float(seg.max())); m['l'].append(float(seg.min()))
            m['c'].append(float(seg[-1])); m['v'].append(int(vol[i:j].sum())); m['bg'].append(self.bigs(x, x + 60))
        self.m1, self._m = m, np.array(m['t'])

    def bigs(self, t0, t1): return int(((self.big >= t0) & (self.big < t1)).sum())
    def minute(self, t): return max(0, int(np.searchsorted(self._m, t, side='right')) - 1)

    # ---- value area: the prices around the POC that hold pct % of the volume (two rows at a time, as Dalton)
    def va(self, t0, t1, pct=70):
        i, j = np.searchsorted(self.ts, t0), np.searchsorted(self.ts, t1)
        x, v = self.px[i:j], self.vol[i:j]
        lo, hi = int(x.min()), int(x.max()); h = np.bincount(x - lo, weights=v, minlength=hi - lo + 1)
        poc = int(h.argmax()); l = u = poc; n = len(h)
        while h[l:u + 1].sum() < h.sum() * pct / 100 and (l > 0 or u < n - 1):
            ab = h[u + 1:u + 3].sum() if u < n - 1 else -1; be = h[max(l - 2, 0):l].sum() if l > 0 else -1
            if ab >= be: u = min(u + 2, n - 1)
            else: l = max(l - 2, 0)
        return dict(val=(lo + l) / 4, vah=(lo + u) / 4, poc=(lo + poc) / 4, low=lo / 4, high=hi / 4)

    # ---- round trips, with the chart line that held each one (trigger journal)
    def _trades(self):
        F = json.load(open(os.path.join(self.dir, 'fills.json')))
        J = [json.loads(x) for x in open(os.path.join(self.dir, 'journal.jsonl')) if x.strip()] if os.path.exists(os.path.join(self.dir, 'journal.jsonl')) else []
        self.journal, self.trades = J, []
        for n, t in enumerate([x for x in F['trades'] if x['closed']], 1):
            side = 1 if t['contract']['right'] == 'C' else -1
            t0, t1 = iso(t['opened']), iso(t['closed'])
            p0, p1 = self.price(t0), self.price(t1)
            hi, thi, lo, tlo = self.span(t0, t1)
            best, tb, pb, worst = (hi - p0, thi, hi, lo - p0) if side > 0 else (p0 - lo, tlo, lo, p0 - hi)
            near = [r for r in J if r['kind'] in ('adopted', 'filled') and (r.get('state') or {}).get('held') and abs(r['t'] / 1000 - t0) < 8]
            lid = near[0]['line'] if near else next((s[1] for s in t['sent'] if s[1] is not None), None)
            ev = [r for r in J if r['line'] == lid and t0 - 5 <= r['t'] / 1000 <= t1 + 2 and r.get('state')]
            self.trades.append(dict(
                n=n, side=side, t0=t0, t1=t1, p0=p0, p1=p1, pts=side * (p1 - p0), usd=t['realized'], qty=t['bought'], held=t1 - t0,
                avg_in=t['avg_in'], avg_out=t['avg_out'], best=best, tbest=tb, pbest=pb, worst=worst, by_in=t['sent'][0][0], by_out=t['sent'][-1][0],
                sl=[(r['t'] / 1000, r['state']['sl']) for r in ev if r['state'].get('sl') is not None],
                tp=[(r['t'] / 1000, r['state']['tp']) for r in ev if r['state'].get('tp') is not None]))

    # ---- a zone retest held with a stop 2 points beyond the zone, trailed behind each new zone the same way
    def retests(self, since):
        out = []
        for z in self.zones:
            i0, i1, lo, hi, d, ton = z
            if ton < since: continue
            a, b = np.searchsorted(self.ts, ton, side='right'), np.searchsorted(self.ts, ton + 900)
            k = np.flatnonzero(self.P[a:b] >= lo) if d < 0 else np.flatnonzero(self.P[a:b] <= hi)
            if not len(k): continue
            k = a + int(k[0]); e = lo if d < 0 else hi; stop = hi + 2 if d < 0 else lo - 2
            later = sorted((q for q in self.zones if q[4] == d and q[5] > self.ts[k]), key=lambda q: q[5]); qi = 0
            r = dict(z=z, e=e, t_in=float(self.ts[k]), stop0=stop, path=[(float(self.ts[k]), stop)], best=0.0, open=True)
            for j in range(k, len(self.P)):
                while qi < len(later) and later[qi][5] <= self.ts[j]:
                    ns = later[qi][3] + 2 if d < 0 else later[qi][2] - 2; qi += 1
                    if (ns - stop) * d > 0: stop = ns; r['path'].append((float(self.ts[j]), stop))
                r['best'] = max(r['best'], d * (float(self.P[j]) - e))
                if d * (self.P[j] - stop) <= 0: r.update(open=False, t_out=float(self.ts[j]), p_out=stop); break
            else: r.update(t_out=float(self.ts[-1]), p_out=float(self.P[-1]))
            r['out'] = d * (r['p_out'] - e)
            out.append(r)
        return out
