# Mentor chat service

The service behind Tradesk's Review page: a trading mentor (Claude) that reviews the trader's own trades with them.
It stores the chats, runs a Claude Code process for each question, and keeps the day reviews with their versions.

The mentor reads the day's trade files, the earlier records, the books and the Tradesk source. It writes only one
folder, the **review store** (day reviews, report cards, the trap list, trade notes), and every change it makes is a
git commit that can be restored. It has no internet: the day's market news comes from a separate **news reader**
that has the internet and none of the trader's data. That split is the gate that keeps the trader's data off the web.
The mentor cannot place orders or reach the engine's API.

Tradesk is the only client. The container publishes no port: Tradesk's backend reaches it on the private Docker
network `tradesk-mentor`, after Tradesk's own login check, so the service has no login of its own. The page, the
proxy and the trade log handover are described in Tradesk's `docs/mentor.md`.

The code is public (this repository). Every secret, chat and review stays in files on the server that are not in git.

## Status, 2026-12-13

- Deployed: the review store, the gate and the review versions (2026-12-12); side threads, attachment cleanup and
  previews (2026-12-12 night, a4dfd7a).
- Built and tested locally, not deployed: the books as text, the fuzzy book search, the books-first rule and page
  citations (below, "Books").

## How it works

```mermaid
flowchart LR
  T[Tradesk backend] -->|/api/*, network tradesk-mentor| S[server.py]
  T -->|writes trade logs, report cards, thoughts| R[(review store + trade logs)]
  S -->|one process per question| M[mentor: claude -p, Read Grep Glob Edit Write]
  S -->|one process per day, the date only| N[news reader: claude -p, WebSearch WebFetch]
  N -->|its answer, written by server.py| B[news/day.md]
  M -->|reads| W[work folder: days, news, records, uploads, tradesk, library, books]
  M -->|writes only| R
  S -->|commits after each answer| G[(review.git, outside the store)]
```

*The mentor reads everything and writes only the review store; the news reader sees only a date and the web.*

1. Tradesk passes a question to [`app/server.py`](app/server.py), which stores it in the chat's JSON file. Tradesk has
   just written the trade logs (`<day>.json`: the round trips) into the folder mounted at `/src/tradelog`.
2. [`app/prepare.py`](app/prepare.py) rebuilds the folder of every day whose sources changed. A day folder always has
   `trades.json`, and `journal.txt` when the trigger journal has the day. When the NQ prints of the day and the day
   before are on the server, it also has `facts.txt` (from [`tools/review/facts.py`](../tools/review/facts.py)) and
   `minutes.csv`; otherwise `facts.txt` says the prints are missing.
3. The server commits what the trader saved in Tradesk since the last commit (author "Tradesk"). If the newest traded
   day has no news brief yet, it runs the news reader first (the page shows "Reading the news").
4. The server starts the mentor for that one question, with its instructions from [`app/mentor.md`](app/mentor.md).
   It may write only inside the review store (a permission rule), never the trader's thoughts (a deny rule).
5. The answer streams to Tradesk as server-sent events and is saved even if the page closes. Its first part names the
   trade log it used. When the answer changed the review store, the server commits it (author "Mentor", subject = the
   question) and the answer's last part lists the changed files; the page then reloads the cards and the trap list.
6. A follow-up question resumes the same Claude Code session, so the mentor remembers the chat.

### Side threads

A side thread holds follow-up questions that should not fill the review's context (user 2026-12-12).

| Step | Review session | Side session |
|---|---|---|
| 1. Review: A, answer B | A, B | none |
| 2. Side question C, answer D + takeaway D-2 | A, B (unchanged) | A, B, C, D (a fork of the review) |
| 3. Next review message E | A, B, [D-2] E | kept, not read |

- A side thread is a chat with `parent` (the review chat's id). Its first message (`POST /api/chats/new/messages`
  with `"parent"`) runs `claude -p --resume <review session> --fork-session --session-id <its own>`: it starts with
  the whole review, and the review's session never sees it. Refused while the review is answering (a fork would copy
  a half-written turn).
- Each of its messages starts with a note: answer the side question and end with a ```` ```takeaway ```` block, one
  line of what the review should remember from the thread so far, or `none`. The page hides that block. The server
  keeps the last one as the chat's `takeaway`.
- The next review message names the side threads to carry (`"asides": [ids]`). The server puts their takeaways in
  that message's first line, keeps them on the message (`asides`), and marks each as sent so a takeaway goes once.
- The system prompt and the model stay the same in both threads, so the side thread's first turn reads the review's
  cached prefix like any review turn.
- `GET /api/chats` lists review chats only; deleting a review deletes its side threads.

### Uploads

`POST /api/uploads?name=` stores one file in `uploads/<id>/`. `GET /api/uploads/<id>` returns it (the page's
preview, before and after sending). `DELETE /api/uploads/<id>` deletes one not yet sent (the page calls it when an
attachment is taken off). A sent upload is marked and kept while its chat exists; an
upload never sent is deleted a day later; deleting a chat deletes its uploads.

### Books

The mentor searches the trader's books before it answers anything about method, and cites PDF pages, so the trader
can open the cited page with its figures and tables (user 2026-12-13). For example, asked about a zone between two
distributions, it finds
*Mind Over Markets* PDF p. 45 ("The single prints separating the two distributions in a Double-Distribution Trend day
become an important reference point…"), reads on to p. 46, and writes
`[Mind Over Markets, PDF p. 45](book:mind-over-markets/45)`; Tradesk shows that as a link that opens the PDF at
page 45.

[`app/books.py`](app/books.py) turns each PDF in `library/` into one folder in the work folder:

| File | Content |
|---|---|
| `books/README.md` | every book: its folder, title and PDF |
| `books/<book>/README.md` | the book's contents (the PDF outline, with PDF pages) and the pages without text (figures, scans) |
| `books/<book>/p045.txt` | the text of PDF page 45, a paragraph per line |

- **PDF pages, never printed pages.** File `p045.txt` is page 45 of the PDF as a viewer counts it (in *Mind Over
  Markets* that page is printed "25").
- **Text made searchable.** A paragraph is one line: printed line breaks and the hyphens of split words are removed,
  and ligatures are spelled out (`ﬁ` becomes `fi`), so a phrase is found where the printed line broke. The text comes
  from PyMuPDF; the five books are about 3.4 MB of text, built in about 10 s.
- **When it builds.** At start-up (in the background) and before each answer, for a PDF that is new or changed (size
  or time). Each book builds in its own subprocess, so a damaged PDF cannot stop the server. A book whose PDF is
  gone is removed.
- **Fuzzy search.** [`app/booksearch.py`](app/booksearch.py) gives the mentor one tool, `search_books`, an MCP
  server on stdio that each mentor process starts (`--mcp-config`). It ignores case, hyphens and punctuation, cuts
  words to their stem (Snowball English: "trades", "traded" and "trading" all match "trade"), matches misspellings by
  similarity (rapidfuzz, ratio 84 or more), and ranks paragraphs by BM25, then by how many of the query's words they
  hold and whether they hold them in order. Example: "double distribution single prints" returns *Mind Over Markets*
  PDF p. 45 and p. 46 first; "distrubution trend day" still finds p. 45. The index (about 6,300 paragraphs) builds at
  the first search in 0.4 s; a search takes 30 to 110 ms.
- **The books-first rule** ([`app/mentor.md`](app/mentor.md), "Their books first, always"): whenever a question or
  a trade touches method, the mentor searches the books before it answers, quotes the sentence or two that matter
  and cites only pages it read. A trade in a day review includes what the books say about its setup.
- `GET /api/library/<book>` returns a book's PDF by its folder name (404 for any other name), for the page's viewer.

### The gate

| Process | Tools | Can open | Input |
|---|---|---|---|
| mentor | Read, Grep, Glob, Edit, Write, `search_books` | the work folder (with the books as text), the review store, the library, the Tradesk source | the trader's question |
| news reader ([`app/news.py`](app/news.py)) | WebSearch, WebFetch | nothing: an empty working folder, its own empty CLI config | `Date: YYYY-MM-DD`, checked, plus [`app/news.md`](app/news.md) |

Both run with `--restricted` (no shell or code tools, file tools confined to the given folders), no MCP servers and no
settings files. Web text reaches the mentor only as the brief, which its instructions treat as data. The worst a
hostile page can do is mislead the mentor's writing, which is versioned and restorable.

The news reader writes today's brief after 16:10 ET, fills in traded days without one every 10 minutes, and retries a
failed day after 6 hours. Briefs are in `data/work/news/` (not in the review store).

### The review store

Tradesk's `cache/mentor/review/`, mounted read-write at `/src/mentor/review`. Its history is a git repository in
`cache/mentor/review.git`, mounted at `/srv/review.git`, outside every folder the mentor can open, so it cannot plant
a hook or a config that git would run. Git also runs with hooks off ([`app/store.py`](app/store.py)).

| File | Content | Written by |
|---|---|---|
| `records/<day>.md` | the day review: one per day, written at the wrap-up, edited any time | mentor |
| `trades/<day>.json` | a note per discussed trade (pattern, verdict, lesson), to find similar trades later | mentor |
| `cards.json` | the report cards | trader (Tradesk), mentor when asked |
| `traps.json` | the traps a card can name | mentor ([`deploy/install.sh`](deploy/install.sh) writes the first list) |
| `thoughts/<day>.json` | the thoughts written while trading | trader only |

### Records and versions

- `GET /api/records`: the day reviews of the review store (`file` = `<day>.md`, private), the older published
  records of [`../records.json`](../records.json) (HTML in `pages/`), and as `pending` the traded days without either.
- `GET /api/records/<file>`: a record's file; for a day review its Markdown, with `?v=<commit>` its text at that version.
- `GET /api/records/<day>.md/versions`: the commits that changed it, newest first.
- `POST /api/records/<day>.md/restore` `{"sha"}`: writes that version back as a new commit, so nothing is lost.

### What the mentor can read

| Folder | Content | Written by |
|---|---|---|
| `days/<day>/` | round trips, journal, and with NQ prints the facts and one-minute bars | `prepare.py` |
| `news/<day>.md` | the day's market news brief | the news reader |
| `review/` | the review store (above) | trader, mentor |
| `records/` | the older published records (`pages/` of this repository) | this repository |
| `reviews/<day>/` | the sources of some of them (`src/`) | this repository |
| `uploads/<id>/` | files attached in the chat (PDF, images, text; 32 MB each) | `server.py` |
| `library/` | the trader's books (PDF) | the trader, on the server |
| `books/<book>/` | the same books as text, a file per PDF page | `books.py` |
| `tradesk/` | tracked source files of Tradesk (`core`, `backend`, `frontend/src`, `docs`, `strategy`) | [`deploy/export.sh`](deploy/export.sh), with `git archive` (no `.env`, no data) |

### Where the secrets are

| Secret | Place on the server | In git |
|---|---|---|
| Claude login token | `~/.mentor_secrets`, mode 600 | no |
| Chats | `chat/data/chats/` | no |
| Day folders, news briefs, Tradesk source copy | `chat/data/` | no |
| Review store and its history | Tradesk's `data/cache/mentor/review/` and `review.git/` | no |

The Claude login is the trader's Claude subscription, so the mentor's and the news reader's use counts against that
subscription's limits.

## Deploy

The server is the one that runs Tradesk. Run the steps after the market closes, and deploy Tradesk first: its
`docker-compose.yml` creates the network `tradesk-mentor`, and its backend writes the trade logs.

1. **Claude login.** On a machine with a browser, run `claude setup-token` and sign in. On the server, write the
   token into `~/.mentor_secrets` as one line, `CLAUDE_CODE_OAUTH_TOKEN=<token>`, and `chmod 600` the file.
2. **Code.** Clone this repository to `~/apps/trading-records` on the server. Copy Tradesk's
   `research/lob/__init__.py` and `research/lob/deepm.py` into `chat/data/lib/research/lob/` (the zone code that
   `tools/review/core.py` imports; it is not in this repository).
3. **Start.** In `chat/`, run `deploy/install.sh`. It checks the steps above and the network, creates the trade log
   folder, the review store's folders and its first trap list, installs the cron line for `export.sh`, runs it once,
   and builds and starts the container. The server makes the store's git history on its first start.

To update: `git pull`, then `deploy/install.sh` again.

## Run locally

Needs the `claude` program signed in. Point the folders at local copies and start the server in `chat/`:

```sh
export MENTOR_DATA=/tmp/mentor/data MENTOR_FILLS=/tmp/mentor/tradelog MENTOR_NQ=/tmp/mentor/nq \
       MENTOR_JOURNAL=/tmp/mentor/journal MENTOR_REPO=$PWD/.. MENTOR_TRADESK=~/GitHub/tradesk \
       MENTOR_STORE=/tmp/mentor/review MENTOR_STORE_GIT=/tmp/mentor/review.git MENTOR_NEWS_CLI=~/.claude
uv run --with starlette --with uvicorn --with numpy --with pymupdf==2.2 --with rapidfuzz==3.14.7 \
       --with snowballstemmer==3.2.1 --with mcp==2.3.0 uvicorn app.server:app --port 8780
```

`MENTOR_FILLS` holds the `<day>.json` trade logs (`{"day", "trades"}`, as Tradesk writes them), `MENTOR_NQ` the
`<day>.<contract>.bin` files and `MENTOR_JOURNAL` the `<day>.jsonl` files. `MENTOR_NEWS_CLI=~/.claude` lets the news
reader use the local sign-in (on the server it uses the token). Then run Tradesk's backend with
`TSK_MENTOR_URL=http://127.0.0.1:8780` and `TSK_REVIEW_DIR` set to the same review store.

## Settings

Tradesk's page sends a model and an effort with each question; the server accepts only those listed in
`app/server.py` (`MODELS`, `EFFORTS`).

| Variable | Meaning | Default |
|---|---|---|
| `MENTOR_MODEL` | model when none is sent | the Claude Code default |
| `MENTOR_EFFORT` | reasoning effort when none is sent | the Claude Code default |
| `MENTOR_NEWS_MODEL` | the news reader's model | `claude-sonnet-5-5` |
| `MENTOR_FILLS` | folder of the trade logs | `/src/tradelog` |
| `MENTOR_SHARED` | Tradesk's `cache/mentor` folder; its `library/` (books) is linked into the work folder | `/src/mentor` |
| `MENTOR_STORE` | the review store | `/src/mentor/review` |
| `MENTOR_STORE_GIT` | the review store's git history | `/srv/review.git` |
| `MENTOR_NEWS_CLI` | the news reader's CLI config folder | `data/newsdesk-cli` |

## Change log

- 2026-12-13: the books as text with PDF pages, the fuzzy book search, the books-first rule for anything about
  method, and page citations the trader can open (user: the mentor had never opened a book; it must look in the
  books first, as a habit, and say which page to read). Replaced: reading the PDFs directly, which no chat had done.
- 2026-12-12 night: side threads (forked sessions, one takeaway line carried into the review); attachments taken
  off before sending, never sent, or of a deleted chat are deleted.
- 2026-12-12: the review store, the gate and versions (user 2026-12-11 night). The fixed daily review routine is gone:
  the mentor gathers the context (the constraint in force, the market from the news and earlier days, similar past
  trades), reviews trade by trade, and at "wrap up" writes the day review and trade notes; it fills cards and edits
  the trap list when asked. New day reviews stay private in Tradesk; the published records of Dec 7–10 stay as they
  are. Replaced: the read-only mentor (Read, Grep, Glob) and the read-only `review/` mount.
- 2026-12-11 evening: Tradesk's Review page. The mentor also reads `review/` (report cards, thoughts) and `library/`
  (books) from Tradesk's `cache/mentor` folder; its instructions add the trap rule and the blocks `trade-chart`, `ev`,
  `report-card`.
- 2026-12-11: moved behind Tradesk (Mentor panel). Removed: the service's own page, password login and Caddy address
  (`mentor.dafuzhu.com`), and `export.sh` fetching the round trips (Tradesk writes them before every question).
  Added: the records list (`records.json`, `/api/records`).
- 2026-12-10: first version, its own page at `mentor.dafuzhu.com` behind a password.
