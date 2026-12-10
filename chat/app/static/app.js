// The mentor chat: a list of chats, one thread, answers streamed from /api/chats/<id>/stream.
const $ = id => document.getElementById(id)
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e }
const IDEAS = ["Review today's trades", 'Which trade today was my best decision?', 'What did I miss today?',
  'Were my late trades psychology or practice?', 'How does the trigger engine move my stop?']
let current = null, busy = false, reader = null

async function api(path, opts = {}) {
  if (opts.body) { opts.method = opts.method || 'POST'; opts.headers = { 'Content-Type': 'application/json' }; opts.body = JSON.stringify(opts.body) }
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
      i++; out.push(`<pre><code>${esc(code.join('\n'))}</code></pre>`)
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

// ---- one assistant message: text parts as markdown, runs of tool calls as one pill
function renderParts(box, parts, status) {
  box.replaceChildren()
  for (let i = 0; i < parts.length; i++) {
    const p = parts[i]
    if (p.type === 'text') { const d = el('div'); d.innerHTML = markdown(p.text); box.append(d) }
    else if (p.type === 'error') box.append(el('p', 'error', p.text))
    else {
      const run = []; while (i < parts.length && parts[i].type === 'tool') run.push(parts[i++]); i--
      const d = el('details', 'tools'), ul = el('ul')
      d.append(el('summary', null, run.length === 1 ? `Looked at ${run[0].label || 'a file'}` : `Looked at ${run.length} things`))
      for (const t of run) ul.append(el('li', null, `${t.name}  ${t.label}`))
      d.append(ul); box.append(d)
    }
  }
  if (status) { const s = el('div', 'status'); s.append(el('span', 'mark', '✳'), el('span', null, status + '…')); box.append(s) }
}

const thread = $('thread')
const near = () => thread.scrollHeight - thread.scrollTop - thread.clientHeight < 120
const down = () => { thread.scrollTop = thread.scrollHeight }
function addUser(text) { const u = el('div', 'user'); u.append(el('div', null, text)); thread.append(u) }
function addBot(parts, status) { const b = el('div', 'bot'); renderParts(b, parts, status); thread.append(b); return b }

function hello() {
  const h = el('div', 'hello'), ideas = el('div', 'ideas')
  h.append(el('h1', null, 'What shall we look at?'))
  for (const t of IDEAS) { const b = el('button', null, t); b.onclick = () => send(t); ideas.append(b) }
  h.append(ideas); thread.replaceChildren(h)
}

// ---- chats
async function loadList() {
  const list = await (await api('/api/chats')).json(), nav = $('list'), today = new Date().toDateString()
  nav.replaceChildren()
  let last = ''
  for (const c of list) {
    const d = new Date(c.updated * 1000), label = d.toDateString() === today ? 'Today' : d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
    if (label !== last) { nav.append(el('div', 'day', label)); last = label }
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
  current = id || null; setBusy(false); document.body.classList.remove('menu')
  if (!id) { $('title').textContent = ''; hello(); loadList(); $('input').focus(); return }
  const r = await api('/api/chats/' + id)
  if (!r.ok) { location.hash = ''; return }
  const c = await r.json()
  $('title').textContent = c.title; thread.replaceChildren()
  for (const m of c.messages) m.role === 'user' ? addUser(m.text) : addBot(m.parts)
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
  if (!text || busy) return
  setBusy(true)
  if (!current) thread.replaceChildren()
  addUser(text); down()
  const r = await api(`/api/chats/${current || 'new'}/messages`, { body: { text } })
  if (!r.ok) { addBot([{ type: 'error', text: (await r.json().catch(() => ({}))).error || 'Could not send.' }]); setBusy(false); return }
  const c = await r.json()
  if (!current) { current = c.id; history.replaceState(null, '', '#' + c.id); $('title').textContent = c.title; loadList() }
  follow(c.id)
}

function setBusy(b) {
  busy = b
  const go = $('go'); go.classList.toggle('stop', b); go.textContent = b ? '■' : '↑'; go.setAttribute('aria-label', b ? 'Stop' : 'Send')
}

// ---- composer
const input = $('input')
const grow = () => { input.style.height = 'auto'; input.style.height = Math.min(input.scrollHeight, 220) + 'px' }
input.addEventListener('input', grow)
input.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('composer').requestSubmit() } })
$('composer').addEventListener('submit', e => {
  e.preventDefault()
  if (busy) { if (current) api(`/api/chats/${current}/stop`, { method: 'POST' }); return }
  const t = input.value; input.value = ''; grow(); send(t)
})
$('new').onclick = () => { if (location.hash) location.hash = ''; else open(null) }
$('menu').onclick = () => document.body.classList.toggle('menu')
thread.addEventListener('click', () => document.body.classList.remove('menu'))
$('out').onclick = async () => { await api('/api/logout', { method: 'POST' }); location = '/login' }
window.addEventListener('hashchange', () => open(location.hash.slice(1)))
open(location.hash.slice(1))
