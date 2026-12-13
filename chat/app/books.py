"""The library's books as text, one file per PDF page, for the mentor to search and cite (user 2026-12-13).

  books/README.md              every book: its folder, title, pages
  books/<book>/README.md       the book's title, its PDF file, its contents (chapters with their PDF pages) and the
                               pages without text (figures, scans)
  books/<book>/p045.txt        the text of PDF page 45

Page numbers are the PDF's (the page a PDF viewer shows, 1 = the first page of the file), never the printed ones:
the trader opens the cited page in Tradesk to see its figures and tables, which the text does not hold. A page's text
is reflowed: a paragraph (a text block of the PDF) is one line, the printed line breaks and the hyphens of split words
removed, and typographic ligatures spelled out (ﬁ -> fi), so a search for a phrase finds it where the printed line
broke. A book is rebuilt when its PDF changes (size or time), in a
subprocess (`python -m app.books build <pdf>`): a damaged PDF cannot take the server down.
"""
import json, os, re, shutil, subprocess, sys, unicodedata

from . import prepare

LIBRARY = os.path.join(os.environ.get('MENTOR_SHARED', '/src/mentor'), 'library')
OUT = os.path.join(prepare.WORK, 'books')
EMPTY = 40  # a page with fewer characters of text is a figure, a scan or blank


def slug(pdf):
    return re.sub(r'[^a-z0-9]+', '-', os.path.splitext(os.path.basename(pdf))[0].lower()).strip('-')


def reflow(blocks):
    """the page's paragraphs (its text blocks, in reading order), one per line"""
    out = []
    for para in blocks:
        lines = [x.strip() for x in unicodedata.normalize('NFKC', para).split('\n') if x.strip()]
        if not lines: continue
        s = lines[0]
        for x in lines[1:]:
            if len(s) > 1 and s[-1] == '-' and s[-2].isalpha():  # a word split at the line end
                s = s[:-1] + x if x[:1].islower() else s + x      # impor-tant -> important; Double-Distribution stays
            else: s += ' ' + x
        out.append(s)
    return '\n\n'.join(out) + '\n'


def _stamp(pdf):
    st = os.stat(pdf)
    return json.dumps([st.st_size, int(st.st_mtime)])


def build(pdf):
    import pymupdf
    name, doc = slug(pdf), pymupdf.open(pdf)
    tmp, dest = os.path.join(OUT, f'.{name}.tmp'), os.path.join(OUT, name)
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    width, empty = max(3, len(str(doc.page_count))), []
    for i, page in enumerate(doc, 1):
        text = reflow(b[4] for b in page.get_text('blocks', sort=True) if b[6] == 0)  # text blocks, not images
        if len(text.strip()) < EMPTY: empty.append(i)
        with open(os.path.join(tmp, f'p{i:0{width}d}.txt'), 'w') as f: f.write(text)
    title = (doc.metadata or {}).get('title') or name.replace('-', ' ').capitalize()
    toc = [f"{'  ' * (lvl - 1)}- {t.strip()}: PDF p. {p}" for lvl, t, p in doc.get_toc() if p > 0]
    with open(os.path.join(tmp, 'README.md'), 'w') as f:
        f.write(f'# {title}\n\nPDF file: library/{os.path.basename(pdf)}. Pages: {doc.page_count} '
                f'(files p{1:0{width}d}.txt to p{doc.page_count:0{width}d}.txt; the number is the PDF page).\n\n')
        f.write('## Contents\n\n' + ('\n'.join(toc) if toc else 'The PDF has no outline.') + '\n\n')
        f.write('## Pages without text (figures, scans or blank)\n\n' + (', '.join(map(str, empty)) or 'none') + '\n')
        f.write(f'\n<!-- {_stamp(pdf)} -->\n')
    shutil.rmtree(dest, ignore_errors=True); os.replace(tmp, dest)
    return title, doc.page_count


def built(pdf):
    """the book's text is there and from this PDF"""
    try: return open(os.path.join(OUT, slug(pdf), 'README.md')).read().rstrip().endswith(f'<!-- {_stamp(pdf)} -->')
    except OSError: return False


def pdfs():
    return sorted(os.path.join(LIBRARY, f) for f in os.listdir(LIBRARY) if f.lower().endswith('.pdf')) if os.path.isdir(LIBRARY) else []


def pdf(name):
    """the PDF of the book whose folder is `name`, or None"""
    return next((p for p in pdfs() if slug(p) == name), None)


def refresh():
    """build the books whose PDF is new or changed, drop those whose PDF is gone, rewrite the list"""
    files = pdfs()
    os.makedirs(OUT, exist_ok=True)
    for pdf in files:
        if built(pdf): continue
        r = subprocess.run([sys.executable, '-m', 'app.books', 'build', pdf], cwd=os.path.dirname(os.path.dirname(__file__)),
                           capture_output=True, text=True, timeout=600)
        if r.returncode: print('books', os.path.basename(pdf), r.stderr[-600:], file=sys.stderr, flush=True)
    keep = {slug(p) for p in files}
    for d in os.listdir(OUT):
        if not d.startswith('.') and os.path.isdir(os.path.join(OUT, d)) and d not in keep: shutil.rmtree(os.path.join(OUT, d))
    rows = []
    for pdf in files:
        try: head = open(os.path.join(OUT, slug(pdf), 'README.md')).readline()[2:].strip()
        except OSError: continue
        rows.append(f'- `{slug(pdf)}/`: {head} (library/{os.path.basename(pdf)})')
    with open(os.path.join(OUT, 'README.md'), 'w') as f:
        f.write('# The library as text\n\nOne folder per book; each `pNNN.txt` is the text of PDF page NNN, a paragraph '
                'per line. Each folder\'s README.md has the contents with PDF pages.\n\n' + '\n'.join(rows) + '\n')


if __name__ == '__main__' and sys.argv[1:2] == ['build']:
    print(*build(sys.argv[2]))
