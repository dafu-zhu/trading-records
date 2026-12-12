"""The mentor's server: stored chats, turns answered by a headless Claude Code, the day reviews and their versions.
Tradesk's page is its only client: Tradesk checks the login and passes /api/mentor/* here over a private Docker network
(this server publishes no port), so this server has no login of its own.

Each turn runs `claude -p` in the work folder (prepare.py) with Read / Grep / Glob / Edit / Write and nothing else: no
shell, no internet, no MCP servers, no settings files. It reads the trader's files and writes only the review store
(store.py: day reviews, report cards, traps, trade notes); every change is committed. The day's market news comes from
the news reader (news.py), which has the internet and nothing of the trader's: the gate. A turn's stream is passed on
as server-sent events; the turn finishes and is saved even when the page goes away.

Run: `uvicorn app.server:app` in chat/ (see ../README.md).
"""
import asyncio, contextlib, datetime as dt, json, os, re, sys, time, uuid
from zoneinfo import ZoneInfo

from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from . import news, prepare
from .store import STORE, store

HERE = os.path.dirname(os.path.abspath(__file__))
DATA, WORK = prepare.DATA, prepare.WORK
CHATS = os.path.join(DATA, 'chats')
REPO = os.environ.get('MENTOR_REPO', '/repo')                             # the trading-records repository
REVIEWS = os.path.join(REPO, 'src')                                       # review sources: <day>/body.html, notes
RECORDS = os.path.join(REPO, 'pages')                                     # the written records (PDF; older ones HTML)
RECORD_FILE = re.compile(r'^trade-review-\d{4}-\d{2}-\d{2}\.(pdf|html)$')
REVIEW_FILE = re.compile(r'^\d{4}-\d{2}-\d{2}\.md$')  # a day review in the store (records/<day>.md)
TRADESK = os.environ.get('MENTOR_TRADESK', os.path.join(DATA, 'tradesk'))  # tracked files of the Tradesk repo, no secrets
SHARED = os.environ.get('MENTOR_SHARED', '/src/mentor')                  # Tradesk's library/ (books); review/ is STORE
TOOLS = 'Read,Grep,Glob,Edit,Write'  # no web tool, ever: the news comes through news.py (the gate)
MODELS = ('claude-fable-5-2', 'claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5-5')  # the page's choices
UPLOADS, MAX_UPLOAD = os.path.join(WORK, 'uploads'), 32 * 1024 * 1024
FILE_TYPES = ('.pdf', '.png', '.jpg', '.jpeg', '.gif', '.webp', '.txt', '.md', '.csv', '.json')
EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')
PROMPT = open(os.path.join(HERE, 'mentor.md')).read()
NY = ZoneInfo('America/New_York')
ID = re.compile(r'^[0-9a-f]{32}$')
HEADERS = {'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'no-store'}
running: dict[str, 'Turn'] = {}


# ---- stored chats: one JSON file each
def _path(cid): return os.path.join(CHATS, cid + '.json')


def load(cid):
    if not ID.match(cid) or not os.path.exists(_path(cid)): return None
    return json.load(open(_path(cid)))


def save(chat, touch=True):
    if touch: chat['updated'] = time.time()  # a rename keeps the chat's place in the list
    os.makedirs(CHATS, exist_ok=True)
    with open(_path(chat['id']) + '.tmp', 'w') as f: json.dump(chat, f)
    os.replace(_path(chat['id']) + '.tmp', _path(chat['id']))


# ---- one turn
class Turn:
    def __init__(self, chat):
        self.chat, self.parts, self.subs, self.proc, self.status = chat, [], set(), None, 'Reading the day'

    def emit(self, ev):
        for q in self.subs: q.put_nowait(ev)

    def text(self, d):
        if self.parts and self.parts[-1]['type'] == 'text': self.parts[-1]['text'] += d
        else: self.parts.append({'type': 'text', 'text': d})
        self.emit({'t': 'text', 'd': d})

    def add(self, part):
        self.parts.append(part); self.emit({'t': 'part', 'part': part})

    def say(self, status):
        self.status = status; self.emit({'t': 'status', 'd': status})

    async def run(self, text, model=None, effort=None, files=()):
        chat = self.chat
        try:
            await asyncio.to_thread(prepare.refresh)
            await asyncio.to_thread(store.commit, 'Saved in Tradesk', 'Tradesk')  # the trader's own saves, as their own commit
            self._links()
            last = prepare.summary(prepare.days()[-1]) if prepare.days() else None
            if last: self.add({'type': 'log', **last})  # the newest trade log Tradesk handed over for this question
            if last and not news.have(last['day']):
                self.say('Reading the news')
                await news.ensure(last['day'])
            now = dt.datetime.now(NY)
            briefs = sorted(f[:-3] for f in os.listdir(news.NEWS) if f.endswith('.md')) if os.path.isdir(news.NEWS) else []
            head = (f"[{now:%A %Y-%m-%d %H:%M} ET. Days with data: {', '.join(prepare.days()[-30:]) or 'none yet'}. "
                    f"News briefs (news/<day>.md): {', '.join(briefs[-10:]) or 'none yet'}. {_real_paths()}]\n\n")
            if files: head += 'Files attached to this message (read them with the Read tool):\n' + '\n'.join(files) + '\n\n'
            args = ['claude', '-p', '--output-format', 'stream-json', '--include-partial-messages', '--verbose', '--restricted',
                    '--tools', TOOLS, '--allowedTools', f'Edit(/{os.path.realpath(STORE)}/**)',  # writes: the review store only,
                    '--disallowedTools', f'Edit(/{os.path.realpath(STORE)}/thoughts/**)',            # never the trader's thoughts
                    '--permission-prompts', 'none', '--strict-mcp-config', '--disable-slash-commands', '--system-prompt', PROMPT,
                    '--add-dir', *[os.path.realpath(d) for d in (REVIEWS, RECORDS, TRADESK, STORE, os.path.join(SHARED, 'library')) if os.path.isdir(d)]]
            args += ['--resume', chat['session']] if chat.get('started') else ['--session-id', chat['session']]
            for flag, value in (('--model', model or os.environ.get('MENTOR_MODEL')), ('--effort', effort or os.environ.get('MENTOR_EFFORT'))):
                if value: args += [flag, value]
            keep = ('PATH', 'HOME', 'LANG', 'CLAUDE_CONFIG_DIR', 'CLAUDE_CODE_OAUTH_TOKEN')
            env = {k: os.environ[k] for k in keep if k in os.environ} | {'DISABLE_AUTOUPDATER': '1'}
            self.say('Thinking')
            self.proc = p = await asyncio.create_subprocess_exec(
                *args, cwd=WORK, env=env, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE, limit=32 * 1024 * 1024)
            p.stdin.write((head + text).encode()); await p.stdin.drain(); p.stdin.close()
            err = asyncio.create_task(p.stderr.read())
            failed = None
            async for line in p.stdout:
                try: ev = json.loads(line)
                except ValueError: continue
                failed = self._event(ev) or failed
            code = await p.wait()
            if failed or (code != 0 and code != -15):
                self.add({'type': 'error', 'text': failed or (await err).decode(errors='replace')[-400:].strip() or f'the model process ended with code {code}'})
            elif code == -15:
                self.add({'type': 'error', 'text': 'Stopped.'})
        except Exception as e:  # noqa: BLE001 (the browser must always get an end)
            print('turn', repr(e), file=sys.stderr, flush=True)
            self.add({'type': 'error', 'text': 'The mentor could not start. Check the server log.'})
        try:
            q = ' '.join(text.split())
            sha = await asyncio.to_thread(store.commit, q[:100] + ('…' if len(q) > 100 else ''), 'Mentor', f"Chat: {chat['title']}\n\n{q[:2000]}")
            if sha:  # what the turn wrote; the page reloads the cards, traps and records
                self.add({'type': 'saved', 'files': await asyncio.to_thread(store.changed, sha)})
        except Exception as e:  # noqa: BLE001
            print('commit', repr(e), file=sys.stderr, flush=True)
        chat['started'] = True
        chat['messages'].append({'role': 'assistant', 'parts': self.parts, 't': time.time()})
        save(chat)
        running.pop(chat['id'], None)
        self.emit({'t': 'done'})

    def _event(self, ev):
        """pass one line of the CLI's stream on; returns an error text when the turn failed"""
        kind = ev.get('type')
        if kind == 'stream_event':
            e = ev['event']
            if e.get('type') == 'content_block_delta' and e['delta'].get('type') == 'text_delta': self.text(e['delta']['text'])
            elif e.get('type') == 'content_block_start' and e['content_block'].get('type') == 'thinking': self.say('Thinking')
        elif kind == 'assistant':
            for b in ev['message'].get('content', []):
                if b.get('type') == 'tool_use':
                    label = self._label(b.get('input') or {})
                    self.add({'type': 'tool', 'name': b['name'], 'label': f'✎ {label}' if b['name'] in ('Edit', 'Write') else label})
                    self.say('Reading')
        elif kind == 'result' and ev.get('is_error'):
            return str(ev.get('result') or ev.get('subtype') or 'the turn failed')[:400]

    @staticmethod
    def _label(inp):
        st = os.path.realpath(STORE)
        rel = lambda p: ('review/' + os.path.relpath(p, st)) if p and p.startswith(st + '/') else os.path.relpath(p, WORK) if p and p.startswith(WORK) else (p or '')
        if inp.get('file_path'): return rel(inp['file_path'])
        return ' in '.join(x for x in (inp.get('pattern', ''), rel(inp.get('path', ''))) if x)

    @staticmethod
    def _links():
        os.makedirs(os.path.join(WORK, 'days'), exist_ok=True)
        for name, target in (('reviews', REVIEWS), ('records', RECORDS), ('tradesk', TRADESK),
                             ('review', STORE), ('library', os.path.join(SHARED, 'library'))):
            link = os.path.join(WORK, name)
            if os.path.isdir(target) and not os.path.lexists(link): os.symlink(os.path.realpath(target), link)


def _real_paths():
    """the linked folders' real paths, for Glob (it does not follow links)"""
    pairs = (('records', RECORDS), ('reviews', REVIEWS), ('review', STORE),
             ('library', os.path.join(SHARED, 'library')), ('tradesk', TRADESK))
    return 'Glob paths: ' + ', '.join(f'{n}/ = {os.path.realpath(t)}' for n, t in pairs if os.path.isdir(t))


# ---- routes
def _json(request):
    return request.headers.get('content-type', '').startswith('application/json')


async def health(request): return Response('ok')


def _texts(c):
    """(who, text) of every message: the trader's words and the mentor's written parts"""
    for m in c['messages']:
        if m.get('role') == 'user': yield 'you', m.get('text') or ''
        else: yield 'mentor', ''.join(p.get('text', '') for p in m.get('parts') or [] if p.get('type') == 'text')


def _snippet(text, i, n, width=70):
    a, b = max(0, i - width), min(len(text), i + n + width)
    return ('…' if a else '') + ' '.join(text[a:b].split()) + ('…' if b < len(text) else '')


async def chats(request):
    """every chat, newest first: title, time, size, the first question; with ?q= only the chats whose title or text
    holds q (case ignored), each with the first match in context"""
    q = (request.query_params.get('q') or '').strip().lower()[:200]
    out = []
    for f in os.listdir(CHATS) if os.path.isdir(CHATS) else []:
        c = load(f[:-5]) if f.endswith('.json') else None
        if not c: continue
        texts = list(_texts(c))
        first = next((t for who, t in texts if who == 'you'), '')
        item = {'id': c['id'], 'title': c['title'], 'updated': c['updated'], 'busy': c['id'] in running,
                'messages': len(c['messages']), 'preview': ' '.join(first.split())[:160]}
        if q:
            hit = None
            if q in c['title'].lower(): hit = {'who': 'title', 'text': c['title']}
            for who, t in texts:
                if hit: break
                i = t.lower().find(q)
                if i >= 0: hit = {'who': who, 'text': _snippet(t, i, len(q))}
            if not hit: continue
            item['match'] = hit
        out.append(item)
    return JSONResponse(sorted(out, key=lambda c: -c['updated']))


async def rename(request):
    c = load(request.path_params['cid'])
    if not c: return JSONResponse({}, 404)
    try: body = await request.json() if _json(request) else {}
    except ValueError: body = {}
    title = ' '.join(str(body.get('title') or '').split())[:120] if isinstance(body, dict) else ''
    if not title: return JSONResponse({'error': 'empty title'}, 400)
    if c['id'] in running: return JSONResponse({}, 409)
    c['title'] = title
    save(c, touch=False)
    return JSONResponse({'id': c['id'], 'title': title})


async def chat(request):
    c = load(request.path_params['cid'])
    if not c: return JSONResponse({}, 404)
    if request.method == 'DELETE':
        if c['id'] in running: return JSONResponse({}, 409)
        os.remove(_path(c['id'])); return JSONResponse({})
    return JSONResponse({'id': c['id'], 'title': c['title'], 'messages': c['messages'], 'busy': c['id'] in running})


async def send(request):
    """a message into a chat (cid 'new' starts one); the answer comes over /stream"""
    if not _json(request): return JSONResponse({}, 415)
    body = await request.json()
    text = str(body.get('text', '')).strip()
    model, effort = body.get('model'), body.get('effort')
    files = []
    for fid in list(body.get('files') or [])[:5]:
        folder = os.path.join(UPLOADS, fid) if isinstance(fid, str) and ID.match(fid) else ''
        if os.path.isdir(folder): files += [f'uploads/{fid}/{n}' for n in os.listdir(folder)]
    if files and not text: text = 'Please read the attached file.'
    if not text or len(text) > 20000: return JSONResponse({'error': 'Empty or too long.'}, 400)
    cid = request.path_params['cid']
    if cid == 'new':
        c = {'id': uuid.uuid4().hex, 'session': str(uuid.uuid4()), 'title': ' '.join(text.split())[:60], 'messages': []}
    else:
        c = load(cid)
        if not c: return JSONResponse({}, 404)
    if c['id'] in running: return JSONResponse({'error': 'Still answering.'}, 409)
    c['messages'].append({'role': 'user', 'text': text, 'files': [os.path.basename(f) for f in files], 't': time.time()})
    save(c)
    turn = running[c['id']] = Turn(c)
    turn.task = asyncio.create_task(turn.run(text, model if model in MODELS else None, effort if effort in EFFORTS else None, files))
    return JSONResponse({'id': c['id'], 'title': c['title']})


async def upload(request):
    """one file, sent as the request body, kept in the work folder for the mentor to read"""
    name = re.sub(r'[^\w. -]', '_', os.path.basename(request.query_params.get('name', ''))).strip()[-80:]
    if not name.lower().endswith(FILE_TYPES): return JSONResponse({'error': 'This file type is not supported.'}, 415)
    fid = uuid.uuid4().hex
    folder = os.path.join(UPLOADS, fid); os.makedirs(folder)
    size = 0
    with open(os.path.join(folder, name), 'wb') as f:
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_UPLOAD: break
            f.write(chunk)
    if size > MAX_UPLOAD or not size:
        os.remove(os.path.join(folder, name)); os.rmdir(folder)
        return JSONResponse({'error': 'Larger than 32 MB.' if size else 'Empty file.'}, 413)
    return JSONResponse({'id': fid, 'name': name})


async def stream(request):
    turn = running.get(request.path_params['cid'])

    async def events():
        if not turn:
            yield 'data: {"t":"done"}\n\n'; return
        q = asyncio.Queue(); turn.subs.add(q)
        try:
            yield f"data: {json.dumps({'t': 'snapshot', 'parts': turn.parts, 'status': turn.status})}\n\n"
            while True:
                try: ev = await asyncio.wait_for(q.get(), 15)
                except asyncio.TimeoutError:
                    yield ': keep\n\n'; continue
                yield f'data: {json.dumps(ev)}\n\n'
                if ev['t'] == 'done': return
        finally:
            turn.subs.discard(q)
    return StreamingResponse(events(), media_type='text/event-stream', headers={'X-Accel-Buffering': 'no'})


async def stop(request):
    turn = running.get(request.path_params['cid'])
    if turn and turn.proc and turn.proc.returncode is None: turn.proc.terminate()
    return JSONResponse({})


async def records(request):
    """the day reviews (the store's records/<day>.md, private) and the older published records (records.json in the
    repository), newest first, and the traded days without either"""
    try: listed = json.load(open(os.path.join(REPO, 'records.json')))
    except (OSError, ValueError): listed = []
    out = [r for r in listed if isinstance(r, dict) and RECORD_FILE.match(str(r.get('file', '')))
           and os.path.exists(os.path.join(RECORDS, r['file']))]
    for r in await asyncio.to_thread(store.records):
        s = prepare.summary(r['day']) or {}
        out.append(r | {'file': r['day'] + '.md', 'trades': s.get('trades', 0), 'pnl': s.get('pnl', 0)})
    have = {r.get('day') for r in out}
    pending = [x for x in map(prepare.summary, prepare.days()) if x and x['day'] not in have]
    return JSONResponse({'records': sorted(out, key=lambda r: (r.get('day', ''), r['file'].endswith('.md')), reverse=True),
                         'pending': sorted(pending, key=lambda r: r['day'], reverse=True)})


async def record(request):
    """a record's file; a day review's text, or with ?v=<commit> its text at that version"""
    name = request.path_params['name']
    if REVIEW_FILE.match(name):
        text = await asyncio.to_thread(store.record, name[:-3], request.query_params.get('v'))
        if text is None: return JSONResponse({}, 404)
        return Response(text, media_type='text/markdown; charset=utf-8')
    if not RECORD_FILE.match(name) or not os.path.exists(os.path.join(RECORDS, name)): return JSONResponse({}, 404)
    return FileResponse(os.path.join(RECORDS, name))


async def versions(request):
    """a day review's versions, newest first"""
    name = request.path_params['name']
    if not REVIEW_FILE.match(name): return JSONResponse({}, 404)
    return JSONResponse(await asyncio.to_thread(store.versions, name[:-3]))


async def restore(request):
    """a day review back to one of its versions, kept as a new version"""
    name = request.path_params['name']
    try: body = await request.json() if _json(request) else {}
    except ValueError: body = {}
    sha = str(body.get('sha') or '') if isinstance(body, dict) else ''
    if not REVIEW_FILE.match(name) or not sha: return JSONResponse({}, 400)
    if await asyncio.to_thread(store.record, name[:-3], sha) is None: return JSONResponse({}, 404)
    await asyncio.to_thread(store.restore, name[:-3], sha)
    return JSONResponse({'versions': await asyncio.to_thread(store.versions, name[:-3])})


class Headers:
    """the same security headers on every answer"""
    def __init__(self, app): self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http': return await self.app(scope, receive, send)

        async def headers(message):
            if message['type'] == 'http.response.start':
                message['headers'] = list(message.get('headers', [])) + [(k.lower().encode(), v.encode()) for k, v in HEADERS.items()]
            await send(message)
        await self.app(scope, receive, headers)


@contextlib.asynccontextmanager
async def lifespan(_app):
    await asyncio.to_thread(store.ensure)
    task = asyncio.create_task(news.loop())
    yield
    task.cancel()


app = Headers(Starlette(lifespan=lifespan, routes=[
    Route('/healthz', health),
    Route('/api/chats', chats), Route('/api/uploads', upload, methods=['POST']),
    Route('/api/chats/{cid}', chat, methods=['GET', 'DELETE']),
    Route('/api/chats/{cid}/messages', send, methods=['POST']),
    Route('/api/chats/{cid}/stream', stream),
    Route('/api/chats/{cid}/stop', stop, methods=['POST']),
    Route('/api/chats/{cid}/title', rename, methods=['POST']),
    Route('/api/records', records), Route('/api/records/{name}', record),
    Route('/api/records/{name}/versions', versions), Route('/api/records/{name}/restore', restore, methods=['POST']),
]))
