import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Copy, ArrowLeft } from "lucide-react";
import { http, errText, SEND_FAIL } from "@/lib/api";
import { Block, Pill, Empty } from "@/components/app/Ui";
import { ToolGate } from "@/components/app/ToolGate";
import { TrialMeters } from "@/components/app/Trial";

const CATS = ["Urgent", "Billing", "Question", "Complaint", "Sales lead", "Other"];
const PRIS = ["High", "Normal", "Low"];
const when = (s) => new Date(s).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
const copy = (t, msg) => { navigator.clipboard?.writeText(t); toast(msg); };

const GUIDES = {
  Gmail: ["Open Gmail Settings (gear icon), See all settings, then Forwarding and POP/IMAP.", "Click Add a forwarding address and paste your private address.", "Gmail sends a confirmation to us. The code and link appear on this page within a few minutes: click the link (or enter the code in Gmail).", "Back in Gmail choose Forward a copy of incoming mail to your private address, keep Gmail's copy in the Inbox, and Save."],
  Outlook: ["In Outlook on the web open Settings, Mail, then Forwarding.", "Turn on Enable forwarding and paste your private address.", "Tick Keep a copy of forwarded messages, then Save.", "If your organisation blocks forwarding, ask your IT admin to allow it for this address, or use a rule (Settings, Mail, Rules) that forwards to it."],
  Other: ["Find the forwarding or redirect setting for your support inbox (often under Settings, Mail, Forwarding or Filters).", "Forward all mail, or only mail to your support address, to your private address.", "Keep a copy in your own inbox so nothing is lost.", "Send yourself a test email; it should appear below within a few minutes."],
};

const Setup = ({ s, setS }) => {
  const [tab, setTab] = useState("Gmail");
  const toggle = async () => { const { data } = await http.put("/portal/triage/setup", { alerts_on: !s.alerts_on }); setS(data); };
  return (
    <div data-testid="triage-setup">
      <p className="label">Your private forwarding address</p>
      <div className="flex flex-wrap items-center gap-3">
        <code className="font-mono text-base sm:text-lg break-all bg-sheet border border-ink px-3 py-2" data-testid="triage-address">{s.address}</code>
        <button onClick={() => copy(s.address, "Address copied.")} className="btn-line !py-2" data-testid="triage-copy-address"><Copy size={14} /> Copy</button>
      </div>
      {s.forwarding && (
        <div className="mt-5 border border-vermilion p-4" data-testid="triage-forwarding">
          <p className="kicker text-vermilion">Gmail forwarding confirmation received</p>
          {s.forwarding.code && <p className="mt-2">Confirmation code: <b className="font-mono" data-testid="triage-forwarding-code">{s.forwarding.code}</b></p>}
          {s.forwarding.link && <a href={s.forwarding.link} target="_blank" rel="noreferrer" className="mt-2 inline-block underline break-all" data-testid="triage-forwarding-link">Open the confirmation link</a>}
        </div>
      )}
      <div className="mt-6 flex gap-2" role="tablist">
        {Object.keys(GUIDES).map((g) => <button key={g} role="tab" onClick={() => setTab(g)} className={`px-3 py-1.5 text-sm border ${tab === g ? "bg-ink text-paper border-ink" : "border-rule"}`} data-testid={`triage-guide-${g.toLowerCase()}`}>{g}</button>)}
      </div>
      <ol className="mt-4 list-decimal pl-5 space-y-2 max-w-2xl text-sm" data-testid="triage-guide-steps">{GUIDES[tab].map((t, i) => <li key={i}>{t}</li>)}</ol>
      <label className="mt-6 flex items-center gap-2 text-sm"><input type="checkbox" checked={s.alerts_on} onChange={toggle} data-testid="triage-alerts-toggle" /> Email me straight away about urgent or high-priority messages</label>
      <p className="mt-2 text-xs text-ink-2">A daily digest arrives at 8:00 a.m. when there were messages in the last 24 hours. Replies are never sent without your click.</p>
    </div>
  );
};

const View = ({ m, onBack, onChange }) => {
  const [draft, setDraft] = useState(m.draft);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => { setDraft(m.draft); setErr(""); }, [m.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const patch = async (b) => { const { data } = await http.patch(`/portal/triage/messages/${m.id}`, b); onChange(data); };
  const send = async () => {
    setErr("");
    if (/\[to confirm/i.test(draft)) { setErr("Fill in the [To confirm] parts before sending."); return; }
    setBusy(true);
    try { const { data } = await http.post(`/portal/triage/messages/${m.id}/reply`, { draft }); onChange(data); toast(`Reply sent to ${m.from_email}.`); }
    catch (e) { setErr(errText(e, SEND_FAIL)); } finally { setBusy(false); }
  };
  return (
    <article data-testid="triage-view" className="min-w-0">
      <button onClick={onBack} className="text-sm underline underline-offset-4 inline-flex items-center gap-1 mb-4" data-testid="triage-back"><ArrowLeft size={14} /> All messages</button>
      <h3 className="display text-2xl sm:text-3xl break-words" data-testid="triage-view-subject">{m.subject}</h3>
      <p className="mt-1 text-sm text-ink-2 break-all">{m.from_name ? `${m.from_name} · ` : ""}{m.from_email} · {when(m.received_at)}</p>
      <p className="mt-4 border-l-4 border-vermilion pl-3" data-testid="triage-view-summary">{m.summary}</p>
      <div className="mt-4 flex flex-wrap gap-3">
        <select value={m.category} onChange={(e) => patch({ category: e.target.value })} className="field !w-auto !text-sm" aria-label="Category" data-testid="triage-view-category">{CATS.map((c) => <option key={c}>{c}</option>)}</select>
        <select value={m.priority} onChange={(e) => patch({ priority: e.target.value })} className="field !w-auto !text-sm" aria-label="Priority" data-testid="triage-view-priority">{PRIS.map((c) => <option key={c}>{c}</option>)}</select>
        <span className="self-center"><Pill status={m.status} testid="triage-view-status" /></span>
      </div>
      <p className="kicker mt-6">Original email</p>
      <pre className="mt-2 whitespace-pre-wrap break-words font-sans text-sm bg-sheet border border-rule p-4 max-h-80 overflow-auto" data-testid="triage-view-body">{m.body}</pre>
      {m.attachments?.length > 0 && <p className="mt-2 text-xs text-ink-2">Attachments: {m.attachments.join(", ")}</p>}
      <p className="kicker mt-6">Draft reply</p>
      {m.error && <p className="err">{m.error}</p>}
      <textarea rows={10} className="field !text-sm mt-2" value={draft} onChange={(e) => setDraft(e.target.value)} aria-label="Draft reply" data-testid="triage-view-draft" />
      {err && <p className="err" data-testid="triage-send-error">{err}</p>}
      <div className="mt-4 flex flex-wrap gap-3">
        <button onClick={send} disabled={busy || m.status === "Over limit"} className="btn-accent" data-testid="triage-send-reply">{busy ? "Sending…" : "Send reply"}</button>
        <button onClick={() => copy(draft, "Reply copied.")} className="btn-line" data-testid="triage-copy-reply"><Copy size={14} /> Copy reply</button>
        {m.status !== "Done" && <button onClick={() => patch({ status: "Done", draft })} className="btn-line" data-testid="triage-mark-done">Mark done</button>}
        {m.status === "Done" && <button onClick={() => patch({ status: "Open" })} className="btn-line" data-testid="triage-reopen">Reopen</button>}
      </div>
    </article>
  );
};

function TriageInner() {
  const [params] = useSearchParams();
  const [s, setS] = useState(null);
  const [rows, setRows] = useState(null);
  const [f, setF] = useState({ category: "", priority: "", status: "", q: "" });
  const [open, setOpen] = useState(null);
  const load = () => http.get("/portal/triage/messages", { params: f }).then(({ data }) => setRows(data));
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [f]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    http.get("/portal/triage/setup").then(({ data }) => setS(data));
    if (params.get("open")) http.get(`/portal/triage/messages/${params.get("open")}`).then(({ data }) => setOpen(data)).catch(() => {});
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const changed = (m) => { setOpen(m); setRows((r) => r?.map((x) => (x.id === m.id ? m : x))); };
  const sel = (k, opts, label) => (
    <select value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} className="field !w-auto !text-sm" aria-label={label} data-testid={`triage-filter-${k}`}>
      <option value="">{label}: all</option>{opts.map((o) => <option key={o}>{o}</option>)}</select>
  );
  return (
    <div data-testid="triage-page" className="min-w-0">
      <TrialMeters only={["support-triage"]} testid="triage-trial-meters" />
      {s?.over_cap && <p className="mb-6 bg-vermilion text-sheet px-4 py-3 text-sm" data-testid="triage-cap-message">{s.cap_message}{s.held ? ` ${s.held} email${s.held === 1 ? " is" : "s are"} waiting and won't be sorted.` : ""}</p>}
      <Block n="01" title="Support inbox" testid="triage-inbox">
        {open ? <View m={open} onBack={() => { setOpen(null); load(); }} onChange={changed} /> : (
          <>
            <div className="flex flex-wrap gap-3 mb-4">
              {sel("category", CATS, "Category")}{sel("priority", PRIS, "Priority")}{sel("status", ["Open", "Done"], "Status")}
              <input className="field !text-sm grow min-w-[160px] !w-auto" placeholder="Search sender or subject" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} aria-label="Search" data-testid="triage-search" />
            </div>
            {!rows ? <p className="kicker">Loading…</p> : !rows.length ? <Empty testid="triage-empty">No messages yet. Forward your support inbox to your private address below.</Empty> : (
              <ul className="border-t border-ink" data-testid="triage-list">{rows.map((m) => (
                <li key={m.id} className="border-b border-rule">
                  <button onClick={() => setOpen(m)} className="w-full py-3 grid grid-cols-12 gap-x-3 gap-y-1 text-left hover:bg-sheet min-w-0" data-testid={`triage-row-${m.id}`}>
                    <span className="col-span-12 sm:col-span-3 text-sm truncate min-w-0">{m.from_name || m.from_email}</span>
                    <span className="col-span-12 sm:col-span-5 min-w-0"><span className="block truncate">{m.subject}</span><span className="block text-xs text-ink-2 truncate">{m.summary}</span></span>
                    <span className="col-span-12 sm:col-span-4 flex flex-wrap gap-2 sm:justify-end items-center">
                      {m.category && <Pill status={m.category} testid={`triage-row-category-${m.id}`} />}{m.priority && <Pill status={m.priority} />}<Pill status={m.status} testid={`triage-row-status-${m.id}`} />
                      <span className="font-mono text-[11px] text-ink-2">{when(m.received_at)}</span>
                    </span>
                  </button>
                </li>))}</ul>
            )}
          </>
        )}
      </Block>
      <Block n="02" title="Set up forwarding" testid="triage-setup-block">{s ? <Setup s={s} setS={setS} /> : <p className="kicker">Loading…</p>}</Block>
    </div>
  );
}

export function PortalTriage() {
  return <ToolGate slug="support-triage"><TriageInner /></ToolGate>;
}
