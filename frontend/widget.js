/*
 * Farsight Africa chat widget — one file, no dependencies.
 *
 * Add to any page (e.g. WordPress footer):
 *   <script src="https://<api-host>/static/widget.js" defer></script>
 *
 * Optional attributes on that <script> tag:
 *   data-api="https://<api-host>"   API base URL (default: where this file was loaded from)
 *   data-title="Ask Farsight Africa"
 *   data-color="#253a6e"            main colour (navy)     data-accent="#f68523"  (orange)
 *   data-welcome="Hi! ..."          first message
 *
 * Talks to POST {api}/chat/stream (Server-Sent Events, see docs/features/06-api.md).
 * Everything lives in a Shadow DOM so the site's CSS and ours never collide.
 */
(function () {
  "use strict";
  if (window.__farsightChat) return; // loaded twice? keep one widget
  window.__farsightChat = true;

  const script = document.currentScript;
  const attr = (name, fallback) => (script && script.getAttribute("data-" + name)) || fallback;
  const API = attr("api", script ? new URL(script.src).origin : "").replace(/\/$/, "");
  const TITLE = attr("title", "Ask Farsight Africa");
  const COLOR = attr("color", "#253a6e");
  const ACCENT = attr("accent", "#f68523");
  const WELCOME = attr(
    "welcome",
    "Hi! I'm the Farsight Africa assistant. Ask me about our services, projects, clients, team or how to reach us."
  );
  const SUGGESTIONS = [
    "What services do you offer?",
    "Which countries do you work in?",
    "Who leads Farsight Africa?",
    "How can I contact you?",
  ];
  const STORE_KEY = "farsight-chat-v1";
  const HISTORY_SENT = 8; // messages sent back for follow-up questions (server keeps 8)

  // ---------- state (sessionStorage: survives page navigation within the tab) ----------
  let state = load() || { open: false, messages: [] }; // messages: {role, content, sources?, error?}
  let busy = false;

  function load() {
    try {
      return JSON.parse(sessionStorage.getItem(STORE_KEY));
    } catch (e) {
      return null;
    }
  }
  function save() {
    try {
      sessionStorage.setItem(STORE_KEY, JSON.stringify(state));
    } catch (e) {
      /* private mode / storage full: widget still works, just forgets on reload */
    }
  }

  // ---------- DOM ----------
  const host = document.createElement("div");
  host.id = "farsight-chat";
  const root = host.attachShadow({ mode: "open" });
  root.innerHTML = `
    <style>${css()}</style>
    <button class="launcher" type="button" aria-label="Open chat with Farsight Africa" aria-expanded="false">
      ${icon("chat")}${icon("close")}
    </button>
    <section class="panel" role="dialog" aria-label="${esc(TITLE)}" hidden>
      <header>
        <div class="avatar" aria-hidden="true">FA</div>
        <div class="heading">
          <h2>${esc(TITLE)}</h2>
          <p>AI assistant</p>
        </div>
        <button class="icon-btn reset" type="button" aria-label="Start a new conversation" title="New conversation">${icon("refresh")}</button>
        <button class="icon-btn close" type="button" aria-label="Close chat" title="Close">${icon("close")}</button>
      </header>
      <div class="messages" role="log" aria-live="polite"></div>
      <form class="composer">
        <textarea rows="1" maxlength="1000" placeholder="Type your question…" aria-label="Your question"></textarea>
        <button class="send" type="submit" aria-label="Send">${icon("send")}</button>
      </form>
      <p class="disclaimer">AI can make mistakes — please check important details with our team.</p>
    </section>`;

  const $ = (sel) => root.querySelector(sel);
  const launcher = $(".launcher");
  const panel = $(".panel");
  const list = $(".messages");
  const form = $(".composer");
  const input = $("textarea");
  const sendBtn = $(".send");

  launcher.addEventListener("click", () => setOpen(!state.open));
  $(".close").addEventListener("click", () => setOpen(false));
  $(".reset").addEventListener("click", () => {
    if (busy) return;
    state.messages = [];
    save();
    renderAll();
    input.focus();
  });
  panel.addEventListener("keydown", (e) => {
    if (e.key === "Escape") setOpen(false);
  });
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    ask(input.value);
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault(); // Enter sends, Shift+Enter = new line
      ask(input.value);
    }
  });
  input.addEventListener("input", autosize);

  function mount() {
    document.body.appendChild(host);
    renderAll();
    setOpen(state.open, false);
  }
  if (document.body) mount();
  else document.addEventListener("DOMContentLoaded", mount);

  function setOpen(open, focus = true) {
    state.open = open;
    save();
    panel.hidden = !open;
    launcher.classList.toggle("is-open", open);
    launcher.setAttribute("aria-expanded", String(open));
    launcher.setAttribute("aria-label", open ? "Close chat" : "Open chat with Farsight Africa");
    if (open) {
      scrollDown();
      if (focus) input.focus();
    } else if (focus) {
      launcher.focus();
    }
  }

  function autosize() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 120) + "px";
  }

  // ---------- rendering ----------
  function renderAll() {
    list.innerHTML = "";
    list.appendChild(bubble({ role: "assistant", content: WELCOME }));
    state.messages.forEach((m) => list.appendChild(bubble(m)));
    if (!state.messages.length) list.appendChild(suggestions());
    scrollDown();
  }

  function bubble(msg) {
    const el = document.createElement("div");
    el.className = "msg " + (msg.role === "user" ? "user" : "bot") + (msg.error ? " error" : "");
    const body = document.createElement("div");
    body.className = "body";
    body.innerHTML = msg.role === "user" ? esc(msg.content).replace(/\n/g, "<br>") : markdown(msg.content);
    el.appendChild(body);
    if (msg.sources && msg.sources.length) el.appendChild(sourceList(msg.sources));
    if (msg.error) el.appendChild(retryButton());
    return el;
  }

  function sourceList(sources) {
    const box = document.createElement("div");
    box.className = "sources";
    box.innerHTML =
      "<span>Sources</span>" +
      sources
        .map((s) => `<a href="${esc(safeUrl(s.url))}">${icon("link")}${esc(s.title)}</a>`)
        .join("");
    return box;
  }

  function retryButton() {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "retry";
    b.textContent = "Try again";
    b.addEventListener("click", () => {
      const lastUser = [...state.messages].reverse().find((m) => m.role === "user");
      state.messages = state.messages.filter((m) => !m.error);
      if (lastUser) {
        state.messages.splice(state.messages.lastIndexOf(lastUser), 1);
        renderAll();
        ask(lastUser.content);
      }
    });
    return b;
  }

  function suggestions() {
    const box = document.createElement("div");
    box.className = "suggestions";
    SUGGESTIONS.forEach((q) => {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = q;
      b.addEventListener("click", () => ask(q));
      box.appendChild(b);
    });
    return box;
  }

  function typing() {
    const el = document.createElement("div");
    el.className = "msg bot typing";
    el.setAttribute("aria-label", "Assistant is typing");
    el.innerHTML = '<div class="body"><i></i><i></i><i></i></div>';
    return el;
  }

  function scrollDown() {
    list.scrollTop = list.scrollHeight;
  }

  // ---------- talking to the API ----------
  async function ask(text) {
    const question = (text || "").trim();
    if (!question || busy) return;
    busy = true;
    input.value = "";
    autosize();
    sendBtn.disabled = true;

    const history = state.messages
      .filter((m) => !m.error)
      .slice(-HISTORY_SENT)
      .map((m) => ({ role: m.role, content: m.content }));
    state.messages.push({ role: "user", content: question });
    save();
    const sugg = list.querySelector(".suggestions");
    if (sugg) sugg.remove();
    list.appendChild(bubble({ role: "user", content: question }));
    const dots = typing();
    list.appendChild(dots);
    scrollDown();
    const slowTimer = setTimeout(() => {           // Gemini can be slow at busy times
      const note = document.createElement("p");
      note.className = "slow-note";
      note.textContent = "Still thinking — this is taking a little longer than usual…";
      dots.appendChild(note);
      scrollDown();
    }, 6000);

    const reply = { role: "assistant", content: "", sources: [] };
    let el = null; // the answer bubble, created on the first streamed piece
    try {
      const res = await fetch(API + "/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: question, history }),
      });
      if (!res.ok) throw new Error(await errorText(res));

      await readEvents(res, (event, data) => {
        if (event === "delta" || event === "error") {
          reply.content += data.text;
          if (event === "error") reply.error = true;
          if (!el) {
            clearTimeout(slowTimer);
            dots.remove();
            el = bubble(reply);
            list.appendChild(el);
          } else {
            el.querySelector(".body").innerHTML = markdown(reply.content);
          }
          scrollDown();
        } else if (event === "sources") {
          reply.sources = data;
        }
      });
      if (!reply.content) throw new Error("Sorry, I couldn't generate an answer right now.");
    } catch (err) {
      reply.content = err && err.message && !/fetch|network|load failed/i.test(err.message)
        ? err.message
        : "I can't reach the assistant right now. Please check your connection and try again.";
      reply.error = true;
      reply.sources = [];
    } finally {
      clearTimeout(slowTimer);
      dots.remove();
      if (el) el.remove();
      state.messages.push(reply);
      save();
      list.appendChild(bubble(reply)); // final render incl. sources / retry button
      scrollDown();
      busy = false;
      sendBtn.disabled = false;
      input.focus();
    }
  }

  async function errorText(res) {
    try {
      const body = await res.json();
      if (typeof body.detail === "string") return body.detail; // 429 / 503 messages are friendly
    } catch (e) {}
    return res.status === 422
      ? "Sorry, I couldn't read that question. Please shorten it and try again."
      : "Sorry, something went wrong. Please try again.";
  }

  /* Minimal Server-Sent Events reader for a POST response (EventSource is GET-only). */
  async function readEvents(res, onEvent) {
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let cut;
      while ((cut = buffer.indexOf("\n\n")) >= 0) {
        const raw = buffer.slice(0, cut);
        buffer = buffer.slice(cut + 2);
        let event = "message";
        let data = "";
        raw.split("\n").forEach((line) => {
          if (line.startsWith("event:")) event = line.slice(6).trim();
          else if (line.startsWith("data:")) data += line.slice(5).trim();
        });
        if (event === "done") return;
        onEvent(event, data ? JSON.parse(data) : null);
      }
    }
  }

  // ---------- tiny, safe markdown: **bold**, bullet lists, paragraphs, links ----------
  function markdown(text) {
    const out = [];
    let para = [];
    let items = [];
    const flushPara = () => {
      if (para.length) out.push("<p>" + para.map(inline).join("<br>") + "</p>");
      para = [];
    };
    const flushList = () => {
      if (items.length) out.push("<ul>" + items.map((i) => "<li>" + inline(i) + "</li>").join("") + "</ul>");
      items = [];
    };
    text.split("\n").forEach((line) => {
      const bullet = line.match(/^\s*(?:[-*•]|\d+\.)\s+(.*)$/);
      if (bullet) {
        flushPara();
        items.push(bullet[1]);
      } else if (!line.trim()) {
        flushPara();
        flushList();
      } else {
        flushList();
        para.push(line.trim());
      }
    });
    flushPara();
    flushList();
    return out.join("");
  }

  function inline(s) {
    return esc(s)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/(https?:\/\/[^\s<]+[^\s<.,;:)])/g, '<a href="$1" target="_blank" rel="noopener">$1</a>')
      .replace(/(^|[\s(])([\w.+-]+@[\w-]+(?:\.[\w-]+)+)/g, '$1<a href="mailto:$2">$2</a>')
      // "+254 (0) 711 845 333" -> tel:+254711845333 (the "(0)" is only dialled inside the country)
      .replace(/(\+\d[\d\s()]{7,}\d)/g, (m) => `<a href="tel:${m.replace(/\(0\)/g, "").replace(/[^\d+]/g, "")}">${m}</a>`);
  }

  function esc(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  }

  function safeUrl(url) {
    return /^https?:\/\//i.test(url) ? url : "#"; // never render javascript: links
  }

  // ---------- look ----------
  function icon(name) {
    const paths = {
      chat: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v8a2.5 2.5 0 0 1-2.5 2.5H10l-4.2 3.6A.5.5 0 0 1 5 19.2V16h0A2.5 2.5 0 0 1 4 13.5z"/><path d="M8 8.5h8M8 11.5h5"/>',
      close: '<path d="M6 6l12 12M18 6L6 18"/>',
      send: '<path d="M4 12l16-8-6 16-2.5-6.5z"/><path d="M11.5 13.5L20 4"/>',
      refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>',
      link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    };
    return `<svg class="i-${name}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${paths[name]}</svg>`;
  }

  function css() {
    return `
    :host { all: initial; }
    * { box-sizing: border-box; }
    :host {
      --c: ${COLOR}; --a: ${ACCENT};
      --ink: #1f2733; --muted: #667085; --line: #e4e7ec; --bot: #f2f4f8; --bg: #ffffff;
      font: 15px/1.5 Inter, "Segoe UI", system-ui, -apple-system, Roboto, sans-serif;
      color: var(--ink);
    }
    button { font: inherit; cursor: pointer; }
    button:focus-visible, textarea:focus-visible, a:focus-visible { outline: 3px solid var(--a); outline-offset: 2px; }

    .launcher {
      position: fixed; right: 20px; bottom: 20px; z-index: 2147483000;
      width: 60px; height: 60px; border-radius: 50%; border: 0;
      background: var(--c); color: #fff; display: grid; place-items: center;
      box-shadow: 0 6px 20px rgba(16, 24, 40, .25); transition: transform .15s ease;
    }
    .launcher:hover { transform: scale(1.06); }
    .launcher svg { width: 28px; height: 28px; grid-area: 1 / 1; transition: opacity .15s, transform .15s; }
    .launcher .i-close { opacity: 0; transform: rotate(-45deg); }
    .launcher.is-open .i-chat { opacity: 0; transform: rotate(45deg); }
    .launcher.is-open .i-close { opacity: 1; transform: none; }
    .launcher::after {                               /* orange dot = "we're here" */
      content: ""; position: absolute; top: 4px; right: 4px; width: 12px; height: 12px;
      border-radius: 50%; background: var(--a); border: 2px solid #fff;
    }
    .launcher.is-open::after { display: none; }

    .panel {
      position: fixed; right: 20px; bottom: 92px; z-index: 2147483000;
      width: 380px; height: min(600px, calc(100vh - 120px));
      display: flex; flex-direction: column; background: var(--bg);
      border-radius: 16px; overflow: hidden;
      box-shadow: 0 16px 48px rgba(16, 24, 40, .22), 0 0 0 1px rgba(16, 24, 40, .06);
      animation: rise .18s ease-out;
    }
    .panel[hidden] { display: none; }
    @keyframes rise { from { opacity: 0; transform: translateY(12px); } }

    header {
      display: flex; align-items: center; gap: 10px; padding: 14px 12px 14px 16px;
      background: var(--c); color: #fff; border-bottom: 3px solid var(--a);
    }
    .avatar {
      flex: none; width: 36px; height: 36px; border-radius: 50%; display: grid; place-items: center;
      background: #fff; color: var(--c); font-weight: 700; font-size: 13px; letter-spacing: .5px;
    }
    .heading { flex: 1; min-width: 0; }
    h2 { margin: 0; font-size: 16px; font-weight: 600; line-height: 1.25; }
    header p { margin: 0; font-size: 12px; opacity: .8; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .icon-btn {
      flex: none; width: 34px; height: 34px; border: 0; border-radius: 8px;
      background: transparent; color: #fff; display: grid; place-items: center;
    }
    .icon-btn:hover { background: rgba(255, 255, 255, .15); }
    .icon-btn svg { width: 18px; height: 18px; }

    .messages {
      flex: 1; overflow-y: auto; padding: 16px; display: flex; flex-direction: column; gap: 10px;
      overscroll-behavior: contain;
    }
    .msg { max-width: 88%; display: flex; flex-direction: column; gap: 6px; }
    .msg .body { padding: 10px 13px; border-radius: 14px; overflow-wrap: anywhere; }
    .msg.bot { align-self: flex-start; }
    .msg.bot .body { background: var(--bot); border-top-left-radius: 4px; }
    .msg.user { align-self: flex-end; }
    .msg.user .body { background: var(--c); color: #fff; border-top-right-radius: 4px; }
    .msg.error .body { background: #fff4ed; color: #9a3412; }
    .body p { margin: 0 0 8px; } .body p:last-child { margin-bottom: 0; }
    .body ul { margin: 4px 0 8px; padding-left: 20px; } .body ul:last-child { margin-bottom: 0; }
    .body li { margin: 2px 0; }
    .body a { color: var(--c); font-weight: 500; }
    .msg.user .body a { color: #fff; }

    .sources { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; font-size: 12px; }
    .sources span { color: var(--muted); width: 100%; }
    .sources a {
      display: inline-flex; align-items: center; gap: 4px; max-width: 100%;
      padding: 3px 9px; border-radius: 999px; border: 1px solid var(--line);
      color: var(--c); text-decoration: none; background: #fff;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    }
    .sources a:hover { border-color: var(--a); }
    .sources svg { flex: none; width: 12px; height: 12px; color: var(--a); }

    .suggestions { display: flex; flex-direction: column; align-items: flex-start; gap: 6px; }
    .suggestions button, .retry {
      border: 1px solid var(--a); color: var(--c); background: #fff;
      border-radius: 999px; padding: 6px 12px; font-size: 13px; text-align: left;
    }
    .suggestions button:hover, .retry:hover { background: #fff6ee; }
    .retry { align-self: flex-start; }

    .typing .body { display: flex; gap: 4px; padding: 14px 13px; }
    .typing i {
      width: 7px; height: 7px; border-radius: 50%; background: var(--muted);
      animation: blink 1.2s infinite ease-in-out;
    }
    .slow-note { margin: 0; font-size: 12px; color: var(--muted); }
    .typing i:nth-child(2) { animation-delay: .15s; } .typing i:nth-child(3) { animation-delay: .3s; }
    @keyframes blink { 0%, 80%, 100% { opacity: .25; } 40% { opacity: 1; } }

    .composer { display: flex; gap: 8px; align-items: flex-end; padding: 10px 12px; border-top: 1px solid var(--line); }
    textarea {
      flex: 1; resize: none; border: 1px solid var(--line); border-radius: 12px;
      padding: 9px 12px; font: inherit; color: inherit; max-height: 120px; background: #fff;
    }
    textarea:focus { border-color: var(--c); outline: none; box-shadow: 0 0 0 3px rgba(37, 58, 110, .15); }
    .send {
      flex: none; width: 42px; height: 42px; border: 0; border-radius: 12px;
      background: var(--a); color: #fff; display: grid; place-items: center;
    }
    .send:disabled { opacity: .5; cursor: wait; }
    .send svg { width: 20px; height: 20px; }
    .disclaimer { margin: 0; padding: 0 12px 10px; font-size: 11px; color: var(--muted); text-align: center; }

    @media (max-width: 480px) {                     /* phones: full screen */
      .panel { right: 0; bottom: 0; width: 100vw; height: 100dvh; border-radius: 0; }
      .launcher.is-open { display: none; }
      textarea { font-size: 16px; }                 /* stops iOS zooming into the input */
    }
    @media (prefers-reduced-motion: reduce) {
      .panel, .typing i, .launcher, .launcher svg { animation: none; transition: none; }
    }`;
  }
})();
