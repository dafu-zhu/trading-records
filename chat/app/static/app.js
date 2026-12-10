// The mentor chat: a list of chats, one thread, answers streamed from /api/chats/<id>/stream.
const $ = id => document.getElementById(id)
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e }
const IDEAS = ["Review today's trades", 'Which trade today was my best decision?', 'What did I miss today?',
  'Were my late trades psychology or practice?', 'How does the trigger engine move my stop?']
let current = null, busy = false, reader = null

async function api(path, opts = {}) {
  if (opts.raw) delete opts.raw
  else if (opts.body) { opts.method = opts.method || 'POST'; opts.headers = { 'Content-Type': 'application/json' }; opts.body = JSON.stringify(opts.body) }
  const r = await fetch(path, opts)
  if (r.status === 401) { location = '/login'; throw new Error('signed out') }
  return r
}

// ---- markdown (escaped first: the model's text never becomes markup of its own)
const esc = s => s.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
function inline(s) {
  const codes = []
  s = esc(s).replace(/`([^`]+)`/g, (_, c) => { codes.push(c); return `\u0000${codes.length - 1}\u0000` })
  s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>').replace(/(^|[\s(])\*([^*\s][^*]*)\*/g, '$1<em>$2</em>')
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
  return s.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${codes[i]}</code>`)
}
function markdown(src) {
  const L = src.split('\n'), out = []
  const cells = r => r.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim())
  for (let i = 0; i < L.length;) {
    const l = L[i]
    if (/^```/.test(l)) {
      const code = []; i++
      while (i < L.length && !/^```/.test(L[i])) code.push(L[i++])
      const closed = i < L.length; i++
      if (/^```chart\b/.test(l)) out.push(`<div class="chart" data-spec="${closed ? esc(code.join('\n')) : ''}"></div>`)
      else out.push(`<pre><code>${esc(code.join('\n'))}</code></pre>`)
    } else if (/^\s*\|.*\|\s*$/.test(l) && /^\s*\|?[\s:|-]+\|[\s:|-]*$/.test(L[i + 1] || '')) {
      const head = cells(l), rows = []; i += 2
      while (i < L.length && /^\s*\|.*\|\s*$/.test(L[i])) rows.push(cells(L[i++]))
      out.push(`<div class="table"><table><thead><tr>${head.map(c => `<th>${inline(c)}</th>`).join('')}</tr></thead><tbody>${
        rows.map(r => `<tr>${r.map(c => `<td>${inline(c)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`)
    } else if (/^#{1,6}\s/.test(l)) {
      const n = Math.min(3, l.match(/^#+/)[0].length); out.push(`<h${n}>${inline(l.replace(/^#+\s*/, ''))}</h${n}>`); i++
    } else if (/^\s*([-*_])\s*\1\s*\1[\s\1]*$/.test(l)) { out.push('<hr>'); i++
    } else if (/^>\s?/.test(l)) {
      const q = []; while (i < L.length && /^>\s?/.test(L[i])) q.push(L[i++].replace(/^>\s?/, ''))
      out.push(`<blockquote>${markdown(q.join('\n'))}</blockquote>`)
    } else if (/^\s*([-*+]|\d+[.)])\s+/.test(l)) {
      const ordered = /^\s*\d/.test(l), items = []
      while (i < L.length && (/^\s*([-*+]|\d+[.)])\s+/.test(L[i]) || (/^\s{2,}\S/.test(L[i]) && items.length))) {
        if (/^\s*([-*+]|\d+[.)])\s+/.test(L[i])) items.push(L[i].replace(/^\s*([-*+]|\d+[.)])\s+/, '')); else items[items.length - 1] += ' ' + L[i].trim()
        i++
      }
      out.push(`<${ordered ? 'ol' : 'ul'}>${items.map(x => `<li>${inline(x)}</li>`).join('')}</${ordered ? 'ol' : 'ul'}>`)
    } else if (!l.trim()) { i++
    } else {
      const p = []
      while (i < L.length && L[i].trim() && !/^(```|#{1,6}\s|>\s?|\s*([-*+]|\d+[.)])\s+)/.test(L[i]) && !(/^\s*\|.*\|\s*$/.test(L[i]) && p.length)) p.push(L[i++])
      out.push(`<p>${inline(p.join('\n')).replace(/\n/g, '<br>')}</p>`)
    }
  }
  return out.join('')
}

// ---- a chart from a ```chart block: {type: "bar" | "line", title, unit, x: [...], series: [{name, data: [...]}]}
const NS = 'http://www.w3.org/2000/svg'
const svg = (tag, attrs, text) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e }
function drawChart(node) {
  let spec
  try { spec = JSON.parse(node.dataset.spec) } catch (e) { node.append(el('div', 'wait', 'Drawing the chart…')); return }
  const X = (spec.x || []).map(String), S = (spec.series || []).slice(0, 4).map(s => ({ name: String(s.name || ''), data: (s.data || []).map(Number) }))
  const n = X.length, k = S.length, vals = S.flatMap(s => s.data).filter(Number.isFinite)
  if (!n || !k || !vals.length) { node.append(el('div', 'wait', 'No data for the chart.')); return }
  const unit = spec.unit || '', bar = spec.type !== 'line'
  const fmt = v => unit === '$' ? (v < 0 ? '−$' : '$') + Math.abs(v).toLocaleString(undefined, { maximumFractionDigits: 2 }) : v.toLocaleString(undefined, { maximumFractionDigits: 2 }).replace('-', '−') + (unit ? ' ' + unit : '')
  let lo = Math.min(...vals), hi = Math.max(...vals)
  if (bar || (lo >= 0 && lo < hi * .5)) lo = Math.min(0, lo)
  if (bar) hi = Math.max(0, hi)
  if (hi === lo) { hi += 1; lo -= 1 }
  const raw = (hi - lo) / 4, mag = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].find(m => m * mag >= raw) * mag
  lo = Math.floor(lo / step) * step; hi = Math.ceil(hi / step) * step
  const W = 680, H = 250, ml = 56, mr = bar ? 18 : 60, mt = 16, mb = 26, iw = W - ml - mr, ih = H - mt - mb
  const y = v => mt + ih * (hi - v) / (hi - lo), band = iw / n, cx = i => ml + band * (i + .5)
  if (spec.title) node.append(el('div', 'head', spec.title))
  if (k > 1) { const key = el('div', 'key'); S.forEach((s, j) => { const item = el('span'); item.append(el('i', 'c' + j), s.name); key.append(item) }); node.append(key) }
  const g = svg('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': spec.title || 'chart' })
  for (let v = lo; v <= hi + step / 2; v += step) {
    g.append(svg('line', { class: Math.abs(v) < step / 1e6 ? 'zero' : 'grid', x1: ml, x2: W - mr, y1: y(v), y2: y(v) }), svg('text', { x: ml - 8, y: y(v) + 4, 'text-anchor': 'end' }, fmt(Math.abs(v) < step / 1e6 ? 0 : v)))
  }
  const every = Math.ceil(n / 9)
  X.forEach((t, i) => { if (i % every === 0) g.append(svg('text', { x: cx(i), y: H - 8, 'text-anchor': 'middle' }, t)) })
  if (bar) {
    const bw = Math.min(34, band * .72 / k), labels = n * k <= 14
    S.forEach((s, j) => s.data.forEach((v, i) => {
      if (!Number.isFinite(v)) return
      const x0 = cx(i) - bw * k / 2 + bw * j + 1, top = Math.min(y(v), y(0)), h = Math.max(1, Math.abs(y(v) - y(0)))
      g.append(svg('rect', { class: 'c' + j, x: x0, y: top, width: bw - 2, height: h, rx: Math.min(3, h / 2) }))
      if (labels) g.append(svg('text', { class: 'val', x: x0 + (bw - 2) / 2, y: v >= 0 ? top - 5 : top + h + 13, 'text-anchor': 'middle' }, fmt(v)))
    }))
  } else {
    S.forEach((s, j) => {
      const pts = s.data.map((v, i) => Number.isFinite(v) ? [cx(i), y(v)] : null).filter(Boolean)
      g.append(svg('path', { class: 'ln c' + j, d: pts.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join('') }))
      if (n <= 40) pts.forEach(p => g.append(svg('circle', { class: 'c' + j, cx: p[0], cy: p[1], r: 3 })))
      const last = pts[pts.length - 1]
      if (last && k === 1) g.append(svg('text', { class: 'val', x: last[0] + 8, y: last[1] + 4 }, fmt(s.data[s.data.length - 1])))
    })
  }
  const tip = el('div', 'tip'); tip.hidden = true
  X.forEach((t, i) => {
    const hit = svg('rect', { class: 'hit', x: ml + band * i, y: mt, width: band, height: ih })
    hit.addEventListener('mouseenter', () => {
      tip.textContent = t + ' · ' + S.map(s => (k > 1 ? s.name + ' ' : '') + (Number.isFinite(s.data[i]) ? fmt(s.data[i]) : '–')).join(' · ')
      const top = Math.min(...S.map(s => Number.isFinite(s.data[i]) ? y(s.data[i]) : H))
      tip.style.left = cx(i) / W * 100 + '%'; tip.style.top = g.offsetTop + top / H * g.clientHeight + 'px'; tip.hidden = false
    })
    hit.addEventListener('mouseleave', () => { tip.hidden = true })
    g.append(hit)
  })
  node.append(g, tip)
}

// ---- one assistant message: text parts as markdown, runs of tool calls as one pill
function renderParts(box, parts, status) {
  box.replaceChildren()
  for (let i = 0; i < parts.length; i++) {
    const p = parts[i]
    if (p.type === 'text') { const d = el('div'); d.innerHTML = markdown(p.text); d.querySelectorAll('.chart').forEach(drawChart); box.append(d) }
    else if (p.type === 'error') box.append(el('p', 'error', p.text))
    else {
      const run = []; while (i < parts.length && parts[i].type === 'tool') run.push(parts[i++]); i--
      const d = el('details', 'tools'), ul = el('ul')
      d.append(el('summary', null, run.length === 1 ? `Looked at ${run[0].label || 'a file'}` : `Looked at ${run.length} things`))
      for (const t of run) ul.append(el('li', null, `${t.name}  ${t.label}`))
      d.append(ul); box.append(d)
    }
  }
  if (status) { const s = el('div', 'status'); s.append(document.querySelector('#hello .spark').cloneNode(true), el('span', null, status + '…')); box.append(s) }
}

const thread = $('thread')
const near = () => thread.scrollHeight - thread.scrollTop - thread.clientHeight < 120
const down = () => { thread.scrollTop = thread.scrollHeight }
function addUser(text, files) {
  const u = el('div', 'user')
  if (files && files.length) { const f = el('div', 'files'); for (const n of files) { const c = el('span', 'file'); c.append(el('span', null, n)); f.append(c) } u.append(f) }
  if (text) u.append(el('div', null, text)); thread.append(u)
}
function addBot(parts, status) { const b = el('div', 'bot'); renderParts(b, parts, status); thread.append(b); return b }

const main = document.querySelector('main')
for (const t of IDEAS) { const b = el('button', null, t); b.type = 'button'; b.onclick = () => send(t); $('ideas').append(b) }
function hello() { thread.replaceChildren(); main.classList.add('empty') }

// ---- chats
let all = []
async function loadList() { all = await (await api('/api/chats')).json(); showList() }
function showList() {
  const nav = $('list'), q = $('query').hidden ? '' : $('query').value.trim().toLowerCase()
  nav.replaceChildren(); $('new').classList.toggle('on', !current)
  const list = all.filter(c => c.title.toLowerCase().includes(q))
  if (!list.length) nav.append(el('div', 'none', q ? 'No match' : 'No chats yet'))
  for (const c of list) {
    const a = el('a', c.id === current ? 'on' : ''), x = el('button', null, '×')
    a.href = '#' + c.id; a.append(el('span', null, c.title), x); x.title = 'Delete'
    x.onclick = async e => {
      e.preventDefault(); e.stopPropagation()
      if (!confirm('Delete this chat?')) return
      await api('/api/chats/' + c.id, { method: 'DELETE' })
      if (c.id === current) location.hash = ''
      loadList()
    }
    nav.append(a)
  }
}

async function open(id) {
  if (reader) { reader.cancel().catch(() => {}); reader = null }
  current = id || null; setBusy(false); document.body.classList.remove('open')
  if (!id) { $('title').textContent = ''; hello(); loadList(); $('input').focus(); return }
  const r = await api('/api/chats/' + id)
  if (!r.ok) { location.hash = ''; return }
  const c = await r.json()
  $('title').textContent = c.title; thread.replaceChildren(); main.classList.remove('empty')
  for (const m of c.messages) m.role === 'user' ? addUser(m.text, m.files) : addBot(m.parts)
  down(); loadList()
  if (c.busy) follow(id)
}

async function follow(id) {
  setBusy(true)
  const box = addBot([], 'Thinking'); down()
  let parts = [], status = 'Thinking', queued = false
  const paint = () => { if (queued) return; queued = true; requestAnimationFrame(() => { queued = false; const stick = near(); renderParts(box, parts, status); if (stick) down() }) }
  try {
    const r = await api(`/api/chats/${id}/stream`)
    reader = r.body.getReader()
    const mine = reader, dec = new TextDecoder()
    let buf = ''
    for (;;) {
      const { done, value } = await mine.read()
      if (done) break
      buf += dec.decode(value, { stream: true })
      let k
      while ((k = buf.indexOf('\n\n')) >= 0) {
        const chunk = buf.slice(0, k); buf = buf.slice(k + 2)
        if (!chunk.startsWith('data: ')) continue
        const ev = JSON.parse(chunk.slice(6))
        if (ev.t === 'snapshot') { parts = ev.parts; status = ev.status }
        else if (ev.t === 'text') { const l = parts[parts.length - 1]; if (l && l.type === 'text') l.text += ev.d; else parts.push({ type: 'text', text: ev.d }); status = '' }
        else if (ev.t === 'part') { parts.push(ev.part); status = ev.part.type === 'tool' ? 'Reading' : '' }
        else if (ev.t === 'status') status = ev.d
        else if (ev.t === 'done') status = ''
        paint()
      }
    }
  } catch (e) { /* left the chat, or the connection dropped: the answer is saved on the server */ }
  if (current !== id) return
  reader = null
  const c = await (await api('/api/chats/' + id)).json()   // the saved turn is the truth
  if (c.busy) return follow((box.remove(), id))
  const lastMsg = c.messages[c.messages.length - 1]
  if (lastMsg && lastMsg.role === 'assistant') renderParts(box, lastMsg.parts)
  setBusy(false); loadList()
}

async function send(text) {
  text = text.trim()
  const files = attached.filter(f => f.id)
  if ((!text && !files.length) || busy || attached.some(f => !f.id)) return
  attached = []; showChips()
  setBusy(true)
  main.classList.remove('empty')
  addUser(text, files.map(f => f.name)); down()
  const r = await api(`/api/chats/${current || 'new'}/messages`, { body: { text, files: files.map(f => f.id), model: choice.model, effort: choice.effort } })
  if (!r.ok) { addBot([{ type: 'error', text: (await r.json().catch(() => ({}))).error || 'Could not send.' }]); setBusy(false); return }
  const c = await r.json()
  if (!current) { current = c.id; history.replaceState(null, '', '#' + c.id); $('title').textContent = c.title; loadList() }
  follow(c.id)
}

function setBusy(b) {
  busy = b
  const go = $('go'); go.classList.toggle('stop', b); go.setAttribute('aria-label', b ? 'Stop' : 'Send')
}

// ---- attachments: uploaded at once, sent with the next message
let attached = []
function showChips() {
  const box = $('chips'); box.replaceChildren()
  for (const f of attached) {
    const c = el('span', 'file' + (f.id ? '' : ' busy')), x = el('button', null, '×'); x.type = 'button'
    x.onclick = () => { attached = attached.filter(g => g !== f); showChips() }
    c.append(el('span', null, f.id ? f.name : f.error || 'Uploading ' + f.name), x); box.append(c)
  }
}
async function attach(list) {
  for (const file of [...list].slice(0, 5 - attached.length)) {
    const f = { name: file.name }; attached.push(f); showChips()
    const r = await api('/api/uploads?name=' + encodeURIComponent(file.name), { method: 'POST', body: file, raw: true })
    if (r.ok) Object.assign(f, await r.json()); else { f.error = (await r.json().catch(() => ({}))).error || 'Upload failed'; setTimeout(() => { attached = attached.filter(g => g !== f); showChips() }, 4000) }
    showChips()
  }
}
$('attach').onclick = () => $('file').click()
$('file').addEventListener('change', e => { attach(e.target.files); e.target.value = '' })
$('composer').addEventListener('dragover', e => e.preventDefault())
$('composer').addEventListener('drop', e => { e.preventDefault(); attach(e.dataTransfer.files) })

// ---- composer
const MODELS = [['claude-fable-5-2', 'Fable 5.2', 'For your toughest challenges'], ['claude-opus-5-5', 'Opus 5.5', 'For complex work and everyday tasks'],
  ['claude-sonnet-5-5', 'Sonnet 5.5', 'Most efficient for simpler tasks'], ['claude-haiku-5-5', 'Haiku 5.5', 'Fastest for quick answers']]
const EFFORTS = [['low', 'Low'], ['medium', 'Medium'], ['high', 'High'], ['xhigh', 'Extra high'], ['max', 'Max']]
const saved = (key, list, first) => { const v = localStorage.getItem('mentor.' + key); return list.some(x => x[0] === v) ? v : first }
const choice = { model: saved('model', MODELS, 'claude-opus-5-5'), effort: saved('effort', EFFORTS, 'medium') }   // kept in this browser
const glyph = (d, cls) => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '0 0 20 20'); if (cls) s.setAttribute('class', cls); const p = document.createElementNS(s.namespaceURI, 'path'); p.setAttribute('d', d); s.append(p); return s }
const TICK = 'M4.5 10.5l3.5 3.5 7.5-8', NEXT = 'M8 5l5 5-5 5', BACK = 'M12 5l-5 5 5 5'
function item(title, note, right, onclick) {
  const b = el('button'), what = el('span', 'what'); b.type = 'button'; b.setAttribute('role', 'menuitem')
  what.append(el('b', null, title)); if (note) what.append(el('small', null, note))
  b.append(what, ...right); b.onclick = onclick; return b
}
function showPick(view) {
  const menu = $('menu-pick'), name = (list, v) => list.find(x => x[0] === v)[1]
  $('pick-model').textContent = name(MODELS, choice.model); $('pick-effort').textContent = name(EFFORTS, choice.effort)
  menu.replaceChildren()
  const set = (key, v) => { choice[key] = v; localStorage.setItem('mentor.' + key, v); showPick('models'); if (key === 'model') openPick(false) }
  if (view === 'effort') {
    const back = item('Effort', null, [], () => showPick('models')); back.prepend(glyph(BACK)); menu.append(back, el('hr'))
    for (const [v, label] of EFFORTS) menu.append(item(label, null, v === choice.effort ? [glyph(TICK, 'tick')] : [], () => set('effort', v)))
  } else {
    for (const [v, label, note] of MODELS) menu.append(item(label, note, v === choice.model ? [glyph(TICK, 'tick')] : [], () => set('model', v)))
    menu.append(el('hr'), item('Effort', null, [el('span', 'side', name(EFFORTS, choice.effort)), glyph(NEXT)], () => showPick('effort')))
  }
}
const openPick = on => { $('menu-pick').hidden = !on; $('pick').setAttribute('aria-expanded', on); if (on) showPick('models') }
$('pick').onclick = () => openPick($('menu-pick').hidden)
document.addEventListener('click', e => { if (!e.composedPath().includes($('under'))) openPick(false) })
document.addEventListener('keydown', e => { if (e.key === 'Escape') openPick(false) })
showPick('models')
const input = $('input')
const grow = () => { input.style.height = 'auto'; input.style.height = Math.min(input.scrollHeight, 240) + 'px' }
input.addEventListener('input', grow)
input.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('composer').requestSubmit() } })
$('composer').addEventListener('submit', e => {
  e.preventDefault()
  if (busy) { if (current) api(`/api/chats/${current}/stop`, { method: 'POST' }); return }
  const t = input.value; input.value = ''; grow(); send(t)
})
$('new').onclick = () => { if (location.hash) location.hash = ''; else open(null) }
const fold = () => document.body.classList.toggle(matchMedia('(max-width: 760px)').matches ? 'open' : 'closed')
$('menu').onclick = fold; $('fold').onclick = fold
main.addEventListener('click', e => { if (!e.target.closest('#menu')) document.body.classList.remove('open') })
$('find').onclick = () => { const q = $('query'); q.hidden = !q.hidden; if (!q.hidden) q.focus(); showList() }
$('query').addEventListener('input', showList)
$('out').onclick = async () => { await api('/api/logout', { method: 'POST' }); location = '/login' }
window.addEventListener('hashchange', () => open(location.hash.slice(1)))
open(location.hash.slice(1))
