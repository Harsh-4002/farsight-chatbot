# Feature 07 — Website chat widget

**Status:** Built — test at `http://localhost:8000/demo`; not yet added to WordPress · **Folder:** `frontend/`

## As built (2026-09-24)
- `frontend/widget.js` (~500 lines, no deps), served by FastAPI at `/static/widget.js`;
  `frontend/demo.html` served at `/demo`. Shadow DOM; navy `#253a6e` + orange `#f68523`
  (taken from the site's `style.css`); streams from `/chat/stream` via `fetch` + reader.
- Features: launcher bubble, suggested questions, typing dots, streamed markdown (bold,
  bullets, auto-linked URLs/emails/phones — `(0)` trunk prefix dropped in `tel:`), source chips,
  new-conversation button, Try again on errors (429/503 messages shown as-is), history in
  `sessionStorage` (survives page navigation, last 8 messages sent), Esc closes, full screen
  ≤ 480px, reduced-motion respected.
- Verified in headless Chrome (Playwright): open, suggestion → streamed answer + sources,
  typed question via Enter, email/phone links, persistence after reload, mobile layout, no JS errors.

## Original proposal

## Purpose
A floating chat bubble on farsightafrica.com that talks to the Phase 6 API.

## Delivery
- **Framework-free**: one `widget.js` (+ inline CSS) so it can be dropped into WordPress
  with a single tag, e.g. via a header/footer plugin or theme:
  ```html
  <script src="https://<api-host>/static/widget.js" data-api="https://<api-host>" defer></script>
  ```
- Render inside a **Shadow DOM** so the WordPress theme's CSS can't break it (and vice versa).
- Optionally served by FastAPI as static files.

## UI / behaviour
- Launcher button bottom-right → panel with header ("Ask Farsight Africa"), message list,
  input, send button. Mobile: full-screen panel.
- Welcome message + 3–4 suggested questions (e.g. "What services do you offer?").
- Show typing indicator; stream tokens if `/chat/stream` exists.
- Render answers as safe text (escape HTML; allow only basic markdown: bold, lists, links).
- Show **sources** as links under each answer (open in same tab — same site).
- Keep history in `sessionStorage` (wrap in try/catch); send last N turns with each request.
- Friendly error state + retry; disable send while waiting; Enter to send.
- Brand colors/logo from the Farsight Africa site; accessible (focus trap, aria-labels,
  keyboard navigation, sufficient contrast).
- Small disclaimer: "AI assistant — answers are based on our website content."

## Config (data attributes)
`data-api` (required), `data-title`, `data-primary-color`, `data-welcome`.

## Tests / checks
Manual test page `frontend/demo.html`; check on mobile width, with a WordPress theme loaded,
and with the API down.
