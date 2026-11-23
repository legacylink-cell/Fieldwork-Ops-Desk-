import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Copy } from "lucide-react";
import { http } from "@/lib/api";
import { Block } from "@/components/app/Ui";
import { ToolGate } from "@/components/app/ToolGate";
import { TrialMeters } from "@/components/app/Trial";
import { CATS, PRIS, STATUSES } from "@/lib/triage";
import { TriageView } from "@/components/app/triage/TriageView";
import { TriageList } from "@/components/app/triage/TriageList";
import { TriageTrash } from "@/components/app/triage/TriageTrash";
import { ReplyRules, focusRule } from "@/components/app/triage/ReplyRules";
import { TidyBanner } from "@/components/app/triage/TidyBanner";
import { TriageDrafts } from "@/components/app/triage/TriageDrafts";
import { Compose } from "@/components/app/triage/compose/Compose";

const copy = (t, msg) => { navigator.clipboard?.writeText(t); toast(msg); };

const GUIDES = {
  Gmail: ["Open Gmail Settings (gear icon), See all settings, then Forwarding and POP/IMAP.", "Click Add a forwarding address and paste your private address.", "Gmail sends a confirmation to us. The code and link appear on this page within a few minutes: click the link (or enter the code in Gmail).", "Back in Gmail choose Forward a copy of incoming mail to your private address, keep Gmail's copy in the Inbox, and Save."],
  Outlook: ["In Outlook on the web open Settings, Mail, then Forwarding.", "Turn on Enable forwarding and paste your private address.", "Check Keep a copy of forwarded messages, then Save.", "If your organization blocks forwarding, ask your IT admin to allow it for this address, or use a rule (Settings, Mail, Rules) that forwards to it."],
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
      <label className="mt-6 flex items-center gap-2 text-sm"><input type="checkbox" checked={s.alerts_on} onChange={toggle} data-testid="triage-alerts-toggle" /> Email me right away about urgent or high-priority messages</label>
      <p className="mt-2 text-xs text-ink-2">A daily digest arrives at 8:00 a.m. when there were messages in the last 24 hours. Replies are never sent without your click.</p>
    </div>
  );
};

function TriageInner() {
  const [params] = useSearchParams();
  const [s, setS] = useState(null);
  const [rows, setRows] = useState(null);
  const [f, setF] = useState({ category: "", priority: "", status: "", q: "" });
  const [open, setOpen] = useState(null);
  const [tab, setTab] = useState("inbox");
  const [compose, setCompose] = useState(null);
  const [rules, setRules] = useState(null);
  const load = () => http.get("/portal/triage/messages", { params: f }).then(({ data }) => setRows(data));
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [f]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    http.get("/portal/triage/setup").then(({ data }) => setS(data));
    http.get("/portal/triage/rules").then(({ data }) => setRules(data)).catch(() => {});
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
        {compose ? <Compose id={compose === "new" ? null : compose} onClose={() => { setCompose(null); load(); }} />
          : open ? <TriageView m={open} onBack={() => { setOpen(null); load(); }} onChange={changed} rules={rules?.rules} onEditRule={focusRule} tz={s?.timezone} /> : (
          <>
            <div className="flex flex-wrap items-center gap-2 mb-4" role="tablist">
              <button onClick={() => setCompose("new")} className="btn-accent !py-2 !text-sm mr-2" data-testid="triage-new-email">New email</button>
              {[["inbox", "Inbox"], ["drafts", "Drafts"], ["trash", "Trash"]].map(([k, l]) => (
                <button key={k} role="tab" aria-selected={tab === k} onClick={() => { setTab(k); if (k === "inbox") load(); }}
                  className={`px-3 py-1.5 text-sm border transition-colors ${tab === k ? "bg-ink text-paper border-ink" : "border-rule hover:border-ink"}`} data-testid={`triage-tab-${k}`}>{l}</button>))}
            </div>
            {tab === "trash" ? <TriageTrash /> : tab === "drafts" ? <TriageDrafts onOpen={setCompose} tz={s?.timezone} /> : (
              <>
                <TidyBanner onDone={load} />
                <div className="flex flex-wrap gap-3 mb-4">
                  {sel("category", CATS, "Category")}{sel("priority", PRIS, "Priority")}{sel("status", STATUSES, "Status")}
                  <input className="field !text-sm grow min-w-[160px] !w-auto" placeholder="Search sender or subject" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} aria-label="Search" data-testid="triage-search" />
                </div>
                {!rows ? <p className="kicker">Loading…</p> : <TriageList rows={rows} onOpen={setOpen} reload={load} tz={s?.timezone}
                  emptyText={f.status || f.category || f.priority || f.q ? "No messages match these filters." : "No messages yet. Forward your support inbox to your private address below."} />}
              </>
            )}
          </>
        )}
      </Block>
      <Block n="02" title="Reply rules" testid="triage-rules-block">{rules ? <ReplyRules data={rules} setRules={(r) => setRules({ ...rules, rules: r })} /> : <p className="kicker">Loading…</p>}</Block>
      <Block n="03" title="Set up forwarding" testid="triage-setup-block">{s ? <Setup s={s} setS={setS} /> : <p className="kicker">Loading…</p>}</Block>
    </div>
  );
}

export function PortalTriage() {
  return <ToolGate slug="support-triage"><TriageInner /></ToolGate>;
}
