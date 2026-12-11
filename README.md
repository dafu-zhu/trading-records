# Trading Records

Daily reviews of my QQQ 0DTE option trades, driven from NQ, as a static site. No framework, no tracking.

- Site: https://dafuzhu.com/trading-records/
- Home page: [`index.html`](index.html), one entry per record, newest first
- Records: [`pages/`](pages/), one file each: a PDF written in LaTeX, or HTML for the records up to 2026-12-10
- Record list: [`records.json`](records.json), read by Tradesk's Mentor panel (Records tab)

The repository and the site are both public.

## Add a record

1. Save the record as `pages/trade-review-YYYY-MM-DD.pdf`.
2. Add it at the top of [`records.json`](records.json): `day`, `title`, `file`, `trades` (round trips), `pnl`
   (dollars) and a one-line `summary`.
3. In `index.html`, copy an existing `.entry` to the top of its month and change the link, title, summary and date.
   If the month is new, copy a whole `<section>`.
4. Commit to `main`. GitHub Pages publishes it within a minute or two
   (Settings → Pages → Deploy from a branch → `main` / `(root)`), and the Mentor's Records tab shows it within
   5 minutes.

The review data come from [`tools/review`](tools/review/README.md): data from the server, then the facts.

## Mentor chat

[`chat/`](chat/README.md) is the service behind Tradesk's Mentor panel; its code is here, its data and secrets are not.

## Search engines and privacy

The HTML records carry a `noindex` tag that asks search engines not to list them; a PDF cannot carry that tag. Neither
stops anyone from opening a record: anyone with the link can read every record, and anyone can read the repository.
Never put account numbers, keys or passwords in a record.
