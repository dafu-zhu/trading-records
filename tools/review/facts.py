"""Print the facts a review is written from: `python facts.py 2026-12-10`.
The day against the previous day's value area, five-minute path, swings, every trade with its context and what NQ did
after the exit, totals by direction / exit / order of trades, and each zone retest with a trailed stop."""
import sys
import numpy as np
from core import Day, hms

def main(day):
    D = Day(day); Y, T, P, ts = D.Y, D.trades, D.P, D.ts
    o930, end = D.at(9, 30), float(ts[-1])
    print(f'== {day}; previous day {D.prev}: VAH {Y["vah"]} POC {Y["poc"]} VAL {Y["val"]} high {Y["high"]} low {Y["low"]} close {Y["close"]}')
    print(f'open {D.price(o930 + 0.5)}  data ends {hms(end)} at {P[-1]}  bars {D.nb}  zones {len(D.zones)}')
    i0 = np.searchsorted(ts, o930)
    for name in ('val', 'poc', 'vah', 'high', 'low'):
        k = np.flatnonzero(P[i0:] > Y[name])
        print(f'  above {name:4} {Y[name]}: first {hms(ts[i0 + k[0]]) if len(k) else "-"}  last {hms(ts[i0 + k[-1]]) if len(k) else "-"}')
    print('== five minutes: open high low close volume delta big fast-seconds')
    t = o930
    while t < end:
        hi, _, lo, _ = D.span(t, min(t + 300, end)); v, d = D.volume(t, t + 300)
        print(' ', hms(t), D.price(t + 0.5), hi, lo, D.price(min(t + 300, end)), v, d, D.bigs(t, t + 300), D.fast_seconds(t, t + 300)); t += 300
    print('== swings (60 points)')
    piv, d, hi_i, lo_i = [], 0, i0, i0
    for k in range(i0, len(P)):
        if P[k] > P[hi_i]: hi_i = k
        if P[k] < P[lo_i]: lo_i = k
        if d >= 0 and P[hi_i] - P[k] >= 60: piv.append(f'H {hms(ts[hi_i])} {P[hi_i]}'); d = -1; lo_i = k
        elif d <= 0 and P[k] - P[lo_i] >= 60: piv.append(f'L {hms(ts[lo_i])} {P[lo_i]}'); d = 1; hi_i = k
    print(' ', ' | '.join(piv))
    print('== trades')
    cum = 0
    for i, r in enumerate(T):
        cum += r['usd']; t0 = r['t0']
        hi10, _, lo10, _ = D.span(t0 - 600, t0); hi5, thi, lo5, tlo = D.span(r['t1'], min(r['t1'] + 300, end))
        gap = f"{t0 - T[i - 1]['t1']:.0f}s after #{i}" if i else ''
        print(f"#{r['n']} {'LONG' if r['side'] > 0 else 'SHORT'} {hms(t0)}-{hms(r['t1'])} {r['held']:.0f}s NQ {r['p0']} -> {r['p1']} {r['pts']:+.2f} pts ${r['usd']:+.0f} (cum {cum:+.0f}) "
              f"best {r['best']:+.2f} at {hms(r['tbest'])} worst {r['worst']:+.2f} | {r['by_in']} / {r['by_out']} x{r['qty']:.0f} option {r['avg_in']} -> {r['avg_out']} {gap}")
        print(f"   before: 1m {r['p0'] - D.price(t0 - 60):+.2f} 5m {r['p0'] - D.price(t0 - 300):+.2f} 10m range {lo10}-{hi10} | after 5m: high {hi5} {hms(thi)} low {lo5} {hms(tlo)}")
        print('   stop', [(hms(a), b) for a, b in r['sl']], 'take-profit', [(hms(a), b) for a, b in r['tp']])
        print('   zones', [(('bull' if z[4] > 0 else 'bear'), z[2], z[3], hms(z[5])) for z in D.zones_at(t0)])
    f = lambda rs: f"{len(rs)} trades ${sum(r['usd'] for r in rs):+.0f} {sum(r['pts'] for r in rs):+.2f} pts {sum(1 for r in rs if r['usd'] > 0)} wins"
    usd = np.array([r['usd'] for r in T]); c = np.cumsum(usd); k = int(c.argmax())
    print('== totals'); print('  all', f(T), '| best moment', c[k], 'after #', k + 1, '| after it', f(T[k + 1:]))
    print('  longs', f([r for r in T if r['side'] > 0]), '| shorts', f([r for r in T if r['side'] < 0]))
    for name in ('SL', 'TP', 'Panel'): print('  closed by', name, f([r for r in T if name in r['by_out']]))
    held = [r['held'] for r in T]; print('  hold: median', round(float(np.median(held))), 's, longest', round(max(held)), 's; before / after the best moment', np.median(held[:k + 1]), np.median(held[k + 1:] or [0]))
    A = np.vstack([np.ones(len(T)), [r['pts'] for r in T]]).T; a, b = np.linalg.lstsq(A, usd, rcond=None)[0]; print(f'  $ = {a:.2f} + {b:.2f} x NQ points')
    for i in range(1, len(T)):
        p, r = T[i - 1], T[i]
        print(f"  #{r['n']} after a {'win' if p['usd'] > 0 else 'loss'}: {'flip' if p['side'] != r['side'] else 'same side'} ${r['usd']:+.0f}")
    print('== zone retests from 09:30 (stop 2 points beyond the zone, trailed behind new zones)')
    busy = lambda t: any(r['t0'] - 1 <= t <= r['t1'] + 1 for r in T)
    for r in D.retests(o930):
        z = r['z']
        print(f"  {'bull' if z[4] > 0 else 'bear'} {z[2]}-{z[3]} formed {hms(z[5])} retest {hms(r['t_in'])} at {r['e']} stop {r['stop0']} -> {r['out']:+.2f} at {hms(r['t_out'])} "
              f"best {r['best']:+.2f} {'in a trade' if busy(r['t_in']) else 'flat'}{' (still open)' if r['open'] else ''} path {[(hms(a), b) for a, b in r['path']]}")

if __name__ == '__main__':
    main(sys.argv[1])
