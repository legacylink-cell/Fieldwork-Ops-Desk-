import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Copy, X } from "lucide-react";
import { http, errText, fmtDate, num } from "@/lib/api";
import { Block, Empty, Figure } from "@/components/app/Ui";
import { CrudList } from "@/components/app/CrudList";
import { ChatbotLeadsLine } from "@/components/app/LeadConnector";
import { ChatPanel } from "@/components/app/ChatPanel";
import { ToolCard } from "@/pages/Billing";
import { VerifyGate, TrialMeters, useUnverified } from "@/components/app/Trial";
import { MODELS } from "@/components/audit/Steps";

export const NO_PLAN = "Switch on your Website Chatbot";
const FAQ_FIELDS = [{ key: "question", label: "Question", wide: true }, { key: "answer", label: "Answer", type: "textarea", wide: true }];

const NoPlan = () => {
  const [billing, setBilling] = useState(null);
  const unverified = useUnverified();
  useEffect(() => { http.get("/billing").then(({ data }) => setBilling(data)); }, []);
  if (unverified) return <VerifyGate testid="chatbot-verify-gate" />;
  return (
    <div className="mt-10" data-testid="chatbot-no-plan">
      <h2 className="display text-4xl sm:text-5xl font-medium" data-testid="chatbot-no-plan-message">{NO_PLAN}</h2>
      <p className="mt-4 text-ink-2 max-w-xl">Your bot trains on your own website and FAQs, runs on our servers and only answers on the domains you list.</p>
      <div className="mt-8 max-w-xl border-t border-l border-ink">{billing ? <ToolCard t={billing.tools.find((x) => x.slug === "website-chatbot")} /> : <p className="kicker p-6">Loading…</p>}</div>
    </div>
  );
};

const ago = (s) => s ? new Date(s).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "";

const Knowledge = ({ s, setS }) => {
  const [url, setUrl] = useState(s.bot.site_url || "");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const read = async (target) => {
    setBusy(true); setErr(""); setMsg("");
    try { const { data } = await http.post("/portal/chatbot/crawl", { url: target }, { timeout: 90000 }); setS(data); setMsg(data.message); }
    catch (ex) { setErr(errText(ex)); } finally { setBusy(false); }
  };
  const go = (e) => { e.preventDefault(); read(url); };
  return (
    <Block n="01" title="Knowledge" testid="chatbot-knowledge">
      <form onSubmit={go} className="flex flex-col sm:flex-row gap-3 sm:items-end">
        <div className="flex-1"><label htmlFor="kb-url" className="label">Your website</label>
          <input id="kb-url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="yourbusiness.com" className="field !text-base" data-testid="chatbot-url-input" /></div>
        <button disabled={busy || !url.trim()} className="btn-ink" data-testid="chatbot-crawl-button">{busy ? "Reading up to 30 pages…" : "Read my site"}</button>
      </form>
      {s.bot.site_url && <button type="button" onClick={() => read(s.bot.site_url)} disabled={busy} className="btn-line mt-3" data-testid="chatbot-refresh-button">Refresh from my site</button>}
      {err && <p className="err" data-testid="chatbot-crawl-error">{err}</p>}
      {msg && <p className="mt-3 text-sm" data-testid="chatbot-crawl-result">{msg}</p>}
      {s.bot.crawl_error && !err && !msg && <p className="mt-3 text-sm text-vermilion" data-testid="chatbot-refresh-error">{s.bot.crawl_error}</p>}
      <p className="mt-4 font-mono text-xs text-ink-2" data-testid="chatbot-pages-read">
        {s.bot.pages_read} page{s.bot.pages_read === 1 ? "" : "s"} in the bot's knowledge{s.bot.crawled_at ? `, last read ${ago(s.bot.crawled_at)}` : ""}. We re-read your site every day.</p>
      {s.bot.pages.length > 0 && <ul className="mt-2 text-sm max-h-56 overflow-y-auto border-t border-rule" data-testid="chatbot-pages-list">{s.bot.pages.map((p) => (
        <li key={p.url} className="py-1.5 border-b border-rule min-w-0">
          <a href={p.url} target="_blank" rel="noreferrer" className="block truncate hover:underline underline-offset-4">{p.title || p.url}</a>
          <span className="block truncate font-mono text-[11px] text-ink-2">{p.url}</span>
        </li>))}</ul>}
    </Block>
  );
};

const Look = ({ s, setS }) => {
  const [f, setF] = useState({ name: s.bot.name, greeting: s.bot.greeting, accent: s.bot.accent, tone: s.bot.tone, model: s.bot.model });
  const [busy, setBusy] = useState(false);
  const save = async (e) => {
    e.preventDefault(); setBusy(true);
    try { const { data } = await http.put("/portal/chatbot/settings", f); setS(data); toast("Saved. The preview and your widget use these settings now."); }
    catch (ex) { toast(errText(ex)); } finally { setBusy(false); }
  };
  return (
    <Block n="03" title="Look, voice & model" testid="chatbot-settings">
      <form onSubmit={save} className="grid grid-cols-1 sm:grid-cols-2 gap-6">
        <div><label htmlFor="b-name" className="label">Bot name</label><input id="b-name" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} className="field !text-base" data-testid="chatbot-name-input" /></div>
        <div><label htmlFor="b-tone" className="label">Tone</label>
          <select id="b-tone" value={f.tone} onChange={(e) => setF({ ...f, tone: e.target.value })} className="field !text-base bg-transparent" data-testid="chatbot-tone-select">
            {["Friendly", "Professional", "Concise"].map((t) => <option key={t}>{t}</option>)}</select>
          <p className="mt-1 text-xs text-ink-2" data-testid="chatbot-tone-note">Starts from your brand voice. Change it here for the chatbot only.</p></div>
        <div className="sm:col-span-2"><label htmlFor="b-greet" className="label">Greeting</label><input id="b-greet" value={f.greeting} onChange={(e) => setF({ ...f, greeting: e.target.value })} className="field !text-base" data-testid="chatbot-greeting-input" /></div>
        <div><label htmlFor="b-accent" className="label">Accent color</label>
          <div className="flex items-center gap-3"><input type="color" value={f.accent} onChange={(e) => setF({ ...f, accent: e.target.value.toUpperCase() })} className="w-12 h-10 border border-ink bg-transparent" data-testid="chatbot-accent-picker" />
            <input id="b-accent" value={f.accent} onChange={(e) => setF({ ...f, accent: e.target.value })} className="field !text-base font-mono" data-testid="chatbot-accent-input" /></div></div>
        <div className="sm:col-span-2">
          <p className="label">Model for all your self-serve tools</p>
          <div className="grid grid-cols-1 sm:grid-cols-3 border border-ink divide-y sm:divide-y-0 sm:divide-x divide-ink" role="radiogroup">
            {MODELS.map((m) => (
              <button type="button" role="radio" aria-checked={f.model === m.label} key={m.slug} onClick={() => setF({ ...f, model: m.label })}
                className={`text-left p-4 transition-colors ${f.model === m.label ? "bg-ink text-paper" : "bg-sheet hover:bg-surface"}`} data-testid={`chatbot-model-${m.slug}`}>
                <span className="block display text-xl font-medium">{m.label}</span><span className="block text-xs mt-1 opacity-70">{m.note}</span>
              </button>))}
          </div>
          <p className="mt-2 font-mono text-xs text-ink-2" data-testid="chatbot-model-saved">In use: {s.bot.model}</p>
        </div>
        <div className="sm:col-span-2"><button disabled={busy} className="btn-accent" data-testid="chatbot-save-settings">{busy ? "Saving…" : "Save settings"}</button></div>
      </form>
    </Block>
  );
};

const Preview = ({ s }) => {
  const [last, setLast] = useState("");
  const send = async (message, history) => {
    try {
      const { data } = await http.post("/portal/chatbot/preview", { message, history });
      setLast(`${data.model} · ${data.seconds}s`);
      return data.reply;
    } catch (e) { throw new Error(errText(e)); }
  };
  return (
    <Block n="04" title="Live preview" testid="chatbot-preview">
      <p className="mb-4 text-ink-2 text-sm">Uses your saved settings, knowledge and FAQs. Preview chats don't count toward your limit.</p>
      <div className="max-w-md"><ChatPanel key={`${s.bot.greeting}${s.bot.accent}${s.bot.name}`} name={s.bot.name} greeting={s.bot.greeting} accent={s.bot.accent} onSend={send} testid="chatbot-preview-chat" footer={last || "Model: " + s.bot.model} /></div>
    </Block>
  );
};

const Domains = ({ s, setS }) => {
  const [d, setD] = useState("");
  const [err, setErr] = useState("");
  const add = async (e) => {
    e.preventDefault(); setErr("");
    try { const { data } = await http.post("/portal/chatbot/domains", { domain: d }); setS(data); setD(""); } catch (ex) { setErr(errText(ex)); }
  };
  const remove = async (x) => { const { data } = await http.delete(`/portal/chatbot/domains/${encodeURIComponent(x)}`); setS(data); };
  return (
    <Block n="05" title="Allowed domains" testid="chatbot-domains" right={<span className="font-mono text-xs" data-testid="chatbot-domains-count">{s.bot.domains.length} of {s.domains_limit} used</span>}>
      <p className="mb-4 text-sm text-ink-2">The widget only appears, and only answers, on these sites.</p>
      <ul className="border-t border-rule">{s.bot.domains.map((x) => (
        <li key={x} className="py-3 border-b border-rule flex justify-between items-center" data-testid={`chatbot-domain-${x}`}><span className="font-mono text-sm break-all">{x}</span>
          <button onClick={() => remove(x)} className="p-1" aria-label={`Remove ${x}`} data-testid={`chatbot-domain-remove-${x}`}><X size={16} /></button></li>))}
        {s.bot.domains.length === 0 && <li className="py-3 text-ink-2 text-sm">No domains yet.</li>}
      </ul>
      <form onSubmit={add} className="mt-4 flex flex-col sm:flex-row gap-3 sm:items-end">
        <div className="flex-1"><label htmlFor="dom" className="label">Add a domain</label><input id="dom" value={d} onChange={(e) => setD(e.target.value)} placeholder="yourbusiness.com" className="field !text-base" data-testid="chatbot-domain-input" /></div>
        <button disabled={!d.trim()} className="btn-ink" data-testid="chatbot-domain-add">Add domain</button>
      </form>
      {err && <p className="err" data-testid="chatbot-domain-error">{err}</p>}
    </Block>
  );
};

const Embed = ({ s }) => {
  const snippet = s.snippet;
  const host = s.embed_origin ? new URL(s.embed_origin).hostname : "";
  const copy = async () => { try { await navigator.clipboard.writeText(snippet); toast("Snippet copied. Paste it before </body> on your site."); } catch { toast("Select the snippet and copy it manually."); } };
  return (
    <Block n="06" title="Embed" testid="chatbot-embed">
      <div className="flex flex-col sm:flex-row gap-3">
        <code className="flex-1 min-w-0 block bg-ink text-paper p-4 font-mono text-xs sm:text-sm break-all" data-testid="chatbot-snippet">{snippet}</code>
        <button onClick={copy} className="btn-accent" data-testid="chatbot-copy-snippet"><Copy size={15} /> Copy</button>
      </div>
      <p className="mt-3 text-sm text-ink-2">One line, before the closing &lt;/body&gt; tag. <a href={s.test_page_url} target="_blank" rel="noreferrer" className="underline underline-offset-4" data-testid="chatbot-test-page-link">Open a test page</a> (add <span className="font-mono">{host}</span> as a domain first).</p>
    </Block>
  );
};

const Transcript = ({ id }) => {
  const [c, setC] = useState(null);
  useEffect(() => { http.get(`/portal/chatbot/conversations/${id}`).then(({ data }) => setC(data)); }, [id]);
  if (!c) return <p className="kicker py-2">Loading…</p>;
  return <ol className="mt-3 space-y-2 border-l-2 border-vermilion pl-4" data-testid={`chatbot-transcript-${id}`}>{c.messages.map((m, i) => (
    <li key={i} className="text-sm"><span className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-3">{m.role === "bot" ? "Bot" : "Visitor"}</span><p className="whitespace-pre-wrap">{m.text}</p></li>))}</ol>;
};

const Stats = () => {
  const [st, setSt] = useState(null);
  const [open, setOpen] = useState(null);
  const [conn, setConn] = useState(null);
  useEffect(() => { http.get("/portal/chatbot/stats").then(({ data }) => setSt(data)); http.get("/portal/connect").then(({ data }) => setConn(data)).catch(() => {}); }, []);
  if (!st) return null;
  return (
    <Block n="07" title="Chats, transcripts & leads" testid="chatbot-stats">
      <Figure label={`Chats this month (${st.month})`} value={`${num(st.chats_used, 0)} / ${st.chats_limit === null ? "∞" : num(st.chats_limit, 0)}`} testid="chatbot-chats-used" />
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-10 mt-4">
        <div><p className="kicker mb-3">Conversations</p>
          {st.conversations.length === 0 ? <Empty testid="chatbot-conversations-empty">No conversations yet.</Empty> : (
            <ul className="border-t border-rule">{st.conversations.map((c) => (
              <li key={c.id} className="py-3 border-b border-rule" data-testid={`chatbot-conversation-${c.id}`}>
                <button onClick={() => setOpen(open === c.id ? null : c.id)} className="w-full text-left" data-testid={`chatbot-conversation-toggle-${c.id}`}>
                  <p className="font-semibold truncate">{c.first_message || "(no message)"}</p>
                  <p className="font-mono text-[11px] text-ink-3">{fmtDate(c.started_at)} · {c.origin} · {c.messages} messages{c.lead_captured ? " · lead" : ""}</p>
                </button>
                {open === c.id && <Transcript id={c.id} />}
              </li>))}</ul>)}
        </div>
        <div><p className="kicker mb-3">Captured leads</p>
          <ChatbotLeadsLine c={conn} />
          {st.leads.length === 0 ? <Empty testid="chatbot-leads-empty">No leads captured yet.</Empty> : (
            <ul className="border-t border-rule">{st.leads.map((l) => (
              <li key={l.id} className="py-3 border-b border-rule" data-testid={`chatbot-lead-${l.id}`}><p className="font-semibold">{l.name || "-"}</p>
                <p className="text-sm text-ink-2 break-all">{l.email} · {fmtDate(l.created_at)} · {l.origin}</p></li>))}</ul>)}
        </div>
      </div>
    </Block>
  );
};

export function PortalChatbot() {
  const [s, setS] = useState(null);
  const load = useCallback(() => http.get("/portal/chatbot").then(({ data }) => setS(data)), []);
  useEffect(() => { load(); }, [load]);
  if (!s) return <p className="kicker mt-8">Loading your chatbot…</p>;
  if (!s.active) return <NoPlan />;
  return (
    <div data-testid="portal-chatbot">
      {s.suspended && <p className="mt-8 border border-vermilion p-4" data-testid="chatbot-suspended-notice">Your tools are paused by Fieldwork, so the widget isn't showing on your site. Send us a message if that's unexpected.</p>}
      <TrialMeters only={["website-chatbot"]} testid="chatbot-trial-meters" />
      <Knowledge s={s} setS={setS} />
      <Block n="02" title="FAQs" testid="chatbot-faqs">
        <CrudList prefix="chatbot-faq" basePath="/portal/chatbot/faqs" items={s.faqs} fields={FAQ_FIELDS} onChanged={load} addLabel="Add FAQ" emptyText="No FAQs yet. Add the questions you get asked most."
          renderRow={(f) => <div><p className="font-semibold">{f.question}</p><p className="text-sm text-ink-2 mt-1">{f.answer}</p></div>} />
      </Block>
      <Look s={s} setS={setS} />
      <Preview s={s} />
      <Domains s={s} setS={setS} />
      <Embed s={s} />
      <Stats />
    </div>
  );
}
