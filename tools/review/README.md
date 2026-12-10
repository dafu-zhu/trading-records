# Review tool

Builds a day's trade review page from the Tradesk server's data. Three commands, run with Tradesk's research
Python (numpy + `research/lob/deepm.py`; set `TRADESK` if the repo is not at `~/GitHub/tradesk`):

```sh
PY=~/GitHub/tradesk/research/.venv/bin/python
cd tools/review
$PY fetch.py 2026-12-10      # data/2026-12-10/: NQ prints (the day + the day before), trigger journal, round trips
$PY facts.py 2026-12-10      # prints the facts the review is written from
$PY page.py  2026-12-10      # src/2026-12-10/ -> pages/trade-review-2026-12-10.html
```

`data/` is not committed: the prints are licensed market data.

## What is computed (`core.py`)

- NQ 40-tick range bars chained from the day before (as the app builds them), Deep-M zones, price speed (points per
  second over 10 s), tick wiggles, 1-minute bars with volume and big trades (same-side prints 5 ms apart or less,
  40+ contracts).
- The previous day's value area from its 09:30–16:00 prints: 70 % of the volume around the POC.
- Each round trip: NQ at the entry and exit fills, best and worst open profit, and the stop / take-profit line as it
  was moved (trigger journal).
- Every zone retest held with a stop 2 points beyond the zone, trailed behind each new zone.

## The two source files of a page (`src/<day>/`)

`body.html` is the page's text. Placeholders: `{{DAYKEY}}`, `{{DAYCHART}}`, `{{TRADES}}`, and `{{NAME}}` for each
chart in `notes.json` → `charts`.

`notes.json`:

- `trades`: per trade number `{enter, why, better, exit}`. `better` is `null`, a text (`"Skip."`) or
  `{t: "10:01:19", p: 26910.5, text}` (drawn as ◆ on the trade's chart).
- `day`: the day chart's `from`, `vlines` (times), extra `key` items and `marks`.
- `charts`: extra range charts (missed trades): `from`, `to`, `pad` (bars before / after), `key`, `marks`, `lines`.
  Times are `HH:MM:SS` ET; colours are `blue`, `orange`, `ink` or a hex value.

Key items are `[icon, colour, text]`; icons: `up dn x X o d line dash thin vl box later vol`.
Chart format and symbols: the header of `../review-charts.js`. The page head (styles) is `head.html`.

After `page.py`, add the entry to `index.html` (see the repository README).
