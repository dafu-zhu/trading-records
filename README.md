# Trading Records

Daily reviews of my QQQ 0DTE option trades, driven from NQ, as a static site. No framework, no tracking.

- Site: https://dafuzhu.com/trading-records/
- Home page: [`index.html`](index.html), one entry per record, newest first
- Records: [`pages/`](pages/), one HTML file each, with interactive charts
- Record list: [`records.json`](records.json), read by Tradesk's Review page (Records)

The repository and the site are both public.

## Add a record

From 2026-12-12 the day reviews are written with the mentor in Tradesk and stay private there
([`chat/`](chat/README.md), the review store); this site keeps the records published before. The steps below
publish a record here by hand.

1. Write the review in `src/YYYY-MM-DD/body.html` and build it with
   [`tools/review/page.py`](tools/review/page.py), which writes `pages/trade-review-YYYY-MM-DD.html`
   ([`tools/review`](tools/review/README.md)).
2. Add it at the top of [`records.json`](records.json): `day`, `title`, `file`, `trades` (round trips), `pnl`
   (dollars) and a one-line `summary`.
3. In `index.html`, copy an existing `.entry` to the top of its month and change the link, title, summary and date.
   If the month is new, copy a whole `<section>`.
4. Commit to `main`. GitHub Pages publishes it within a minute or two
   (Settings → Pages → Deploy from a branch → `main` / `(root)`), and Tradesk's Records page shows it within
   5 minutes.

The review data come from [`tools/review`](tools/review/README.md): data from the server, then the facts.

## Mentor chat

[`chat/`](chat/README.md) is the service behind Tradesk's Review page; its code is here, its data and secrets are not.

## Search engines and privacy

The records carry a `noindex` tag that asks search engines not to list them. It does not stop anyone from opening a
record: anyone with the link can read every record, and anyone can read the repository.
Never put account numbers, keys or passwords in a record.
