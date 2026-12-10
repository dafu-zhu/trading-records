# Mentor chat

A private chat page where the trader talks with a trading mentor about their own trades. The mentor is Claude, run
on the trading server with read-only access to the day's trade files, the written reviews and the Tradesk source.
It cannot place orders, change files or reach the engine's API.

The code is public (this repository). Access is private: the page sits behind a password, and every secret stays in
files on the server that are not in git.

## Status, 2026-12-10

Built and tested on a development machine: login, stored chats, streamed answers, follow-up questions, and refusal
of reads outside the mentor's folders. Not deployed yet. The container image has not been built yet (no Docker on
the development machine), so the first build happens in step 4 below.

## How it works

```mermaid
flowchart LR
  B[Browser] -->|HTTPS, password cookie| C[Caddy on the host]
  C -->|proxies to localhost:8780| S[server.py in the mentor container]
  S -->|starts one process per question| CLI[claude -p with Read, Grep, Glob only]
  CLI -->|reads| W[work folder: days, reviews, tradesk]
  X[export.sh on the host, cron] -->|writes fills and source copy| W
  P[prepare.py] -->|builds a text folder per day| W
```

*The mentor only reads a work folder; a host script and `prepare.py` fill that folder.*

1. The browser sends a question to [`app/server.py`](app/server.py). The server stores it in the chat's JSON file.
2. Before each answer, [`app/prepare.py`](app/prepare.py) rebuilds the text folder of every day whose source files
   changed. A day folder holds `facts.txt` (the output of [`tools/review/facts.py`](../tools/review/facts.py)),
   `minutes.csv`, `journal.txt` and `trades.json`.
3. The server starts the Claude Code command-line program for that one question, with the mentor's instructions from
   [`app/mentor.md`](app/mentor.md). The program gets three tools: read a file, search file contents, find files.
   It has no shell, no write tool, no web access and no MCP servers, and its file tools are confined to the work
   folder, the reviews and the Tradesk source copy.
4. The server passes the answer to the browser as it is written. The answer is saved even if the browser closes.
5. A follow-up question resumes the same Claude Code session, so the mentor remembers the chat.
6. For a chart, the mentor writes a `chart` code block holding the numbers as JSON, and
   [`app/static/app.js`](app/static/app.js) draws it as a bar or line chart (the format is in `app/mentor.md`).

### What the mentor can read

| Folder in the work folder | Content | Written by |
|---|---|---|
| `days/<day>/` | facts, one-minute NQ bars, trigger journal, round trips | `prepare.py`, from the engine's files mounted read-only and from `data/fills/` |
| `reviews/<day>/body.html` | the written review of a day | this repository's [`src/`](../src/) |
| `uploads/<id>/` | files attached in the chat (PDF, images, text; 32 MB each) | `server.py`, from the page's + button |
| `tradesk/` | tracked source files of Tradesk (`core`, `backend`, `frontend/src`, `docs`, `strategy`) | [`deploy/export.sh`](deploy/export.sh), with `git archive` (no `.env`, no data) |

The round trips come from the Tradesk app container, which the mentor's container cannot reach. So
[`deploy/export.sh`](deploy/export.sh) runs on the host every 5 minutes during the session, asks the app for the
day's round trips with [`tools/review/fills.py`](../tools/review/fills.py) (it only reads), and writes
`data/fills/<day>.json`. Today's chat therefore lags the engine by up to 5 minutes.

### Where the secrets are

| Secret | Place on the server | In git |
|---|---|---|
| Password | `chat/data/auth.json`, a scrypt hash | no (`data/` is ignored) |
| Claude login token | `~/.mentor_secrets`, mode 600 | no |
| Chats | `chat/data/chats/` | no |
| Day folders, fills, Tradesk source copy | `chat/data/` | no |

The Claude login is the trader's Claude subscription, so the mentor's use counts against that subscription's limits.

## Deploy

The server is the one that runs Tradesk. Run the steps after the market closes.

1. **Address.** Add a DNS A record for the chat's name pointing at the server. Add
   [`deploy/Caddyfile.snippet`](deploy/Caddyfile.snippet) to `/etc/caddy/Caddyfile` and reload Caddy.
2. **Claude login.** On a machine with a browser, run `claude setup-token` and sign in. On the server, write the
   token into `~/.mentor_secrets` as one line, `CLAUDE_CODE_OAUTH_TOKEN=<token>`, and `chmod 600` the file.
3. **Code.** Clone this repository to `~/apps/trading-records` on the server. Copy Tradesk's
   `research/lob/__init__.py` and `research/lob/deepm.py` into `chat/data/lib/research/lob/` (the zone code that
   `tools/review/core.py` imports; it is not in this repository).
4. **Start.** In `chat/`, run `deploy/install.sh`. It builds and starts the container, installs the cron line for
   `export.sh` and runs it once.
5. **Password.** `docker exec -it mentor-chat python -m app.auth set-password`. Until a password is set, every
   request is refused.
6. **Earlier days.** `deploy/export.sh 2026-12-09` writes the round trips of a past day. The day's and the previous
   day's NQ files must still be in the engine's `live/futures/NQ` folder.

To update: `git pull`, then `deploy/install.sh` again.

## Run locally

Needs the `claude` program signed in, and one day fetched with [`tools/review/fetch.py`](../tools/review/fetch.py).
Point the folders at local copies and start the server in `chat/`:

```sh
export MENTOR_DATA=/tmp/mentor/data MENTOR_NQ=/tmp/mentor/nq MENTOR_JOURNAL=/tmp/mentor/journal \
       MENTOR_REPO=$PWD/.. TRADESK=~/GitHub/tradesk MENTOR_INSECURE_COOKIE=1
uv run --with starlette --with uvicorn --with numpy python -m app.auth set-password
uv run --with starlette --with uvicorn --with numpy uvicorn app.server:app --port 8732
```

`MENTOR_NQ` holds the `<day>.<contract>.bin` files, `MENTOR_JOURNAL` the `<day>.jsonl` files, and
`$MENTOR_DATA/fills/<day>.json` the `fills.json` of each fetched day.

## Settings

The page has a model and effort menu under the input box; the choice is sent with each question and kept in
the browser. The server accepts only the models and efforts listed in `app/server.py`.

| Variable | Meaning | Default |
|---|---|---|
| `MENTOR_MODEL` | model when the page sends none | the Claude Code default |
| `MENTOR_EFFORT` | reasoning effort when the page sends none | the Claude Code default |
| `MENTOR_INSECURE_COOKIE` | `1` lets the login cookie travel over http; local tests only | off |
