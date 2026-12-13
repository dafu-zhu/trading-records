"""The mentor's fuzzy search over the trader's books (user 2026-12-13): an MCP server on stdio with one tool,
search_books, started by each mentor process (`python booksearch.py <books folder>`).

It searches the books as books.py writes them (books/<book>/pNNN.txt, a paragraph per line) and is forgiving where
Grep is exact:
  - case, hyphens and punctuation are ignored, and words are cut to their stem (Snowball English): "Double-
    Distribution Trend Days" matches "double distribution trend day", "accepted" matches "acceptance";
  - a query word also matches book words spelled close to it (typos such as "distrubution"), by similarity
    (rapidfuzz);
  - paragraphs are ranked by BM25 over the query's words, then by how many of the words they hold and whether they
    hold them in the query's order.
Each hit is a paragraph with its book and PDF page, so the mentor reads the page and cites it.
"""
import math, os, re, sys, unicodedata
from collections import Counter, defaultdict
from functools import cache

import snowballstemmer
from rapidfuzz import fuzz, process

STOP = set('a an and are as at be been but by can do does for from had has have how i if in into is it its may more '
           'most no not of on or so such than that the their them then there these they this to was we were what when '
           'where which while who why will with would you your'.split())
SIMILAR = 84  # a book word this close to a query word (rapidfuzz ratio, 0-100) counts as a match, weighted by closeness


stem = cache(snowballstemmer.stemmer('english').stemWord)  # trades, traded, trading -> trade


def words(text):
    text = unicodedata.normalize('NFKD', text.lower()).encode('ascii', 'ignore').decode()
    return [stem(w) for w in re.findall(r'[a-z0-9]+', text)]


class Library:
    """every paragraph of every book, with BM25 statistics"""

    def __init__(self, root):
        self.paras, self.titles = [], {}  # (book, page, text, stems)
        for book in sorted(os.listdir(root)):
            folder = os.path.join(root, book)
            if book.startswith('.') or not os.path.isdir(folder): continue
            try: self.titles[book] = open(os.path.join(folder, 'README.md')).readline()[2:].strip()
            except OSError: self.titles[book] = book
            for f in sorted(os.listdir(folder)):
                if not re.fullmatch(r'p\d+\.txt', f): continue
                for line in open(os.path.join(folder, f)).read().split('\n'):
                    if line.strip(): self.paras.append((book, int(f[1:-4]), line.strip(), words(line)))
        self.df = Counter(w for *_, ws in self.paras for w in set(ws))
        self.avg = sum(len(ws) for *_, ws in self.paras) / max(1, len(self.paras))
        self.vocab = list(self.df)

    def idf(self, w):
        return math.log(1 + (len(self.paras) - self.df[w] + 0.5) / (self.df[w] + 0.5))

    def expand(self, q):
        """the book words a query word matches, with weights: itself, and close spellings for words of 5+ letters"""
        out = {q: 1.0} if q in self.df else {}
        if len(q) >= 5:
            for v, score, _ in process.extract(q, self.vocab, scorer=fuzz.ratio, score_cutoff=SIMILAR, limit=6):
                out[v] = max(out.get(v, 0), score / 100)
        return out

    def search(self, query, book=None, limit=8):
        qs = [w for w in dict.fromkeys(words(query)) if w not in STOP] or words(query)
        terms = [self.expand(q) for q in qs]
        scores = defaultdict(float)
        for i, (b, _, _, ws) in enumerate(self.paras):
            if book and b != book: continue
            tf, n, s, held = Counter(ws), len(ws), 0.0, 0
            for exp in terms:
                best = max((wt * self.idf(v) * tf[v] * 2.2 / (tf[v] + 1.2 * (0.25 + 0.75 * n / self.avg))
                            for v, wt in exp.items() if tf[v]), default=0.0)
                s += best; held += best > 0
            if not held: continue
            s *= (held / len(terms)) ** 2  # paragraphs with all the words first
            if len(terms) > 1 and self._in_order(ws, terms): s *= 1.5
            scores[i] = s
        return sorted(scores, key=scores.get, reverse=True)[:limit]

    @staticmethod
    def _in_order(ws, terms):
        """the query's words appear next to each other, in order, somewhere in the paragraph"""
        for start in range(len(ws) - len(terms) + 1):
            if all(ws[start + k] in exp for k, exp in enumerate(terms)): return True
        return False


def excerpt(text, query, size=600):
    """the paragraph, or a window of it around the first query word"""
    if len(text) <= size: return text
    low, at = text.lower(), -1
    for q in words(query):
        at = low.find(q[:max(4, len(q) - 1)])
        if at >= 0: break
    start = max(0, min(at - size // 3, len(text) - size)) if at >= 0 else 0
    return ('…' if start else '') + text[start:start + size].strip() + ('…' if start + size < len(text) else '')


def answer(lib, query, book=None, limit=8):
    hits = lib.search(query, book, max(1, min(limit, 20)))
    if not hits: return f'No passage matches "{query}". Try other words for the idea.'
    out = []
    for i in hits:
        b, page, text, _ = lib.paras[i]
        out.append(f'## {lib.titles[b]}: PDF p. {page} (books/{b}/p{page:03d}.txt)\n{excerpt(text, query)}')
    return '\n\n'.join(out) + '\n\nRead the page (and the next one when a passage runs on) before quoting or citing it.'


if __name__ == '__main__':
    from mcp.server import MCPServer
    mcp = MCPServer('library')
    library = cache(lambda: Library(sys.argv[1]))  # built at the first search

    @mcp.tool()
    def search_books(query: str, book: str = '', limit: int = 8) -> str:
        """Fuzzy search of the trader's books (text by PDF page). Case, hyphens, word endings and small misspellings do
        not matter; paragraphs holding all the query's words, in order, rank first. `query`: a few words naming the
        idea ("double distribution single prints"). `book`: a folder name from books/README.md to search one book.
        Returns the best paragraphs, each with its book and PDF page."""
        return answer(library(), query, book or None, limit)

    mcp.run()
