import { useCallback, useEffect, useState } from "react";
import { Link, Outlet, useLocation, useOutletContext } from "react-router-dom";
import { toast } from "sonner";
import { Lock, Copy, RotateCcw } from "lucide-react";
import { http, errText, fmtDate } from "@/lib/api";
import { Block, Empty } from "@/components/app/Ui";
import { AppTabs } from "@/components/app/AppShell";
import { MODELS } from "@/components/audit/Steps";
import { ToolCard, GetStarted } from "@/pages/Billing";
import { ConnectInbox } from "@/components/app/ConnectInbox";
import { VerifyGate, TrialMeters, useUnverified, usageChanged } from "@/components/app/Trial";

export const LOCKED = "This tool isn't active yet";
export const FAILED = "That didn't go through. Try again";
const TONES = ["Friendly", "Professional", "Warm", "Concise", "Playful"];

export const failText = (e) => (!e?.response || e.response.status >= 500 ? FAILED : errText(e, FAILED));

const SELF = ["email-reply-drafter", "review-replies", "lead-follow-up"];
const PATH_TOOL = { "/portal/tools/email": "email-reply-drafter", "/portal/tools/reviews": "review-replies", "/portal/tools/follow-ups": "lead-follow-up" };

const ErrLine = ({ err, slug, testid }) => (
  <div>
    <p className="err" data-testid={testid}>{err}</p>
    {err.includes("trial allowance") && <GetStarted slug={slug} testid={`${testid}-get-started`} className="btn-accent mt-3" />}
  </div>
);

const ToolLocked = ({ slug }) => {
  const [b, setB] = useState(null);
  useEffect(() => { http.get("/billing").then(({ data }) => setB(data)); }, []);
  const t = b?.tools.find((x) => x.slug === slug);
  return <div className="mt-8 max-w-xl border-t border-l border-ink" data-testid={`tools-tool-locked-${slug}`}>{t ? <ToolCard t={t} /> : <p className="kicker p-6">Loading…</p>}</div>;
};

const Locked = () => {
  const [b, setB] = useState(null);
  const unverified = useUnverified();
  useEffect(() => { http.get("/billing").then(({ data }) => setB(data)); }, []);
  if (unverified) return <VerifyGate testid="tools-verify-gate" />;
  return (
    <div className="mt-10" data-testid="tools-locked">
      <Lock size={18} className="text-vermilion" />
      <h2 className="display text-4xl sm:text-5xl font-medium max-w-3xl mt-4">Writing tools, switched on one at a time.</h2>
      <p className="mt-4 text-ink-2 max-w-xl">Pick only the ones you need. They write in your voice, with the model you choose.</p>
      <div className="mt-10 grid grid-cols-1 md:grid-cols-3 border-t border-l border-ink">
        {b ? b.tools.filter((x) => SELF.includes(x.slug)).map((x) => <ToolCard key={x.slug} t={x} />) : <p className="kicker p-6">Loading…</p>}
      </div>
    </div>
  );
};

export function ToolsLayout() {
  const { pathname } = useLocation();
  const [t, setT] = useState(null);
  const load = useCallback(() => http.get("/portal/tools").then(({ data }) => setT(data)), []);
  useEffect(() => { load(); }, [load]);
  if (!t) return <p className="kicker mt-8">Loading your tools…</p>;
  if (!t.access && t.reason === "plan") return <Locked />;
  return (
    <div data-testid="portal-tools">
      {t.reason === "suspended" && <p className="mt-8 border border-vermilion p-4" data-testid="tools-suspended-notice">{t.message}. Drafting and follow-up sends are on hold. Send us a message if that's unexpected.</p>}
      <AppTabs wrap prefix="tools" tabs={[["/portal/tools", "Voice & model", "voice"], ["/portal/tools/email", "Email drafter", "email", "email-reply-drafter"], ["/portal/tools/reviews", "Review replies", "reviews", "review-replies"], ["/portal/tools/follow-ups", "Follow-ups", "followups", "lead-follow-up"]].filter((x) => !x[3] || t.tools?.[x[3]]).map((x) => x.slice(0, 3))} />
      {Object.values(t.tools || {}).some((v) => !v) && <p className="mt-4 text-sm text-ink-2" data-testid="tools-more-note">More writing tools are in <Link to="/portal/billing" className="underline underline-offset-4" data-testid="tools-more-link">Tools &amp; billing</Link>.</p>}
      <TrialMeters only={["email-reply-drafter", "review-replies", "lead-follow-up"]} testid="tools-trial-meters" />
      {PATH_TOOL[pathname] && !t.tools?.[PATH_TOOL[pathname]] ? <ToolLocked slug={PATH_TOOL[pathname]} /> : <Outlet context={{ t, setT, reload: load }} />}
    </div>
  );
}

export const VoiceStrip = () => {
  const { t } = useOutletContext();
  const v = t.voice;
  return (
    <div className="mt-8 flex flex-wrap gap-x-6 gap-y-2 border-y border-rule py-3 font-mono text-xs text-ink-2" data-testid="tools-voice-summary">
      <span>Tone: <b className="text-ink" data-testid="tools-voice-tone">{v.tone}</b></span>
      <span>Signs off: <b className="text-ink" data-testid="tools-voice-signoff">{v.signoff || "-"}</b></span>
      <span>Avoids: <b className="text-ink" data-testid="tools-voice-avoid">{v.avoid.length ? v.avoid.join(", ") : "-"}</b></span>
      <span>Model: <b className="text-vermilion" data-testid="tools-model-in-use">{t.model}</b></span>
      <Link to="/portal/tools" className="underline underline-offset-4" data-testid="tools-edit-voice-link">Edit</Link>
    </div>
  );
};

const VoiceForm = () => {
  const { t, setT } = useOutletContext();
  const [f, setF] = useState({ ...t.voice, avoidText: t.voice.avoid.join(", ") });
  const [busy, setBusy] = useState(false);
  const save = async (e) => {
    e.preventDefault(); setBusy(true);
    try {
      const { data } = await http.put("/portal/tools/voice", { description: f.description, tone: f.tone, signoff: f.signoff, avoid: f.avoidText.split(",").map((x) => x.trim()).filter(Boolean) });
      setT(data); toast("Brand voice saved. Every writing tool uses it now.");
    } catch (ex) { toast(errText(ex)); } finally { setBusy(false); }
  };
  return (
    <Block n="01" title="Brand voice" testid="tools-voice">
      <form onSubmit={save} className="grid grid-cols-1 sm:grid-cols-2 gap-6">
        <div className="sm:col-span-2"><label htmlFor="v-desc" className="label">About your business (the only facts we'll use)</label>
          <textarea id="v-desc" rows={4} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} className="field !text-base resize-y" placeholder="What you do, where, opening hours, how people reach you." data-testid="tools-voice-description" /></div>
        <div><label htmlFor="v-tone" className="label">Tone</label>
          <select id="v-tone" value={f.tone} onChange={(e) => setF({ ...f, tone: e.target.value })} className="field !text-base bg-transparent" data-testid="tools-voice-tone-select">{TONES.map((x) => <option key={x}>{x}</option>)}</select></div>
        <div><label htmlFor="v-sign" className="label">Sign-off name</label>
          <input id="v-sign" value={f.signoff} onChange={(e) => setF({ ...f, signoff: e.target.value })} className="field !text-base" placeholder="Maya" data-testid="tools-voice-signoff-input" /></div>
        <div className="sm:col-span-2"><label htmlFor="v-avoid" className="label">Words and phrases to avoid (comma separated)</label>
          <input id="v-avoid" value={f.avoidText} onChange={(e) => setF({ ...f, avoidText: e.target.value })} className="field !text-base" placeholder="cheap, no worries" data-testid="tools-voice-avoid-input" /></div>
        <div><button disabled={busy} className="btn-accent" data-testid="tools-voice-save">{busy ? "Saving…" : "Save brand voice"}</button></div>
        <p className="sm:col-span-2 text-xs text-ink-2" data-testid="tools-voice-applies">Used by Email Reply Drafter, Review Replies, Lead Follow-Up, Support Triage, Onboarding packs, Invoice Chaser, Appointment Reminders and the cover note on quotes. Your chatbot starts from this tone and the words to avoid. Prices, quote lines and totals are never changed by your voice.</p>
      </form>
    </Block>
  );
};

const ModelPicker = () => {
  const { t, setT } = useOutletContext();
  const pick = async (label) => {
    try { const { data } = await http.put("/portal/tools/model", { model: label }); setT(data); toast(`Your tools now use ${label}.`); } catch (ex) { toast(errText(ex)); }
  };
  return (
    <Block n="02" title="Model" testid="tools-model">
      <p className="mb-4 text-sm text-ink-2">One setting for every self-serve tool, including your chatbot.</p>
      <div className="grid grid-cols-1 sm:grid-cols-3 border border-ink divide-y sm:divide-y-0 sm:divide-x divide-ink" role="radiogroup">
        {MODELS.map((m) => (
          <button type="button" role="radio" aria-checked={t.model === m.label} key={m.slug} onClick={() => pick(m.label)}
            className={`text-left p-4 transition-colors ${t.model === m.label ? "bg-ink text-paper" : "bg-sheet hover:bg-surface"}`} data-testid={`tools-model-${m.slug}`}>
            <span className="block display text-xl font-medium">{m.label}</span><span className="block text-xs mt-1 opacity-70">{m.note}</span>
          </button>))}
      </div>
      <p className="mt-2 font-mono text-xs text-ink-2" data-testid="tools-model-saved">In use: {t.model}</p>
    </Block>
  );
};

export function ToolsHome() {
  return (<div data-testid="tools-home"><VoiceStrip /><VoiceForm /><ModelPicker /></div>);
}

const Output = ({ item, busy, onRegenerate, p }) => {
  const [text, setText] = useState(item.output);
  useEffect(() => setText(item.output), [item]);
  const copy = async () => { try { await navigator.clipboard.writeText(text); toast("Copied."); } catch { toast("Select the text and copy it manually."); } };
  return (
    <div className="mt-8" data-testid={`${p}-result`}>
      <div className="flex flex-wrap justify-between items-end gap-3 pb-2 border-b border-ink">
        <p className="kicker">Your draft (edit freely)</p>
        <p className="font-mono text-xs text-ink-2" data-testid={`${p}-output-model`}>{item.model} · {item.seconds}s</p>
      </div>
      <textarea value={text} onChange={(e) => setText(e.target.value)} rows={Math.min(18, Math.max(8, text.split("\n").length + 2))} className="w-full mt-3 p-4 bg-sheet border border-ink/30 focus:border-vermilion outline-none text-base leading-relaxed resize-y" data-testid={`${p}-output`} />
      <div className="mt-3 flex gap-3">
        <button type="button" onClick={copy} className="btn-ink" data-testid={`${p}-copy`}><Copy size={15} /> Copy</button>
        <button type="button" onClick={onRegenerate} disabled={busy} className="btn-line" data-testid={`${p}-regenerate`}><RotateCcw size={15} /> {busy ? "Writing…" : "Regenerate"}</button>
      </div>
    </div>
  );
};

const History = ({ tool, items, onPick, p }) => (
  <Block n="·" title="History" testid={`${p}-history`} right={<span className="font-mono text-xs">Last 20</span>}>
    {items.length === 0 ? <Empty testid={`${p}-history-empty`}>Nothing yet. Your drafts land here.</Empty> : (
      <ul className="border-t border-rule">{items.map((h) => (
        <li key={h.id} className="border-b border-rule" data-testid={`${p}-history-item-${h.id}`}>
          <button onClick={() => onPick(h)} className="w-full text-left py-3 hover:bg-surface transition-colors px-1">
            <p className="font-mono text-[11px] text-ink-3">{fmtDate(h.created_at)} {new Date(h.created_at).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })} · {tool === "email" ? h.input.intent : `${h.input.stars}★ ${h.input.platform}`} · {h.model}</p>
            <p className="truncate text-sm mt-1">{((tool === "email" ? h.input?.email : h.input?.review) || "").slice(0, 90)}</p>
            <p className="truncate text-sm text-ink-2">{h.output.split("\n").filter((l) => l.trim())[1] || h.output}</p>
          </button>
        </li>))}</ul>)}
  </Block>
);

const useDraftTool = (tool) => {
  const [item, setItem] = useState(null);
  const [hist, setHist] = useState([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const loadHist = useCallback(() => http.get(`/portal/tools/history?tool=${tool}`).then(({ data }) => setHist(data)), [tool]);
  useEffect(() => { loadHist(); }, [loadHist]);
  const run = async (path, body) => {
    setBusy(true); setErr("");
    try { const { data } = await http.post(path, body); setItem(data); loadHist(); usageChanged(); } catch (e) { setErr(failText(e)); } finally { setBusy(false); }
  };
  return { item, setItem, hist, busy, err, setErr, run };
};

const INTENTS = ["Answer", "Apologise", "Decline politely", "Ask for details"];

export function EmailDrafter() {
  const [email, setEmail] = useState("");
  const [intent, setIntent] = useState("Answer");
  const d = useDraftTool("email");
  const { t } = useOutletContext();
  const off = t.reason === "suspended";
  const pick = (h) => { d.setItem(h); setEmail(h.input?.email || ""); setIntent(h.input?.intent || "Answer"); };
  const go = (e) => {
    e?.preventDefault();
    if (!email.trim()) { d.setErr("Paste the email you want to reply to"); return; }
    d.run("/portal/tools/email/draft", { email, intent });
  };
  return (
    <div data-testid="tools-email">
      <VoiceStrip />
      <Block n="01" title="Email reply drafter" testid="email-drafter">
        <form onSubmit={go}>
          <label htmlFor="em" className="label">The customer's email</label>
          <textarea id="em" rows={8} value={email} onChange={(e) => setEmail(e.target.value)} className="w-full p-4 bg-sheet border border-ink/30 focus:border-vermilion outline-none resize-y" placeholder="Paste it here, signature and all." data-testid="email-input" />
          <p className="label mt-6">What should the reply do?</p>
          <div className="flex flex-wrap gap-2" role="radiogroup">{INTENTS.map((x) => (
            <button type="button" role="radio" aria-checked={intent === x} key={x} onClick={() => setIntent(x)}
              className={`px-4 py-2 border text-sm transition-colors ${intent === x ? "bg-ink text-paper border-ink" : "border-ink/40 hover:border-ink"}`} data-testid={`email-intent-${x.toLowerCase().replace(/\s+/g, "-")}`}>{x}</button>))}</div>
          <button disabled={d.busy || off} className="btn-accent mt-6" data-testid="email-draft-button">{d.busy ? "Drafting…" : "Draft reply"}</button>
        </form>
        {d.err && <ErrLine err={d.err} slug="email-reply-drafter" testid="email-error" />}
        {d.item && <Output item={d.item} busy={d.busy} onRegenerate={go} p="email" />}
      </Block>
      <ConnectInbox kind="drafts" />
      <History tool="email" items={d.hist} onPick={pick} p="email" />
    </div>
  );
}

const PLATFORMS = ["Google", "Yelp", "Facebook", "Other"];

export function ReviewWriter() {
  const [review, setReview] = useState("");
  const [stars, setStars] = useState(5);
  const [platform, setPlatform] = useState("Google");
  const d = useDraftTool("review");
  const { t } = useOutletContext();
  const off = t.reason === "suspended";
  const pick = (h) => { d.setItem(h); setReview(h.input.review); setStars(h.input.stars); setPlatform(h.input.platform); };
  const go = (e) => {
    e?.preventDefault();
    if (!review.trim()) { d.setErr("Paste the review you want to reply to"); return; }
    d.run("/portal/tools/review/draft", { review, stars, platform });
  };
  return (
    <div data-testid="tools-reviews">
      <VoiceStrip />
      <Block n="01" title="Review replies" testid="review-writer">
        <form onSubmit={go}>
          <label htmlFor="rv" className="label">The review</label>
          <textarea id="rv" rows={6} value={review} onChange={(e) => setReview(e.target.value)} className="w-full p-4 bg-sheet border border-ink/30 focus:border-vermilion outline-none resize-y" placeholder="Paste the review text." data-testid="review-input" />
          <div className="mt-6 flex flex-col sm:flex-row gap-8">
            <div><p className="label">Stars</p><div className="flex" role="radiogroup">{[1, 2, 3, 4, 5].map((n) => (
              <button type="button" role="radio" aria-checked={stars === n} key={n} onClick={() => setStars(n)}
                className={`w-11 h-11 border -ml-px first:ml-0 figure text-lg transition-colors ${stars === n ? "bg-ink text-paper border-ink" : "border-ink/40 hover:bg-surface"}`} data-testid={`review-stars-${n}`}>{n}</button>))}</div></div>
            <div><p className="label">Platform</p><div className="flex flex-wrap gap-2" role="radiogroup">{PLATFORMS.map((x) => (
              <button type="button" role="radio" aria-checked={platform === x} key={x} onClick={() => setPlatform(x)}
                className={`px-4 py-2 border text-sm transition-colors ${platform === x ? "bg-ink text-paper border-ink" : "border-ink/40 hover:border-ink"}`} data-testid={`review-platform-${x.toLowerCase()}`}>{x}</button>))}</div></div>
          </div>
          <button disabled={d.busy || off} className="btn-accent mt-6" data-testid="review-draft-button">{d.busy ? "Writing…" : "Write reply"}</button>
        </form>
        {d.err && <ErrLine err={d.err} slug="review-replies" testid="review-error" />}
        {d.item && <Output item={d.item} busy={d.busy} onRegenerate={go} p="review" />}
      </Block>
      <ConnectInbox kind="reviews" />
      <History tool="review" items={d.hist} onPick={pick} p="review" />
    </div>
  );
}
