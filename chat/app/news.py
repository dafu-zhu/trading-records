"""The news reader: the gate between the web and the trader's data.

The mentor that reviews the trades reads the trader's files and has no internet tool. This reader has the internet
(WebSearch, WebFetch) and nothing of the trader's: no file tool, no folder but an empty one, its own empty CLI config
(not the mentor's, which holds the chats), and as its whole input a fixed instruction (news.md) plus a date checked
against YYYY-MM-DD. It writes a market brief for that date to news/<day>.md in the mentor's work folder, which the
mentor reads. So the web can reach the mentor, but nothing of the trader's can reach the web.

`ensure(day)` writes a missing brief (one run per day at a time); `loop()` writes today's after the close and fills in
traded days that have none.
"""
import asyncio, datetime as dt, os, re, sys, time
from zoneinfo import ZoneInfo

from . import prepare

HERE = os.path.dirname(os.path.abspath(__file__))
NEWS = os.path.join(prepare.WORK, 'news')            # <day>.md: the briefs, in the mentor's work folder
DESK = os.path.join(prepare.DATA, 'newsdesk')        # the reader's working folder: always empty
CONFIG = os.environ.get('MENTOR_NEWS_CLI', os.path.join(prepare.DATA, 'newsdesk-cli'))  # its own CLI config, never the mentor's
PROMPT = open(os.path.join(HERE, 'news.md')).read()
MODEL = os.environ.get('MENTOR_NEWS_MODEL', 'claude-sonnet-5-5')
DAY = re.compile(r'^\d{4}-\d{2}-\d{2}$')
NY = ZoneInfo('America/New_York')
AFTER_CLOSE = dt.time(16, 10)
RETRY = 6 * 3600                 # a day whose brief failed is tried again after this many seconds
_running: dict[str, asyncio.Task] = {}
_failed: dict[str, float] = {}


def path(day): return os.path.join(NEWS, day + '.md')


def have(day): return os.path.exists(path(day))


async def _write(day):
    if not DAY.match(day): raise ValueError(day)
    for d in (NEWS, DESK, CONFIG): os.makedirs(d, exist_ok=True)
    args = ['claude', '-p', '--output-format', 'text', '--restricted', '--tools', 'WebSearch,WebFetch',
            '--allowedTools', 'WebSearch', 'WebFetch', '--permission-prompts', 'none', '--strict-mcp-config',
            '--disable-slash-commands', '--no-session-persistence', '--model', MODEL, '--system-prompt', PROMPT]
    env = {k: os.environ[k] for k in ('PATH', 'HOME', 'LANG', 'CLAUDE_CODE_OAUTH_TOKEN') if k in os.environ}
    env |= {'CLAUDE_CONFIG_DIR': CONFIG, 'DISABLE_AUTOUPDATER': '1'}
    p = await asyncio.create_subprocess_exec(*args, cwd=DESK, env=env, stdin=asyncio.subprocess.PIPE,
                                             stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(p.communicate(f'Date: {day}'.encode()), 600)
    except asyncio.TimeoutError:
        p.kill(); await p.wait()
        raise RuntimeError('the news reader took over 10 minutes')
    text = out.decode(errors='replace').strip()
    if p.returncode or not text: raise RuntimeError(err.decode(errors='replace')[-300:] or f'code {p.returncode}')
    stamp = dt.datetime.now(NY).strftime('%Y-%m-%d %H:%M ET')
    tmp = path(day) + '.tmp'
    with open(tmp, 'w') as f: f.write(f'<!-- written {stamp} by the news reader from public sources -->\n{text}\n')
    os.replace(tmp, path(day))


async def ensure(day):
    """the day's brief, written when missing; True when it exists afterwards"""
    if have(day): return True
    if time.time() - _failed.get(day, 0) < RETRY: return False
    task = _running.get(day)
    if not task:
        task = _running[day] = asyncio.create_task(_write(day))
        task.add_done_callback(lambda _: _running.pop(day, None))
    try:
        await asyncio.shield(task)
    except Exception as e:  # noqa: BLE001 - a review goes on without the news
        _failed[day] = time.time()
        print('news', day, repr(e), file=sys.stderr, flush=True)
    return have(day)


async def loop():
    """every 10 minutes: today's brief once the session is over, else one traded day without a brief"""
    while True:
        await asyncio.sleep(600)
        try:
            now = dt.datetime.now(NY)
            today = now.date().isoformat()
            if now.weekday() < 5 and now.time() >= AFTER_CLOSE and not have(today):
                await ensure(today); continue
            missing = [d for d in reversed(prepare.days()) if not have(d) and time.time() - _failed.get(d, 0) >= RETRY]
            if missing: await ensure(missing[0])
        except Exception as e:  # noqa: BLE001
            print('news loop', repr(e), file=sys.stderr, flush=True)
