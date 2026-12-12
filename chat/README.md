# Mentor chat service

The service behind Tradesk's Mentor panel: a trading mentor (Claude) that talks with the trader about their own
trades. It stores the chats, runs a read-only Claude Code for each question, and serves the written records. The
mentor can read the day's trade files, the records and the Tradesk source; it cannot place orders, change files or
reach the engine's API.

Tradesk is the only client. The container publishes no port: Tradesk's backend reaches it on the private Docker
network `tradesk-mentor`, after Tradesk's own login check, so the service has no login of its own. The panel, the
proxy and the trade log handover are described in Tradesk's `docs/mentor.md`.

The code is public (this repository). Every secret stays in files on the server that are not in git.

## Status, 2026-12-11

Moved behind Tradesk and tested locally (the Tradesk panel against a local copy of this service). Not deployed: the
server still runs the 2026-12-10 version at `mentor.dafuzhu.com`, which this deploy retires.

## How it works

```mermaid
flowchart LR
  T[Tradesk backend] -->|/api/*, network tradesk-mentor| S[server.py in the mentor container]
  T -->|writes trade logs| F[(tradelog folder, mounted read-only)]
  S -->|starts one process per question| CLI[claude -p with Read, Grep, Glob only]
  P[prepare.py] -->|reads trade logs, NQ prints, journal| F
  P -->|builds a text folder per day| W[work folder: days, records, uploads, tradesk]
  CLI -->|reads| W
  X[export.sh on the host, cron] -->|git pull, Tradesk source copy| W
```

*The mentor only reads a work folder; Tradesk, a host script and `prepare.py` fill it.*

1. Tradesk passes a question to [`app/server.py`](app/server.py), which stores it in the chat's JSON file. Tradesk
   has just written the trade logs (`<day>.json`: the round trips) into the folder mounted at `/src/tradelog`.
2. [`app/prepare.py`](app/prepare.py) rebuilds the folder of every day whose sources changed. A day folder always has
   `trades.json`, and `journal.txt` when the trigger journal has the day. When the NQ prints of the day and the day
   before are on the server, it also has `facts.txt` (from [`tools/review/facts.py`](../tools/review/facts.py)) and
   `minutes.csv`; otherwise `facts.txt` says the prints are missing.
3. The server starts the Claude Code command-line program for that one question, with the mentor's instructions from
   [`app/mentor.md`](app/mentor.md). The program gets three tools: read a file, search file contents, find files. It
   has no shell, no write tool, no web access and no MCP servers, and its file tools are confined to the folders below.
4. The answer streams to Tradesk as server-sent events and is saved even if the page closes. Its first part names
   the trade log it used (day, round trips, P&L).
5. A follow-up question resumes the same Claude Code session, so the mentor remembers the chat.
6. For a chart, the mentor writes a `chart` code block holding the numbers as JSON (format in `app/mentor.md`);
   Tradesk draws it.

### What the mentor can read

| Folder | Content | Written by |
|---|---|---|
| `days/<day>/` | round trips, journal, and with NQ prints the facts and one-minute bars | `prepare.py` |
| `records/` | the written records (`pages/` of this repository) | this repository |
| `reviews/<day>/` | the sources of some records (`src/`) | this repository |
| `uploads/<id>/` | files attached in the chat (PDF, images, text; 32 MB each) | `server.py` |
| `tradesk/` | tracked source files of Tradesk (`core`, `backend`, `frontend/src`, `docs`, `strategy`) | [`deploy/export.sh`](deploy/export.sh), with `git archive` (no `.env`, no data) |

### The records

[`../records.json`](../records.json) lists the records, newest first: `day`, `title`, `file` (in `pages/`), `trades`,
`pnl` and a one-line `summary`. `GET /api/records` returns the entries whose file exists, and as `pending` the days
with trades that have no record. `GET /api/records/<file>` returns the file. `export.sh` pulls this repository every
5 minutes, so a pushed record shows in Tradesk within that time.

### Where the secrets are

| Secret | Place on the server | In git |
|---|---|---|
| Claude login token | `~/.mentor_secrets`, mode 600 | no |
| Chats | `chat/data/chats/` | no |
| Day folders, Tradesk source copy | `chat/data/` | no |

The Claude login is the trader's Claude subscription, so the mentor's use counts against that subscription's limits.

## Deploy

The server is the one that runs Tradesk. Run the steps after the market closes, and deploy Tradesk first: its
`docker-compose.yml` creates the network `tradesk-mentor`, and its backend writes the trade logs.

1. **Claude login.** On a machine with a browser, run `claude setup-token` and sign in. On the server, write the
   token into `~/.mentor_secrets` as one line, `CLAUDE_CODE_OAUTH_TOKEN=<token>`, and `chmod 600` the file.
2. **Code.** Clone this repository to `~/apps/trading-records` on the server. Copy Tradesk's
   `research/lob/__init__.py` and `research/lob/deepm.py` into `chat/data/lib/research/lob/` (the zone code that
   `tools/review/core.py` imports; it is not in this repository).
3. **Start.** In `chat/`, run `deploy/install.sh`. It checks the steps above and the network, creates the trade log
   folder, installs the cron line for `export.sh`, runs it once, and builds and starts the container.

To update: `git pull`, then `deploy/install.sh` again.

## Run locally

Needs the `claude` program signed in. Point the folders at local copies and start the server in `chat/`:

```sh
export MENTOR_DATA=/tmp/mentor/data MENTOR_FILLS=/tmp/mentor/tradelog MENTOR_NQ=/tmp/mentor/nq \
       MENTOR_JOURNAL=/tmp/mentor/journal MENTOR_REPO=$PWD/.. TRADESK=~/GitHub/tradesk
uv run --with starlette --with uvicorn --with numpy uvicorn app.server:app --port 8780
```

`MENTOR_FILLS` holds the `<day>.json` trade logs (`{"day", "trades"}`, as Tradesk writes them), `MENTOR_NQ` the
`<day>.<contract>.bin` files and `MENTOR_JOURNAL` the `<day>.jsonl` files. Then run Tradesk's backend with
`TSK_MENTOR_URL=http://127.0.0.1:8780`.

## Settings

Tradesk's panel sends a model and an effort with each question; the server accepts only those listed in
`app/server.py` (`MODELS`, `EFFORTS`).

| Variable | Meaning | Default |
|---|---|---|
| `MENTOR_MODEL` | model when none is sent | the Claude Code default |
| `MENTOR_EFFORT` | reasoning effort when none is sent | the Claude Code default |
| `MENTOR_FILLS` | folder of the trade logs | `/src/tradelog` |
| `MENTOR_SHARED` | Tradesk's `cache/mentor` folder: `review/` (report cards, thoughts) and `library/` (books), linked into the work folder | `/src/mentor` |

## Change log

- 2026-12-11 evening: Tradesk's Review page. The mentor also reads `review/` (report cards, thoughts) and `library/`
  (books) from Tradesk's `cache/mentor` folder, mounted read-only; its instructions add the daily review routine, the
  trap rule and the blocks `trade-chart`, `ev`, `report-card`.
- 2026-12-11: moved behind Tradesk (Mentor panel). Removed: the service's own page, password login and Caddy address
  (`mentor.dafuzhu.com`), and `export.sh` fetching the round trips (Tradesk writes them before every question).
  Added: the records list (`records.json`, `/api/records`).
- 2026-12-10: first version, its own page at `mentor.dafuzhu.com` behind a password.
