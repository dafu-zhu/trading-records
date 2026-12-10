"""Build pages/trade-review-<day>.html from src/<day>/body.html and src/<day>/notes.json:
`python page.py 2026-12-10`. See README.md here for the two source files."""
import html, json, os, re, sys
from core import Day, ROOT, hms

BLUE, ORANGE, INK = '#2962ff', '#f57c00', '#131722'
COL = dict(blue=BLUE, orange=ORANGE, ink=INK)
MINUS = '−'
sg = lambda v: ('+' if v >= 0 else MINUS) + f'{abs(v):.2f}'
usd = lambda v: ('+' if v > 0 else MINUS if v < 0 else '') + f'${abs(v):.0f}'
p2 = lambda v: f'{v:.2f}'
ICON = dict(
    up='<svg width="14" height="14"><path d="M7 1 L13 12 L1 12 Z" fill="{c}"/></svg>',
    dn='<svg width="14" height="14"><path d="M7 13 L13 2 L1 2 Z" fill="{c}"/></svg>',
    x='<svg width="14" height="14"><path d="M2 2 L12 12 M12 2 L2 12" stroke="{c}" stroke-width="2.4"/></svg>',
    X='<svg width="14" height="14"><path d="M2 2 L12 12 M12 2 L2 12" stroke="{c}" stroke-width="3.6" stroke-linecap="round"/></svg>',
    o='<svg width="14" height="14"><circle cx="7" cy="7" r="5.5" fill="none" stroke="{c}" stroke-width="2"/></svg>',
    d='<svg width="14" height="14"><path d="M7 0 L13 7 L7 14 L1 7 Z" fill="{c}"/></svg>',
    line='<svg width="22" height="14"><path d="M0 7 H22" stroke="{c}" stroke-width="2.4"/></svg>',
    dash='<svg width="22" height="14"><path d="M0 7 H22" stroke="{c}" stroke-width="2.4" stroke-dasharray="5 3"/></svg>',
    thin='<svg width="22" height="14"><path d="M0 7 H22" stroke="{c}" stroke-width="1.2" stroke-dasharray="4 3"/></svg>',
    vl='<svg width="14" height="14"><path d="M7 0 V14" stroke="{c}" stroke-width="1.2" stroke-dasharray="2 3"/></svg>',
    box='<svg width="18" height="14"><rect x="1" y="2" width="16" height="10" fill="{c}22" stroke="{c}" stroke-width="1.4"/></svg>',
    later='<svg width="18" height="14"><rect x="1" y="2" width="16" height="10" fill="none" stroke="#777" stroke-width="1.4" stroke-dasharray="3 2"/></svg>',
    vol='<svg width="18" height="14"><rect x="3" y="2" width="5" height="12" fill="#4a5a82"/><rect x="10" y="6" width="5" height="8" fill="#c5cde0"/></svg>')
key = lambda items: '<div class="tc-key">' + ''.join(f'<span>{ICON[k].format(c=COL.get(c, c))}{t}</span>' for k, c, t in items) + '</div>'
chart = lambda spec, h=600: f'<div class="tchart" style="height:{h}px" data-spec=\'{html.escape(json.dumps(spec, ensure_ascii=True), quote=True)}\'></div>'
ZKEY = [('box', '#089981', 'bull zone'), ('box', '#9c27b0', 'bear zone'), ('later', '', 'zone formed after the entry')]


def main(day):
    D = Day(day); T, Y = D.trades, D.Y
    src = os.path.join(ROOT, 'src', day)
    N = json.load(open(os.path.join(src, 'notes.json')))
    pd = D.prev[5:]
    levels = [dict(p=Y['high'], c='#787b86', name=f'{pd} high'), dict(p=Y['vah'], c='#f7a600', name=f'{pd} VAH', w=2), dict(p=Y['poc'], c='#f7a600', name=f'{pd} POC'),
              dict(p=Y['val'], c='#f7a600', name=f'{pd} VAL', w=2), dict(p=Y['low'], c='#787b86', name=f'{pd} low')]
    LVKEY = [('dash', '#f7a600', f'{pd} value area: VAH, POC, VAL'), ('thin', '#787b86', f'{pd} high and low')]

    def steps(pts, b0, b1):
        out = {}
        for t, v in pts: out[min(max(D.bar(t), b0), b1)] = v
        if out: out.setdefault(b1, list(out.values())[-1])
        return [[k, out[k]] for k in sorted(out)]

    def section(r):
        n, side, note = r['n'], r['side'], N['trades'][str(r['n'])]
        b0, b1 = D.bar(r['t0']), D.bar(r['t1']); first = b0; better = note.get('better')
        marks = [dict(i=b0, p=r['p0'], s='tu' if side > 0 else 'td', c=BLUE, tip=f"{'▲' if side > 0 else '▼'} your entry {p2(r['p0'])} at {hms(r['t0'])}"),
                 dict(i=b1, p=r['p1'], s='x', c=BLUE, tip=f"✕ your exit {p2(r['p1'])} at {hms(r['t1'])} ({sg(r['pts'])})")]
        ks = [('up' if side > 0 else 'dn', BLUE, 'your entry'), ('x', BLUE, 'your exit')]
        if r['best'] > 0 and r['best'] - r['pts'] >= 8:
            marks.append(dict(i=D.bar(r['tbest']), p=r['pbest'], s='o', c=BLUE, tip=f"○ best open profit {sg(r['best'])} at {hms(r['tbest'])} ({p2(r['pbest'])})"))
            ks.append(('o', BLUE, 'best open profit'))
        if isinstance(better, dict):
            bt = D.clock(better['t']); first = min(first, D.bar(bt))
            marks.append(dict(i=D.bar(bt), p=better['p'], s='d', c=INK, tip=f"◆ better entry {p2(better['p'])} at {better['t']}", l='better entry'))
            ks.append(('d', INK, 'better entry'))
        lines = []
        if (sl := steps(r['sl'], b0, b1)): lines.append(dict(pts=sl, c=ORANGE, name='your stop')); ks.append(('line', ORANGE, 'your stop'))
        if (tp := steps(r['tp'], b0, b1)): lines.append(dict(pts=tp, c=BLUE, st=2, name='your take-profit')); ks.append(('dash', BLUE, 'your take-profit'))
        spec = {'kind': 'range', 'from': max(first - 36, 0), 'to': min(b1 + 34, D.nb - 1), 'ref': r['t0'], 'marks': marks, 'lines': lines, 'panes': ['speed', 'wick'], 'smarks': []}
        li = [f"<li><b>Enter? {note['enter']}</b> {note['why']}</li>"]
        if better: li.append(f"<li><b>Better:</b> {better['text'] if isinstance(better, dict) else better}</li>")
        li.append(f"<li><b>Exit:</b> {note['exit']}</li>")
        return (f'<section id="t{n}"><h3>#{n} · {"Long" if side > 0 else "Short"} · {hms(r["t0"])} · {usd(r["usd"])}</h3>'
                + key(ks + LVKEY + ZKEY) + chart(spec) + '<ol>' + ''.join(li) + '</ol></section>')

    # the day chart: one numbered mark per trade (a second mark of the same side within two minutes goes further out)
    dm, last, lastdy = [], {1: -99, -1: -99}, {1: 0, -1: 0}
    for r in T:
        i, s = D.minute(r['t0']), r['side']; base = 22 if s > 0 else -22
        dy = base * (2 if i - last[s] <= 2 and abs(lastdy[s]) == 22 else 1); last[s], lastdy[s] = i, dy
        dm.append(dict(i=i, p=r['p0'], s='tu' if s > 0 else 'td', c=BLUE if r['usd'] > 0 else ORANGE, z=0.75, l=str(r['n']), center=True, dy=dy,
                       href=f"#t{r['n']}", tip=f"#{r['n']} {'long' if s > 0 else 'short'} {hms(r['t0'])} {usd(r['usd'])} (click to open)"))
    dd = N.get('day', {})
    for m in dd.get('marks', []): dm.append({**{k: v for k, v in m.items() if k != 't'}, 'i': D.minute(D.clock(m['t'])), 'c': COL.get(m.get('c'), m.get('c', INK))})
    day_spec = {'kind': 'day', 'from': D.minute(D.clock(dd.get('from', '09:25:00'))), 'to': len(D.m1['t']) - 1, 'marks': dm,
                'vlines': [D.minute(D.clock(t)) for t in dd.get('vlines', [])], 'panes': ['act']}
    day_key = key([('up', BLUE, 'your trade, won'), ('up', ORANGE, 'your trade, lost')] + [tuple(k) for k in dd.get('key', [])] + LVKEY
                  + [('vol', '', 'volume: dark = a minute with a big trade (40+ contracts)')])

    # extra range charts (missed trades): times as HH:MM:SS, pad = bars before / after
    def extra(c):
        b0, b1 = D.bar(D.clock(c['from'])), D.bar(D.clock(c['to'])); pad = c.get('pad', [36, 20])
        marks = [{**{k: v for k, v in m.items() if k != 't'}, 'i': D.bar(D.clock(m['t'])), 'c': COL.get(m.get('c'), m.get('c', INK))} for m in c.get('marks', [])]
        lines = [{**ln, 'c': COL.get(ln['c'], ln['c']), 'pts': steps([(D.clock(t), v) for t, v in ln['pts']], b0, b1)} for ln in c.get('lines', [])]
        spec = {'kind': 'range', 'from': max(b0 - pad[0], 0), 'to': min(b1 + pad[1], D.nb - 1), 'ref': D.clock(c.get('ref', c['from'])), 'marks': marks, 'lines': lines,
                'panes': ['speed', 'wick'], 'smarks': []}
        return key([tuple(k) for k in c.get('key', [])] + LVKEY + ZKEY) + chart(spec)

    body = open(os.path.join(src, 'body.html')).read()
    body = body.replace('{{DAYKEY}}', day_key).replace('{{DAYCHART}}', chart(day_spec, 620)).replace('{{TRADES}}', ''.join(section(r) for r in T))
    for name, c in N.get('charts', {}).items(): body = body.replace('{{%s}}' % name, extra(c))
    left = re.findall(r'\{\{\w+\}\}', body)
    if left: sys.exit(f'placeholders without a chart: {left}')

    tools = os.path.join(ROOT, 'tools')
    data = dict(bars=D.bars, zones=D.zones, m1=D.m1, fast=1.5, levels=levels)
    page = (open(os.path.join(tools, 'review', 'head.html')).read().replace('{{DAY}}', day) + body
            + '\n<footer>Charts: <a href="https://www.tradingview.com/lightweight-charts/" style="color:inherit">TradingView Lightweight Charts™</a></footer>\n'
            + '<script>' + open(os.path.join(tools, 'lightweight-charts.js')).read() + '</script>\n<script id="review-data" type="application/json">'
            + json.dumps(data, separators=(',', ':')).replace('</', '<\\/') + '</script>\n<script>' + open(os.path.join(tools, 'review-charts.js')).read() + '</script>\n</body></html>\n')
    out = os.path.join(ROOT, 'pages', f'trade-review-{day}.html')
    open(out, 'w').write(page); print(out, len(page))

if __name__ == '__main__':
    main(sys.argv[1])
