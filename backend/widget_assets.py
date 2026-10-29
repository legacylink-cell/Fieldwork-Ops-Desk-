WIDGET_JS = r"""(function () {
  var s = document.currentScript;
  if (!s || window["__fieldworkChat___BOT__"]) return;
  window["__fieldworkChat___BOT__"] = 1;
  var base = "__BASE__/api/widget/__BOT__";
  function vid() {
    try {
      var k = "fw_vid___BOT__", v = localStorage.getItem(k);
      if (!v) { v = (window.crypto && crypto.randomUUID) ? crypto.randomUUID() : String(Math.random()).slice(2); localStorage.setItem(k, v); }
      return v;
    } catch (e) { return String(Math.random()).slice(2); }
  }
  function esc(t) { var d = document.createElement("div"); d.textContent = t; return d.innerHTML; }
  function start() {
    fetch(base + "/config", { credentials: "omit", cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(mount)
      .catch(function () { /* not allowed here: render nothing */ });
  }
  function mount(cfg) {
    var accent = /^#[0-9a-fA-F]{6}$/.test(cfg.accent) ? cfg.accent : "#BF3A1D";
    var host = document.createElement("div");
    host.id = "fieldwork-chat-widget";
    host.setAttribute("data-testid", "fieldwork-widget-host");
    host.style.cssText = "all:initial;position:fixed;right:0;bottom:0;width:0;height:0;z-index:2147483000;";
    document.body.appendChild(host);
    var root = host.attachShadow({ mode: "open" });
    root.innerHTML =
      '<style>' +
      ':host{all:initial}*{box-sizing:border-box;margin:0;padding:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}' +
      '.fab{position:fixed;right:20px;bottom:20px;width:58px;height:58px;border-radius:50%;border:0;background:' + accent + ';color:#fff;cursor:pointer;box-shadow:0 6px 18px rgba(0,0,0,.22);display:flex;align-items:center;justify-content:center;transition:transform .15s ease}' +
      '.fab:hover{transform:scale(1.05)}.fab svg{width:26px;height:26px}' +
      '.panel{position:fixed;right:20px;bottom:90px;width:370px;height:540px;max-height:calc(100vh - 110px);background:#fff;color:#141312;border:1px solid #141312;display:none;flex-direction:column;box-shadow:0 18px 50px rgba(0,0,0,.25);overflow:hidden}' +
      '.panel.open{display:flex}' +
      '.head{background:' + accent + ';color:#fff;padding:14px 16px;display:flex;align-items:center;justify-content:space-between}' +
      '.head b{font-size:16px;font-weight:700}.head small{display:block;font-size:12px;opacity:.85;margin-top:2px}' +
      '.x{background:transparent;border:0;color:#fff;font-size:24px;line-height:1;cursor:pointer;padding:4px 8px}' +
      '.log{flex:1;overflow-y:auto;padding:14px;display:flex;flex-direction:column;gap:10px;background:#FAF8F4}' +
      '.m{max-width:85%;padding:10px 12px;font-size:14px;line-height:1.45;white-space:pre-wrap;word-wrap:break-word}' +
      '.bot{align-self:flex-start;background:#fff;border:1px solid #E3DDD3}.me{align-self:flex-end;background:' + accent + ';color:#fff}' +
      '.note{align-self:stretch;background:#fff;border:1px dashed #8C8377;color:#5C564E;font-size:13px;padding:10px 12px}' +
      'form{display:flex;border-top:1px solid #141312}' +
      'input{flex:1;border:0;padding:14px;font-size:15px;outline:none;min-width:0;background:#fff;color:#141312}' +
      'form button{border:0;background:' + accent + ';color:#fff;font-weight:700;padding:0 18px;cursor:pointer;font-size:14px}' +
      'form button:disabled,input:disabled{opacity:.5;cursor:not-allowed}' +
      '@media (max-width:480px){.panel{left:0;right:0;top:0;bottom:0;width:100%;height:100%;max-height:none;border:0}.fab{right:16px;bottom:16px}}' +
      '</style>' +
      '<button class="fab" data-testid="fieldwork-widget-launcher" aria-label="Open chat"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg></button>' +
      '<div class="panel" data-testid="fieldwork-widget-panel" role="dialog" aria-label="Chat">' +
      '<div class="head"><div><b data-testid="fieldwork-widget-name">' + esc(cfg.name) + '</b><small>Usually replies in a few seconds</small></div><button class="x" data-testid="fieldwork-widget-close" aria-label="Close">×</button></div>' +
      '<div class="log" data-testid="fieldwork-widget-log"></div>' +
      '<form data-testid="fieldwork-widget-form"><input data-testid="fieldwork-widget-input" placeholder="Type your question…" maxlength="1000" aria-label="Message"/><button type="submit" data-testid="fieldwork-widget-send">Send</button></form>' +
      '</div>';
    var fab = root.querySelector(".fab"), panel = root.querySelector(".panel"), log = root.querySelector(".log");
    var form = root.querySelector("form"), input = root.querySelector("input"), send = root.querySelector("form button");
    var convo = null, saved = [];
    try { convo = sessionStorage.getItem("fw_conv___BOT__"); saved = JSON.parse(sessionStorage.getItem("fw_log___BOT__") || "[]"); } catch (e) {}
    function remember(text, cls) {
      if (cls !== "me" && cls !== "bot") return;
      saved.push([text, cls]); try { sessionStorage.setItem("fw_log___BOT__", JSON.stringify(saved.slice(-40))); } catch (e) {}
    }
    function add(text, cls) {
      var d = document.createElement("div"); d.className = "m " + cls; d.textContent = text;
      if (cls === "note") d.className = "note", d.setAttribute("data-testid", "fieldwork-widget-note");
      else d.setAttribute("data-testid", cls === "bot" ? "fieldwork-widget-bot-message" : "fieldwork-widget-visitor-message");
      log.appendChild(d); log.scrollTop = log.scrollHeight; return d;
    }
    function rest(msg) { add(msg, "note"); input.disabled = true; send.disabled = true; }
    add(cfg.greeting, "bot");
    if (saved.length) saved.forEach(function (m) { add(m[0], m[1]); });
    if (cfg.resting) rest(cfg.resting_message);
    fab.addEventListener("click", function () { panel.classList.toggle("open"); if (panel.classList.contains("open")) input.focus(); });
    root.querySelector(".x").addEventListener("click", function () { panel.classList.remove("open"); });
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var text = input.value.trim(); if (!text || send.disabled) return;
      add(text, "me"); remember(text, "me"); input.value = ""; send.disabled = true;
      var wait = add("…", "bot");
      fetch(base + "/chat", { method: "POST", credentials: "omit", headers: { "Content-Type": "text/plain" },
        body: JSON.stringify({ message: text, visitor_id: vid(), conversation_id: convo }) })
        .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, status: r.status, j: j }; }); })
        .then(function (res) {
          wait.remove();
          if (res.ok) {
            convo = res.j.conversation_id; try { sessionStorage.setItem("fw_conv___BOT__", convo); } catch (e) {}
            add(res.j.reply, "bot"); remember(res.j.reply, "bot"); send.disabled = false;
          } else if (res.status === 429) { rest(res.j.detail || cfg.resting_message); }
          else if (res.status === 503) { add(res.j.detail || "Sorry, try that again in a moment.", "note"); send.disabled = false; }
          else { rest("This chat is unavailable right now. Please use the contact details on this site"); }
        })
        .catch(function () { wait.remove(); add("Connection problem. Try again.", "note"); send.disabled = false; });
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
"""

TEST_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Widget test host</title>
<style>
  * { box-sizing: border-box; } body { margin: 0; font-family: Georgia, serif; background: #eef3f7; color: #123; }
  button { background: hotpink !important; border-radius: 0 !important; font-size: 30px !important; }
  div { border-color: lime; } header { background: #123; color: #fff; padding: 18px 24px; display: flex; justify-content: space-between; }
  main { max-width: 960px; margin: 0 auto; padding: 32px 24px; display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 20px; }
  .card { background: #fff; padding: 20px; border: 2px solid #123; }
  footer { padding: 24px; text-align: center; font-size: 14px; }
</style></head>
<body data-testid="widget-test-host">
<header><strong>Test Host Co.</strong><nav>Home · Services · Contact</nav></header>
<main>
  <div class="card" data-testid="host-card-1"><h2>Host content</h2><p>This page has deliberately aggressive CSS (pink buttons, lime borders) to prove the widget is isolated.</p><button>Host button</button></div>
  <div class="card"><h2>Second card</h2><p>The layout of this page must not change when the chat widget loads.</p></div>
  <div class="card"><h2>Third card</h2><p>Widget id: <code>__BOT__</code></p></div>
</main>
<footer>Host footer</footer>
<script src="__BASE__/api/widget/__BOT__.js" async></script>
</body></html>
"""
