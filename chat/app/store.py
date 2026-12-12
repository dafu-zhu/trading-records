"""The review store: Tradesk's <cache>/mentor/review/, the one folder the mentor may write, with its history in git.

  cards.json            {day: card}: report cards (the trader in Tradesk, the mentor when asked)
  thoughts/<day>.json   the thoughts written while trading (Tradesk only)
  traps.json            [{key, name, text}]: the traps a report card can name (the mentor edits the list)
  records/<day>.md      the day's trade review: one per day, written at the wrap-up, edited any time
  trades/<day>.json     [{n, pattern, verdict, lesson}]: a note per discussed trade, to find similar trades later

Every change becomes a commit: what Tradesk saved before a turn ("Tradesk"), what the turn changed ("Mentor"), a
restore. The history lives outside the store (MENTOR_STORE_GIT): the agent can write the store, never the repository,
so it cannot plant a hook or a config that git would run.
"""
import os, re, subprocess, threading

STORE = os.environ.get('MENTOR_STORE', '/src/mentor/review')
GIT = os.environ.get('MENTOR_STORE_GIT', '/srv/review.git')
DAY = re.compile(r'^\d{4}-\d{2}-\d{2}$')
SHA = re.compile(r'^[0-9a-f]{7,40}$')
WHO = {'Mentor': 'mentor@tradesk.local', 'Tradesk': 'tradesk@tradesk.local'}


class Store:
    def __init__(self, root=STORE, gitdir=GIT):
        self.root, self.gitdir, self.lock = root, gitdir, threading.Lock()

    def git(self, *args, check=True):
        cmd = ['git', '--git-dir', self.gitdir, '--work-tree', self.root, '-c', 'core.hooksPath=/dev/null',
               '-c', 'core.fsmonitor=false', '-c', 'safe.directory=*', '-c', 'user.name=Mentor', '-c', f"user.email={WHO['Mentor']}", *args]
        return subprocess.run(cmd, capture_output=True, text=True, check=check, timeout=60)

    def ensure(self):
        """the repository, made on first use with the store's current files as its first commit"""
        os.makedirs(self.root, exist_ok=True)
        if not os.path.exists(os.path.join(self.gitdir, 'HEAD')):
            os.makedirs(self.gitdir, exist_ok=True)
            self.git('init', '-q', '-b', 'main')
            with open(os.path.join(self.gitdir, 'info', 'exclude'), 'a') as f: f.write('*.tmp\n.*\n')  # half-written files
        if self.git('rev-parse', '--verify', '-q', 'HEAD', check=False).returncode:
            self.commit('The review store as it was', 'Tradesk')

    def commit(self, message, who='Mentor', body=''):
        """everything changed since the last commit as one commit; its id, or None when nothing changed"""
        with self.lock:
            self.git('add', '-A')
            if not self.git('diff', '--cached', '--quiet', check=False).returncode: return None
            self.git('commit', '-q', '--no-verify', f'--author={who} <{WHO[who]}>', '-m', message, *(('-m', body) if body else ()))
            return self.git('rev-parse', 'HEAD').stdout.strip()

    def changed(self, sha):
        """the files a commit changed"""
        return self.git('show', '--name-only', '--format=', sha).stdout.split()

    # ---- the day reviews
    def _rel(self, day): return f'records/{day}.md'

    def records(self):
        """[{day, title, summary}] of every review: the first heading, the first paragraph after it"""
        out, folder = [], os.path.join(self.root, 'records')
        for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            day = name[:-3]
            if not (name.endswith('.md') and DAY.match(day)): continue
            title, summary = _head(open(os.path.join(folder, name), encoding='utf-8', errors='replace').read())
            out.append({'day': day, 'title': title or day, 'summary': summary})
        return out

    def record(self, day, version=None):
        """the review's text now, or at `version`; None when there is none"""
        if not DAY.match(day): return None
        if version:
            if not SHA.match(version): return None
            r = self.git('show', f'{version}:{self._rel(day)}', check=False)
            return r.stdout if r.returncode == 0 else None
        path = os.path.join(self.root, self._rel(day))
        return open(path, encoding='utf-8', errors='replace').read() if os.path.exists(path) else None

    def versions(self, day):
        """[{sha, t, who, message}] of the commits that changed the review, newest first"""
        if not DAY.match(day): return []
        r = self.git('log', '--format=%H%x1f%ct%x1f%an%x1f%s', '--', self._rel(day), check=False)
        rows = [line.split('\x1f') for line in r.stdout.splitlines() if line]
        return [{'sha': s, 't': int(t), 'who': who, 'message': m} for s, t, who, m in rows]

    def restore(self, day, sha):
        """the review as it was at `sha`, committed as a new version; the new commit's id, or None"""
        text = self.record(day, sha)
        if text is None: return None
        with self.lock:
            path = os.path.join(self.root, self._rel(day))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + '.tmp', 'w', encoding='utf-8') as f: f.write(text)
            os.replace(path + '.tmp', path)
        was = self.git('log', '-1', '--format=%s', sha).stdout.strip()
        return self.commit(f'Restored: {was}' if was else f'Restored {sha[:7]}', 'Tradesk')


def _head(text):
    """(the first heading, the first paragraph after it, up to 200 characters)"""
    title, para, lines = '', [], text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith('#'):
            title = line.lstrip('#').strip()
            for rest in lines[i + 1:]:
                if not rest.strip():
                    if para: break
                    continue
                if rest.startswith(('#', '```', '|', '>')): break
                para.append(rest.strip())
            break
    summary = ' '.join(para)
    summary = re.sub(r'\*\*([^*]+)\*\*', r'\1', summary)
    return title, summary[:200] + ('…' if len(summary) > 200 else '')


store = Store()
