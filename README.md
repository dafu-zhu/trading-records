# Trading Records

Daily reviews of my QQQ 0DTE option trades, driven from NQ, as a static site. Plain HTML: no framework, no tracking.

- Site: https://dafuzhu.com/trading-records/
- Home page: [`index.html`](index.html), one entry per record, newest first
- Records: [`pages/`](pages/), one self-contained HTML file each (charts are embedded)

The repository and the site are both public.

## Add a record

1. Save the record as `pages/trade-review-YYYY-MM-DD.html`.
2. In its `<head>`, after `<meta charset="utf-8">`, add:

   ```html
   <meta name="viewport" content="width=device-width, initial-scale=1">
   <meta name="robots" content="noindex, nofollow, noarchive, nosnippet, noimageindex">
   ```

3. At the start of its `<body>`, add the link back to the home page:

   ```html
   <p style="font-size:14px;margin:0 0 6px"><a href="../" style="color:inherit">← Trading records</a></p>
   ```

4. In `index.html`, copy an existing `.entry` to the top of its month and change the link, title, summary and date.
   If the month is new, copy a whole `<section>`.
5. Commit to `main`. GitHub Pages publishes it within a minute or two
   (Settings → Pages → Deploy from a branch → `main` / `(root)`).

The review pages are built with [`tools/review`](tools/review/README.md): data from the server, the facts, then the page.

## Mentor chat

[`chat/`](chat/README.md) is a private chat page about these trades; its code is here, its data and secrets are not.

## Search engines and privacy

The `noindex` tag asks search engines not to list the pages. It does not stop anyone from opening them: anyone with
the link can read every record, and anyone can read the repository. Never put account numbers, keys or passwords in a
record.
