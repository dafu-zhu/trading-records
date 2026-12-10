/* Interactive review charts: TradingView Lightweight Charts v5 in Tradesk's light theme.

   The page holds the library, then <script id="review-data" type="application/json"> with
     bars  : NQ 40-tick range bars, arrays by bar: t (chart time: open second, +1 where two open in the same second),
             r / e (real open / close, epoch s), o h l c, sp (speed at the close, pts/s over 10 s), sm (fastest second),
             up / dn (tick wiggles: new prices above / below the open), ru / rd (their 90 % mark over the last 20 bars)
     zones : [first bar, last bar, low, high, dir (+1 bull, -1 bear), formed at (epoch s)]
     m1    : 1-minute bars (t o h l c; v volume, bg big trades in the minute: for the 'act' pane);
             mmp: {i: minute index, v: MM Pressure $bn, e: its 15-min EMA};  fast: 1.5
   and one <div class="tchart" data-spec="{...}"> per chart:
     kind 'range' | 'day', from / to (bar indices of the first view), ref (zones formed after it get a dashed border),
     marks [{i, p, s: tu|td|x|X|d|o|star, c, tip, l?, href?}], lines [{pts: [[bar, price]], c, st?, w?, name?}],
     panes ['speed' | 'wick' | 'opt' | 'mmp' | 'act' (day charts)], smarks [{i, p, l}] (speed pane), vlines [bar], bands [[i0, i1, label]],
     opt {name, pts, peak}, nozones, nolevels.
   Optional data `levels`: [{p, c, name, st?, w?}] horizontal price levels with an axis label, drawn on every chart. */
(function () {
  'use strict'
  const LW = window.LightweightCharts
  const D = JSON.parse(document.getElementById('review-data').textContent)
  const PAL = { bg: '#ffffff', text: '#131722', dim: '#787b86', grid: '#f0f3fa', border: '#e0e3eb', up: '#089981',
    down: '#f23645', cross: '#9598a1', blue: '#2962ff', orange: '#f57c00', ink: '#131722', bull: '#089981', bear: '#9c27b0',
    purple: '#7e57c2', paleUp: '#a8dccf', paleDn: '#f8bcc2' }
  const FONT = '-apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, Ubuntu, sans-serif'
  const fmt = new Intl.DateTimeFormat('en-GB', { timeZone: 'America/New_York', hour: '2-digit', minute: '2-digit',
    second: '2-digit', hourCycle: 'h23' })
  const hms = (s) => fmt.format(new Date(s * 1000))
  const f2 = (v) => (v == null || Number.isNaN(v) ? '–' : v.toFixed(2))
  const sgn = (v, d = 2) => (v == null || Number.isNaN(v) ? '–' : (v >= 0 ? '+' : '−') + Math.abs(v).toFixed(d))

  /* ---------------------------------------------------------------- overlay: boxes, bands, vertical lines, marks */
  class Overlay {
    constructor() { this.boxes = []; this.bands = []; this.vlines = []; this.marks = [] }
    attached(p) { this.chart = p.chart; this.series = p.series; this.req = p.requestUpdate }
    detached() { this.req = null }
    x(i) { return this.chart.timeScale().logicalToCoordinate(i) }
    y(p) { return this.series.priceToCoordinate(p) }
    half() { const a = this.x(0), b = this.x(1); return a == null || b == null ? 3 : Math.abs(b - a) / 2 }
    paneViews() {
      const self = this
      return [
        { zOrder: () => 'bottom', renderer: () => ({ draw() {}, drawBackground(t) { self.back(t) } }) },
        { zOrder: () => 'top', renderer: () => ({ draw(t) { self.front(t) } }) },
      ]
    }
    back(target) {
      target.useMediaCoordinateSpace(({ context: c, mediaSize: m }) => {
        const h = this.half()
        for (const b of this.bands) {
          const x0 = this.x(b.i0), x1 = this.x(b.i1)
          if (x0 == null || x1 == null) continue
          c.fillStyle = '#eef0f4'; c.fillRect(x0 - h, 0, x1 - x0 + 2 * h, m.height)
          if (b.label) {
            c.font = `12px ${FONT}`; c.fillStyle = '#555b66'; c.textAlign = 'center'
            c.fillText(b.label, (x0 + x1) / 2, m.height - 8)
          }
        }
        for (const z of this.boxes) {
          const x0 = this.x(z.i0), x1 = this.x(z.i1), y0 = this.y(z.hi), y1 = this.y(z.lo)
          if (x0 == null || x1 == null || y0 == null || y1 == null) continue
          const col = z.dir > 0 ? PAL.bull : PAL.bear
          c.globalAlpha = 0.13; c.fillStyle = col; c.fillRect(x0 - h, y0, x1 - x0 + 2 * h, y1 - y0)
          c.globalAlpha = 0.9; c.strokeStyle = col; c.lineWidth = 1.2; c.setLineDash(z.later ? [5, 4] : [])
          c.strokeRect(x0 - h, y0, x1 - x0 + 2 * h, y1 - y0)
          c.setLineDash([]); c.globalAlpha = 1
        }
        for (const v of this.vlines) {
          const x = this.x(v.i)
          if (x == null) continue
          c.strokeStyle = PAL.ink; c.lineWidth = 1; c.setLineDash([2, 3])
          c.beginPath(); c.moveTo(x, 0); c.lineTo(x, m.height); c.stroke(); c.setLineDash([])
        }
      })
    }
    front(target) {
      target.useMediaCoordinateSpace(({ context: c }) => {
        for (const k of this.marks) {
          const x = this.x(k.i), y = this.y(k.p)
          if (x == null || y == null) continue
          drawMark(c, k.s, x, y, k.c, k.z || 1)
          if (k.l) label(c, k.l, x, y, k)
        }
      })
    }
    hit(px, py) {
      let best = null, bd = 14
      for (const k of this.marks) {
        if (!k.href) continue
        const x = this.x(k.i), y = this.y(k.p)
        if (x == null || y == null) continue
        const d = Math.hypot(x - px, y - py)
        if (d < bd) { bd = d; best = k }
      }
      return best
    }
  }

  function drawMark(c, s, x, y, col, z) {
    const r = 6.5 * z
    // white halo first, so a mark stays readable on candles and zone boxes
    c.save(); c.strokeStyle = '#ffffff'; c.fillStyle = '#ffffff'; c.lineJoin = 'round'
    path(c, s, x, y, r); c.lineWidth = s === 'X' ? 7 : s === 'x' || s === 'o' ? 5 : 3; c.stroke(); c.restore()
    c.fillStyle = col; c.strokeStyle = col; c.lineWidth = 2
    c.beginPath()
    if (s === 'tu') { c.moveTo(x, y); c.lineTo(x - r, y + 1.7 * r); c.lineTo(x + r, y + 1.7 * r); c.closePath(); c.fill() }
    else if (s === 'td') { c.moveTo(x, y); c.lineTo(x - r, y - 1.7 * r); c.lineTo(x + r, y - 1.7 * r); c.closePath(); c.fill() }
    else if (s === 'x') { c.lineWidth = 2.4; c.moveTo(x - r, y - r); c.lineTo(x + r, y + r); c.moveTo(x + r, y - r); c.lineTo(x - r, y + r); c.stroke() }
    else if (s === 'X') {
      c.lineWidth = 4; c.lineCap = 'round'
      c.moveTo(x - r, y - r); c.lineTo(x + r, y + r); c.moveTo(x + r, y - r); c.lineTo(x - r, y + r); c.stroke(); c.lineCap = 'butt'
    }
    else if (s === 'd') { c.moveTo(x, y - r * 1.2); c.lineTo(x + r, y); c.lineTo(x, y + r * 1.2); c.lineTo(x - r, y); c.closePath(); c.fill() }
    else if (s === 'o') { c.lineWidth = 2; c.arc(x, y, r, 0, 2 * Math.PI); c.stroke() }
    else if (s === 'star') {
      for (let j = 0; j < 10; j++) {
        const a = -Math.PI / 2 + j * Math.PI / 5, rr = j % 2 ? r * 0.6 : r * 1.5
        j ? c.lineTo(x + rr * Math.cos(a), y + rr * Math.sin(a)) : c.moveTo(x + rr * Math.cos(a), y + rr * Math.sin(a))
      }
      c.closePath(); c.fill()
    }
  }

  function path(c, s, x, y, r) {
    c.beginPath()
    if (s === 'tu') { c.moveTo(x, y); c.lineTo(x - r, y + 1.7 * r); c.lineTo(x + r, y + 1.7 * r); c.closePath() }
    else if (s === 'td') { c.moveTo(x, y); c.lineTo(x - r, y - 1.7 * r); c.lineTo(x + r, y - 1.7 * r); c.closePath() }
    else if (s === 'x' || s === 'X') { c.moveTo(x - r, y - r); c.lineTo(x + r, y + r); c.moveTo(x + r, y - r); c.lineTo(x - r, y + r) }
    else if (s === 'd') { c.moveTo(x, y - r * 1.2); c.lineTo(x + r, y); c.lineTo(x, y + r * 1.2); c.lineTo(x - r, y); c.closePath() }
    else if (s === 'o') { c.arc(x, y, r, 0, 2 * Math.PI) }
  }

  function label(c, text, x, y, k) {
    c.font = `bold 12px ${FONT}`
    const w = c.measureText(text).width + 8, h = 17
    const dx = k.dx ?? 10, dy = k.dy ?? -8
    const lx = dx < 0 ? x + dx - w : (k.center ? x - w / 2 : x + dx), ly = y + dy - h / 2
    c.globalAlpha = 0.9; c.fillStyle = '#ffffff'; c.fillRect(lx, ly, w, h); c.globalAlpha = 1
    c.fillStyle = k.c; c.textAlign = 'left'; c.textBaseline = 'middle'; c.fillText(text, lx + 4, ly + h / 2 + 0.5)
    c.textBaseline = 'alphabetic'
  }

  /* ---------------------------------------------------------------- one chart */
  function build(host, spec) {
    const day = spec.kind === 'day'
    const src = day ? D.m1 : D.bars
    const n = src.t.length
    const s0 = day ? 0 : Math.max(0, spec.from - 500), s1 = day ? n : Math.min(n, spec.to + 500)
    const idx = (i) => i - s0
    const real = new Map()
    for (let i = s0; i < s1; i++) real.set(src.t[i], day ? src.t[i] : src.r[i])
    const tOf = (t) => real.get(t) ?? t

    const box = document.createElement('div'); box.className = 'tc-box'; host.appendChild(box)
    const chart = LW.createChart(box, {
      autoSize: true,
      layout: { background: { type: LW.ColorType.Solid, color: PAL.bg }, textColor: PAL.text, fontSize: 12, fontFamily: FONT,
        attributionLogo: false, panes: { separatorColor: PAL.border, separatorHoverColor: 'rgba(41,98,255,0.15)' } },
      grid: { vertLines: { color: PAL.grid }, horzLines: { color: PAL.grid } },
      crosshair: { mode: LW.CrosshairMode.Normal,
        vertLine: { color: PAL.cross, style: LW.LineStyle.Dashed, labelBackgroundColor: PAL.ink },
        horzLine: { color: PAL.cross, style: LW.LineStyle.Dashed, labelBackgroundColor: PAL.ink } },
      rightPriceScale: { borderColor: PAL.border, minimumWidth: 72 },
      timeScale: { borderColor: PAL.border, timeVisible: true, secondsVisible: !day, rightOffset: 2, barSpacing: 7,
        tickMarkFormatter: (t) => hms(tOf(t)).slice(0, day ? 5 : 8) },
      localization: { timeFormatter: (t) => hms(tOf(t)) + ' ET' },
      handleScroll: { mouseWheel: false, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
      handleScale: { mouseWheel: false, pinch: true, axisPressedMouseMove: true, axisDoubleClickReset: true },
    })

    // ---- price pane
    const candles = []
    for (let i = s0; i < s1; i++) candles.push({ time: src.t[i], open: src.o[i], high: src.h[i], low: src.l[i], close: src.c[i] })
    const main = chart.addSeries(LW.CandlestickSeries, { upColor: PAL.up, downColor: PAL.down, borderUpColor: PAL.up,
      borderDownColor: PAL.down, wickUpColor: PAL.up, wickDownColor: PAL.down, priceLineVisible: false, lastValueVisible: false,
      priceFormat: { type: 'price', precision: 2, minMove: 0.25 } })
    main.setData(candles)
    const ov = new Overlay()
    if (!day && !spec.nozones) {
      for (const z of D.zones) {
        const [i0, i1, lo, hi, dir, ton] = z
        if (i1 < s0 || i0 >= s1) continue
        ov.boxes.push({ i0: idx(Math.max(i0, s0)), i1: idx(Math.min(i1, s1 - 1)), lo, hi, dir, later: ton > spec.ref, ton })
      }
    }
    for (const b of spec.bands || []) ov.bands.push({ i0: idx(b[0]), i1: idx(b[1]), label: b[2] })
    for (const k of spec.marks || []) ov.marks.push({ ...k, i: idx(k.i) })
    for (const v of spec.vlines || []) ov.vlines.push({ i: idx(v) })
    main.attachPrimitive(ov)
    if (!spec.nolevels) for (const lv of D.levels || []) main.createPriceLine({ price: lv.p, color: lv.c, lineWidth: lv.w || 1,
      lineStyle: lv.st ?? LW.LineStyle.Dashed, axisLabelVisible: true, title: lv.name })
    const lineSeries = []
    for (const ln of spec.lines || []) {
      const s = chart.addSeries(LW.LineSeries, { color: ln.c, lineWidth: ln.w || 2, lineStyle: ln.st || 0,
        lineType: ln.step === false ? 0 : 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false,
        priceFormat: { type: 'price', precision: 2, minMove: 0.25 } })
      s.setData(ln.pts.filter((q) => q[0] >= s0 && q[0] < s1).map((q) => ({ time: src.t[q[0]], value: q[1] })))
      lineSeries.push({ s, ln })
    }

    // ---- lower panes
    const panes = []
    let pi = 0
    for (const kind of spec.panes || []) {
      pi += 1
      const p = { kind, idx: pi }
      if (kind === 'speed') {
        const s = chart.addSeries(LW.HistogramSeries, { priceLineVisible: false, lastValueVisible: false,
          priceFormat: { type: 'price', precision: 1, minMove: 0.1 } }, pi)
        const data = []
        for (let i = s0; i < s1; i++) {
          const v = D.bars.sp[i]
          data.push(v == null ? { time: src.t[i] } : { time: src.t[i], value: v, color: v >= 0 ? PAL.up : PAL.down })
        }
        s.setData(data)
        for (const y of [D.fast, -D.fast]) s.createPriceLine({ price: y, color: '#9aa0aa', lineWidth: 1, lineStyle: LW.LineStyle.Dashed,
          axisLabelVisible: true, title: 'fast' })
        const o2 = new Overlay()
        for (const k of spec.smarks || []) o2.marks.push({ s: 'X', c: PAL.ink, i: idx(k.i), p: k.p, l: k.l, z: 0.8 })
        s.attachPrimitive(o2)
        p.series = [s]
      } else if (kind === 'wick') {
        const up = chart.addSeries(LW.HistogramSeries, { priceLineVisible: false, lastValueVisible: false,
          priceFormat: { type: 'price', precision: 0, minMove: 1 } }, pi)
        const dn = chart.addSeries(LW.HistogramSeries, { priceLineVisible: false, lastValueVisible: false,
          priceFormat: { type: 'price', precision: 0, minMove: 1 } }, pi)
        const ru = chart.addSeries(LW.LineSeries, { color: '#555b66', lineWidth: 1, lineStyle: LW.LineStyle.Dashed, lineType: 1,
          priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false }, pi)
        const rd = chart.addSeries(LW.LineSeries, { color: '#555b66', lineWidth: 1, lineStyle: LW.LineStyle.Dashed, lineType: 1,
          priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false }, pi)
        const B = D.bars, du = [], dd = [], lu = [], ld = []
        for (let i = s0; i < s1; i++) {
          const t = src.t[i]
          du.push({ time: t, value: B.up[i], color: B.up[i] > (B.ru[i] ?? 1e9) ? PAL.up : PAL.paleUp })
          dd.push({ time: t, value: -B.dn[i], color: B.dn[i] > (B.rd[i] ?? 1e9) ? PAL.down : PAL.paleDn })
          lu.push(B.ru[i] == null ? { time: t } : { time: t, value: B.ru[i] })
          ld.push(B.rd[i] == null ? { time: t } : { time: t, value: -B.rd[i] })
        }
        up.setData(du); dn.setData(dd); ru.setData(lu); rd.setData(ld)
        const o3 = new Overlay()
        for (const v of spec.vlines || []) o3.vlines.push({ i: idx(v) })
        up.attachPrimitive(o3)
        p.series = [up, dn]
      } else if (kind === 'opt') {
        const s = chart.addSeries(LW.LineSeries, { color: PAL.purple, lineWidth: 2, lineType: 0, priceLineVisible: false,
          lastValueVisible: false, priceFormat: { type: 'price', precision: 2, minMove: 0.01 } }, pi)
        const o = spec.opt
        s.setData(o.pts.filter((q) => q[0] >= s0 && q[0] < s1).map((q) => ({ time: src.t[q[0]], value: q[1] })))
        const o4 = new Overlay()
        o4.marks.push({ s: 'star', c: PAL.purple, i: idx(o.peak[0]), p: o.peak[1], l: `peak ${o.peak[1].toFixed(2)}`, z: 0.9 })
        s.attachPrimitive(o4)
        p.series = [s]; p.optMap = new Map(o.pts.map((q) => [q[0], q[1]]))
      } else if (kind === 'act') {
        const s = chart.addSeries(LW.HistogramSeries, { priceLineVisible: false, lastValueVisible: false,
          priceFormat: { type: 'volume' } }, pi)
        s.setData(D.m1.t.map((t, i) => ({ time: t, value: D.m1.v[i], color: D.m1.bg[i] ? '#4a5a82' : '#c5cde0' })))
        p.series = [s]
      } else if (kind === 'mmp') {
        const a = chart.addSeries(LW.LineSeries, { color: PAL.purple, lineWidth: 2, priceLineVisible: false, lastValueVisible: false,
          priceFormat: { type: 'price', precision: 2, minMove: 0.01 } }, pi)
        const e = chart.addSeries(LW.LineSeries, { color: '#ff9800', lineWidth: 1, lineStyle: LW.LineStyle.Dashed,
          priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false }, pi)
        a.setData(D.mmp.i.map((i, j) => ({ time: D.m1.t[i], value: D.mmp.v[j] })))
        e.setData(D.mmp.i.map((i, j) => ({ time: D.m1.t[i], value: D.mmp.e[j] })))
        a.createPriceLine({ price: 0, color: '#c9ccd3', lineWidth: 1, lineStyle: LW.LineStyle.Solid, axisLabelVisible: false })
        p.series = [a, e]; p.mmpAt = new Map(D.mmp.i.map((i, j) => [i, j]))
      }
      panes.push(p)
    }
    const allPanes = chart.panes()
    allPanes[0].setStretchFactor(day ? 3 : 3)
    for (let j = 1; j < allPanes.length; j++) allPanes[j].setStretchFactor(spec.panes[j - 1] === 'opt' ? 1.2 : 1)

    // ---- legends (one per pane, top-left, like Tradesk)
    const legs = [mkLegend(box)]
    for (let j = 0; j < panes.length; j++) legs.push(mkLegend(box))
    function placeLegends() {
      let top = 0
      for (let j = 0; j < allPanes.length; j++) { legs[j].style.top = top + 4 + 'px'; top += allPanes[j].getHeight() + 1 }
    }
    const hint = document.createElement('div'); hint.className = 'tc-hint'; hint.textContent = 'click, then scroll to zoom'
    box.appendChild(hint)
    const reset = document.createElement('button'); reset.className = 'tc-reset'; reset.title = 'Reset view'; reset.textContent = '⟲'
    box.appendChild(reset)

    const ohlc = (i) => {
      const up = src.c[i] >= src.o[i], col = up ? PAL.up : PAL.down
      const v = (k, x) => `<span class="tc-k">${k}</span><span style="color:${col}">${f2(x)}</span>`
      return `${v('O', src.o[i])} ${v('H', src.h[i])} ${v('L', src.l[i])} ${v('C', src.c[i])}`
    }
    function render(i, price) {
      if (i == null || i < s0 || i >= s1) i = Math.min(s1 - 1, spec.to)
      const tm = day ? hms(src.t[i]).slice(0, 5) : `${hms(src.r[i])} → ${hms(src.e[i])}`
      let html = `<div><b>${day ? 'NQ · 1 min' : 'NQ · 40-tick range'}</b> <span class="tc-t">${tm} ET</span> ${ohlc(i)}</div>`
      const ev = []
      for (const k of spec.marks || []) if (k.tip && k.i === i) ev.push(`<span style="color:${k.c}">${k.tip}</span>`)
      for (const { s, ln } of lineSeries) {
        if (!ln.name) continue
        const pt = stepAt(ln.pts, i)
        if (pt != null) ev.push(`<span style="color:${ln.c}">${ln.name} ${f2(pt)}</span>`)
      }
      if (price != null) for (const z of ov.boxes) {
        if (idx(i) >= z.i0 && idx(i) <= z.i1 && price >= z.lo && price <= z.hi)
          ev.push(`<span style="color:${z.dir > 0 ? PAL.bull : PAL.bear}">${z.dir > 0 ? 'bull' : 'bear'} zone ${f2(z.lo)}–${f2(z.hi)}, formed ${hms(z.ton)}</span>`)
      }
      if (ev.length) html += `<div class="tc-ev">${ev.join(' · ')}</div>`
      legs[0].innerHTML = html
      panes.forEach((p, j) => {
        const L = legs[j + 1], B = D.bars
        if (p.kind === 'speed') {
          L.innerHTML = `<b>Price speed</b> <span class="tc-k">pts/s, last 10 s</span> ${num(B.sp[i])} <span class="tc-k">fastest second</span> ${num(B.sm[i])}`
        } else if (p.kind === 'wick') {
          const du = B.up[i] > (B.ru[i] ?? 1e9), dd = B.dn[i] > (B.rd[i] ?? 1e9)
          L.innerHTML = `<b>Tick wiggles</b> <span class="tc-k">top</span> <span style="color:${PAL.up}">${B.up[i]}${du ? ' ●' : ''}</span>` +
            ` <span class="tc-k">bottom</span> <span style="color:${PAL.down}">${B.dn[i]}${dd ? ' ●' : ''}</span>` +
            ` <span class="tc-k">line (90 % of the last 20 bars)</span> ${B.ru[i] ?? '–'} / ${B.rd[i] ?? '–'}`
        } else if (p.kind === 'opt') {
          const v = stepAt(spec.opt.pts, i)
          L.innerHTML = `<b>${spec.opt.name}</b> <span class="tc-k">last print</span> ${f2(v)}`
        } else if (p.kind === 'act') {
          L.innerHTML = `<b>NQ volume</b> <span class="tc-k">contracts in the minute</span> ${D.m1.v[i].toLocaleString('en-US')}` +
            ` <span class="tc-k">big trades (40+)</span> ${D.m1.bg[i]}`
        } else if (p.kind === 'mmp') {
          const j2 = p.mmpAt.get(i)
          L.innerHTML = `<b>MM Pressure</b> <span class="tc-k">SPX 0DTE, $ bn</span> <span style="color:${PAL.purple}">${j2 == null ? '–' : D.mmp.v[j2].toFixed(2)}</span>` +
            ` <span class="tc-k">15-min average</span> <span style="color:#ff9800">${j2 == null ? '–' : D.mmp.e[j2].toFixed(2)}</span>`
        }
      })
      placeLegends()
    }
    const num = (v) => `<span style="color:${v == null ? PAL.dim : v >= 0 ? PAL.up : PAL.down}">${sgn(v)}</span>`
    function stepAt(pts, i) {
      let v = null
      for (const q of pts) { if (q[0] <= i) v = q[1]; else break }
      if (!pts.length || i < pts[0][0] || i > pts[pts.length - 1][0]) return null
      return v
    }

    chart.subscribeCrosshairMove((param) => {
      const i = param.logical == null || param.point == null ? null : Math.round(param.logical) + s0
      const price = param.point && (param.paneIndex ?? 0) === 0 ? main.coordinateToPrice(param.point.y) : null
      render(i, price)
      const k = param.point && (param.paneIndex ?? 0) === 0 ? ov.hit(param.point.x, param.point.y) : null
      box.style.cursor = k ? 'pointer' : ''
    })
    chart.subscribeClick((param) => {
      if (!param.point || (param.paneIndex ?? 0) !== 0) return
      const k = ov.hit(param.point.x, param.point.y)
      if (k) location.hash = k.href
    })

    // ---- view: initial window, reset, wheel only after a click (the page scrolls otherwise)
    const view = { from: idx(spec.from) - 1, to: idx(spec.to) + 2 }
    const resetView = () => {
      chart.timeScale().setVisibleLogicalRange(view)
      for (let j = 0; j < allPanes.length; j++) chart.priceScale('right', j).applyOptions({ autoScale: true })
    }
    resetView()
    reset.addEventListener('click', (e) => { e.stopPropagation(); resetView() })
    const wheel = (on) => {
      chart.applyOptions({ handleScroll: { mouseWheel: on }, handleScale: { mouseWheel: on } })
      box.classList.toggle('tc-active', on)
    }
    box.addEventListener('pointerdown', () => wheel(true))
    box.addEventListener('mouseleave', () => { wheel(false); render(null, null) })
    render(null, null)
    new ResizeObserver(() => placeLegends()).observe(box)
  }

  function mkLegend(box) {
    const d = document.createElement('div'); d.className = 'tc-leg'; box.appendChild(d); return d
  }

  /* ---------------------------------------------------------------- lazy start: build a chart when it comes near */
  const io = new IntersectionObserver((es) => {
    for (const e of es) {
      if (!e.isIntersecting || e.target.dataset.built) continue
      e.target.dataset.built = '1'
      io.unobserve(e.target)
      build(e.target, JSON.parse(e.target.dataset.spec))
    }
  }, { rootMargin: '800px 0px' })
  document.querySelectorAll('.tchart').forEach((el) => io.observe(el))
})()
