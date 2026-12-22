# Feature 01 — Ingestion (WordPress → clean Documents)

**Status:** Done · **Package:** `app/ingestion/` · **CLI:** `python -m scripts.ingest`

## Purpose
Pull every page and post from the Farsight Africa WordPress site and turn them into clean,
structure-preserving text (`Document` objects) that later phases can chunk and embed.

## Flow
```
WordPressClient.fetch_all(post_type)      # EXTRACT  (wp_client.py)
   -> data/raw/<post_type>.json            # raw layer, untouched
   -> to_document(item, post_type)         # uses html_to_text (cleaner.py)
   -> _fill_from_live_page(doc)            # < 50 words? scrape the rendered page instead
        -> data/raw/html/<doc_id>.html     # raw layer for scraped pages
   -> _contact_document()                  # site footer (offices/emails/careers) as a doc
   -> drop docs still < 50 words           # menu-only hub pages, PDFs
   -> data/processed/documents.json        # list[Document]
   -> _report(docs)                        # word-count table
```
Entry point: `run_ingestion()` in `pipeline.py` → returns `list[Document]`.

## Components

### `wp_client.py` — `WordPressClient`
- `GET {wp_base_url}/{post_type}?per_page=100&page=N&_fields=id,title,link,content,modified`
- Reuses one `requests.Session`; sets `User-Agent` from settings.
- Retries (urllib3 `Retry`): `max_retries` on 429/500/502/503/504, `backoff_factor=1`, GET only.
- Pagination: reads `X-WP-TotalPages`; stops when `page >= total_pages`, or on HTTP 400 for
  `page > 1`. Sleeps `request_delay` between pages.
- Knows nothing about cleaning.

### `cleaner.py` — `html_to_text(raw_html) -> str`
Order matters:
0. `label_tabs`: Bootstrap tabs (`ul.nav-tabs` + `.tab-content > .tab-pane`) — each tab title
   is inserted as `### Title` at the top of its pane (paired via the link's `data-target`,
   else by order), title list removed. Panes with no visible tab are **removed** — e.g. the
   Leadership "Advisory Board" tab is commented out on the live site, so those bios are hidden
   from visitors and excluded here. Keep them by not decomposing untitled panes.
   Used by the service pages (Public Sector Advisory 6 tabs, Technology & Innovation 4,
   Strategic Communication 7) so every sub-service paragraph stays labelled for chunking.
1. Remove `JUNK_TAGS` entirely: script, style, noscript, iframe, form, svg, button.
2. `<br>` → newline.
3. `<h1>`–`<h6>` → `\n\n# … ######  Heading\n\n`.
4. `<li>` → `\n- item` (inner text joined with spaces).
5. `BLOCK_TAGS` (p, div, section, article, table, tr, blockquote, ul, ol) get a trailing blank line.
6. `html.unescape` entities, then `normalize_whitespace`: nbsp → space, collapse spaces/tabs,
   strip lines, max one blank line.

Inline tags (`<strong>`, `<a>`, …) keep their text on the same line.

### `pipeline.py`
- `to_document`: `id = f"{post_type}-{wp_id}"`, title HTML-unescaped, `url = item["link"]`.
- `_save_json`: creates parent dirs, UTF-8, `ensure_ascii=False`, indent 2.
- `MIN_WORDS = 50` — triggers the live-page fallback, and docs still under it are dropped (logged).
- `_fill_from_live_page`: most farsightafrica.com pages (Home, services, Leadership…) are
  rendered by the theme, so `content.rendered` is empty. We fetch `doc.url` and run
  `extract_main_html` → `html_to_text` → `drop_repeated_lines`. Keeps the WP text if the
  scrape isn't longer.
- `_contact_document`: footer of `settings.contact_url` → doc `id="site-contact"`,
  `source_type="site"`. Replaces the empty Contact Us page.

### Infographic images (`data/manual/image_text.json`)
Several pages put key facts **only inside images** (Service Overview map, ITAS modules,
non-tax revenue types, payment offering, Media Watch process, client logos). Scrapers can't
read pixels, so we keep a **hand-written** `{image src URL: transcription}` file (committed
to git). `html_to_text(html, image_text)` replaces each matching `<img>` with its text **in
place**, so it lands next to the surrounding paragraph. Images not in the file (photos,
decorative logos) are ignored.

To add one: find the `src` (e.g. `grep -o 'uploads/[^"]*\.png' data/raw/html/*.html`),
look at the image, add an entry, rerun ingest. Future: auto-caption with Gemini vision and
review the output before committing.

### Live-page helpers (`cleaner.py`)
- `extract_main_html(page_html)`: use `MAIN_SELECTOR` (`.thebody`, the theme's content
  column) if present, else `<body>`; then remove `CHROME_SELECTORS` (header, nav, footer,
  `.menusect` sub-menu, carousel controls). **Theme-specific** — if the site is redesigned,
  update these selectors first.
- `extract_footer_html(page_html)`: the `<footer>` only.
- `drop_repeated_lines(text)`: removes lines seen earlier (Home slider/cards render twice).
  Not used on the footer, where repeated emails are meaningful.
- `WordPressClient.fetch_html(url)`: same session/retries/delay as the REST calls.

## Output contract
`data/processed/documents.json`:
```json
[{"id": "pages-42", "source_type": "pages", "title": "About Us",
  "url": "https://farsightafrica.com/about-us/", "modified": "2025-03-01T10:00:00",
  "text": "## Who we are\n\nFarsight Africa Group ..."}]
```
Phase 2 consumes this file. Don't change field names without updating Phase 2.

## Tests
`tests/test_cleaner.py`: headings → markdown, list bullets, inline tags stay inline,
junk removed + entities decoded, empty input, empty `<li>` dropped, main-content
extraction (with and without `.thebody`), footer extraction, repeated-line removal,
image transcription in place, tab titles → pane headings.

## Known limitations / TODO
- Table cells run together (`<td>A</td><td>B</td>` → `AB`). Fix: add `td`/`th` separator
  (e.g. ` | `) and test it.
- Nested lists flatten (`- X Y`).
- Pages whose text is only in a PDF (e.g. Press Release → `LRA-ITAS-PRESS-RELEASE.pdf`) are
  dropped. Future: download linked PDFs and extract text (e.g. `pypdf`).
- Last run (2026-09-24, after tab fix): Leadership = 381 words (Senior Management only).
- Earlier run (2026-09-24): 24 items fetched → 19 documents saved (incl. `site-contact`);
  6 dropped: Survey (form only), Press Release (PDF only), Contact Us (empty; footer used
  instead), and menu-only hubs About Us / Services / Clients & Case Studies.
- New infographic images on the site are silently skipped until transcribed.
- No incremental sync yet: every run refetches everything. `modified` is stored so a future
  re-sync can skip unchanged documents.
- Only `pages` and `posts`; custom post types (services, team, jobs…) can be added via
  `WP_POST_TYPES` once discovered at `/wp-json/wp/v2/types`.
- No tests for `wp_client` / `pipeline` (would need mocked `requests`).
