import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Copy, RefreshCw, Upload } from "lucide-react";
import { http, errText, fmtDate } from "@/lib/api";
import { Block, Empty } from "@/components/app/Ui";
import { ConfirmPlan } from "@/components/app/ChaserSafety";
import { copyText } from "@/components/site/RoiShare";

export const CopyBtn = ({ text, label = "Copy", testid }) => {
  const [done, setDone] = useState(false);
  const go = async () => { if (await copyText(text)) { setDone(true); setTimeout(() => setDone(false), 2000); } };
  return (
    <button type="button" onClick={go} className="btn-line !py-2 !px-3 text-sm inline-flex items-center gap-2" data-testid={testid}>
      <Copy size={14} aria-hidden="true" /> <span aria-live="polite">{done ? "Copied" : label}</span>
    </button>
  );
};

export const AddressRow = ({ label, value, testid }) => (
  <div className="py-3 border-b border-rule">
    <p className="label">{label}</p>
    <div className="flex flex-wrap items-center gap-3">
      <code className="font-mono text-sm break-all min-w-0" data-testid={`${testid}-value`}>{value}</code>
      <CopyBtn text={value} testid={`${testid}-copy`} />
    </div>
  </div>
);

const snippet = (url) => `<form action="${url}" method="POST">
  <input name="name" placeholder="Your name">
  <input name="email" type="email" placeholder="Email">
  <input name="phone" placeholder="Phone">
  <textarea name="message" placeholder="How can we help?"></textarea>
  <input name="website_url" style="display:none" tabindex="-1" autocomplete="off">
  <input type="hidden" name="redirect" value="https://yoursite.com/thanks">
  <button type="submit">Send</button>
</form>`;

const Toggle = ({ on, onChange, label, testid, disabled }) => (
  <label className="flex items-start gap-3 py-2 cursor-pointer">
    <input type="checkbox" checked={on} disabled={disabled} onChange={(e) => onChange(e.target.checked)} className="mt-1 accent-[var(--vermilion,#d2401f)]" data-testid={testid} />
    <span className="text-sm">{label}</span>
  </label>
);

const STATUS_TONE = { Enrolled: "bg-ink text-paper", New: "border border-ink", "Needs review": "bg-vermilion text-sheet", "Over trial limit": "bg-vermilion text-sheet", "Not enrolled": "border border-rule text-ink-2" };

export const ChatbotLeadsLine = ({ c, testid = "chatbot-leads-route" }) => {
  if (!c || !c.access) return null;
  const link = "underline underline-offset-4 font-semibold";
  return (
    <p className="mt-2 text-sm text-ink-2" data-testid={testid}>
      {c.chatbot_leads === "no_sequence" ? <>Chatbot leads: saved to Leads. <a href="/portal/tools/follow-ups" className={link} data-testid={`${testid}-setup`}>Set up a follow-up sequence first</a></>
        : c.chatbot_leads === "on" ? <>Chatbot leads: go into {c.sequence_name}{c.sequence_on ? "" : " (the sequence is Off, so they wait as Not enrolled)"}.</>
          : <>Chatbot leads: saved to Leads, follow-ups are off. <a href="/portal/tools/follow-ups#auto-follow-ups" className={link} data-testid={`${testid}-turn-on`}>Turn on</a></>}
    </p>
  );
};

const LeadItem = ({ l, onEnrolled }) => {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [plan, setPlan] = useState(null);
  const ask = async () => { try { setPlan((await http.post("/portal/sequences/plan", { email: l.email })).data); } catch (e) { toast(errText(e)); } };
  const enroll = async () => {
    setBusy(true);
    try { await http.post(`/portal/connect/leads/${l.id}/enroll`); setPlan(null); toast("Lead enrolled. Follow-ups started."); onEnrolled(); } catch (e) { toast(errText(e)); } finally { setBusy(false); }
  };
  return (
    <li className="border-b border-rule py-3" data-testid={`connect-lead-${l.id}`}>
      <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="w-full text-left flex flex-wrap items-baseline justify-between gap-2" data-testid={`connect-lead-toggle-${l.id}`}>
        <span className="min-w-0"><b>{l.name || l.email || l.phone || "Unnamed lead"}</b> <span className="text-ink-2 text-sm break-all">{l.email}{l.phone ? ` · ${l.phone}` : ""}</span></span>
        <span className="flex gap-2 items-center font-mono text-xs">
          <span className="text-ink-2">{l.source}</span>
          <span className={`px-2 py-0.5 ${STATUS_TONE[l.status] || "border border-ink"}`} data-testid={`connect-lead-status-${l.id}`}>{l.status}</span>
          {l.crm_status && <span className={`px-2 py-0.5 border ${l.crm_status === "Sent to CRM" ? "border-ink" : "border-vermilion text-vermilion"}`}>{l.crm_status}</span>}
        </span>
      </button>
      {open && (
        <div className="mt-3 text-sm space-y-1" data-testid={`connect-lead-detail-${l.id}`}>
          {l.company && <p>Company: {l.company}</p>}
          {l.enroll_error && <p className="text-ink-2">Follow-ups: {l.enroll_error}</p>}
          {l.sequence_name && <p className="text-ink-2">Follow-ups: enrolled in {l.sequence_name}</p>}
          {l.crm_error && <p className="text-vermilion">CRM: {l.crm_error}</p>}
          {l.conversation_id && <p className="text-ink-2">From a chatbot conversation (see Website chatbot, Conversations).</p>}
          {l.email && !l.sequence_name && ["New", "Not enrolled"].includes(l.status) && (
            <button type="button" onClick={ask} disabled={busy} className="btn-line !py-1.5 !px-3 !text-xs mt-2" data-testid={`connect-lead-enroll-${l.id}`}>{busy ? "Enrolling…" : "Enroll in follow-ups"}</button>
          )}
          {plan && <ConfirmPlan plan={plan} testid={`connect-lead-enroll-confirm-${l.id}`} startLabel="Start follow-ups" onStart={enroll} onCancel={() => setPlan(null)} />}
          <ol className="mt-2 space-y-2">{l.history.map((h, i) => (
            <li key={i} className="border-l-2 border-rule pl-3"><span className="font-mono text-xs text-ink-2">{fmtDate(h.at)} · {h.source}</span>
              {h.message && <p className="whitespace-pre-wrap">{h.message}</p>}</li>))}</ol>
        </div>
      )}
    </li>
  );
};

const CsvImport = ({ onDone }) => {
  const [csv, setCsv] = useState("");
  const [pv, setPv] = useState(null);
  const [busy, setBusy] = useState(false);
  const preview = async (text, mapping) => {
    try { const { data } = await http.post("/portal/connect/leads/csv/preview", { csv: text, mapping }); setPv(data); } catch (e) { toast(errText(e)); }
  };
  const file = (e) => { const f = e.target.files?.[0]; if (!f) return; f.text().then((t) => { setCsv(t); preview(t); }); };
  const run = async () => {
    setBusy(true);
    try { const { data } = await http.post("/portal/connect/leads/csv/import", { csv, mapping: pv.mapping }); toast(`Imported ${data.stored} leads${data.skipped ? `, skipped ${data.skipped} with no email or phone` : ""}.`); setPv(null); setCsv(""); onDone(); }
    catch (e) { toast(errText(e)); } finally { setBusy(false); }
  };
  return (
    <div data-testid="connect-csv">
      <label className="btn-line !py-2 !px-3 text-sm inline-flex items-center gap-2 cursor-pointer"><Upload size={14} aria-hidden="true" /> Choose a CSV file
        <input type="file" accept=".csv,text/csv" onChange={file} className="sr-only" data-testid="connect-csv-file" /></label>
      {pv && (
        <div className="mt-4" data-testid="connect-csv-preview">
          <p className="text-sm">{pv.rows} rows. Check which column goes where:</p>
          <div className="mt-3 grid sm:grid-cols-2 gap-3">{pv.columns.map((c) => (
            <div key={c}><label htmlFor={`map-${c}`} className="label break-all">{c}</label>
              <select id={`map-${c}`} value={pv.mapping[c] || ""} onChange={(e) => preview(csv, { ...pv.mapping, [c]: e.target.value })} className="field !text-base" data-testid={`connect-csv-map-${c}`}>
                <option value="">Skip</option>{pv.fields.map((f) => <option key={f} value={f}>{f.replace("_", " ")}</option>)}</select></div>))}</div>
          <p className="kicker mt-4">First rows</p>
          <ul className="font-mono text-xs mt-2 space-y-1 break-all">{pv.sample.map((r, i) => <li key={i}>{[r.name, r.email, r.phone, r.company].filter(Boolean).join(" · ") || "(no email or phone, will be skipped)"}</li>)}</ul>
          <button onClick={run} disabled={busy} className="btn-accent mt-4" data-testid="connect-csv-import">{busy ? "Importing…" : `Import ${pv.rows} leads`}</button>
        </div>
      )}
    </div>
  );
};

export const LeadConnector = () => {
  const [c, setC] = useState(null);
  const [list, setList] = useState([]);
  const [ty, setTy] = useState("");
  const load = useCallback(() => {
    http.get("/portal/connect").then(({ data }) => { setC(data); setTy(data.thank_you_url); }).catch(() => setC(false));
    http.get("/portal/connect/leads").then(({ data }) => setList(data)).catch(() => {});
  }, []);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (c && window.location.hash === "#auto-follow-ups") document.getElementById("auto-follow-ups")?.scrollIntoView({ block: "start" });
  }, [c]);
  if (c === false) return null;
  if (!c) return <p className="kicker mt-14">Loading lead connector…</p>;
  const save = async (body) => { try { const { data } = await http.put("/portal/connect", body); setC(data); toast("Saved."); } catch (e) { toast(errText(e)); } };
  const regen = async () => {
    if (!window.confirm("Make a new web address? The old one stops working right away, so update your form or Zap after this.")) return;
    try { const { data } = await http.post("/portal/connect/regenerate"); setC(data); toast("New web address ready. The old one no longer works."); } catch (e) { toast(errText(e)); }
  };
  return (
    <>
      <Block n="04" title="Lead connector" testid="connect-setup">
        {!c.access && <p className="mb-4 border border-vermilion p-4" data-testid="connect-no-access">Turn on Lead Follow-ups to start collecting leads here.</p>}
        {c.trial && <p className="mb-4 font-mono text-xs" data-testid="connect-trial">Trial: {c.trial_used} of {c.trial_cap} leads</p>}
        <AddressRow label="Private web address (forms, Zapier, JSON)" value={c.web_url} testid="connect-web-url" />
        <button onClick={regen} className="mt-3 btn-line !py-2 !px-3 text-sm inline-flex items-center gap-2" data-testid="connect-regenerate"><RefreshCw size={14} aria-hidden="true" /> Make a new address</button>
        <AddressRow label="Lead email (forward or BCC lead notifications here)" value={c.lead_email} testid="connect-lead-email" />
        <div className="mt-6 grid grid-cols-1 lg:grid-cols-2 gap-8">
          <div className="min-w-0">
            <p className="kicker">HTML form</p>
            <pre className="mt-2 p-3 bg-sheet border border-ink/30 font-mono text-[11px] overflow-x-auto" data-testid="connect-snippet">{snippet(c.web_url)}</pre>
            <div className="mt-2"><CopyBtn text={snippet(c.web_url)} label="Copy form code" testid="connect-snippet-copy" /></div>
          </div>
          <div className="min-w-0">
            <p className="kicker">Zapier (Webhooks by Zapier)</p>
            <ol className="mt-2 list-decimal pl-5 text-sm space-y-1" data-testid="connect-zapier-steps">
              <li>Pick your trigger, for example a new form entry or a new Facebook lead.</li>
              <li>Add an action: Webhooks by Zapier, event POST.</li>
              <li>URL: paste your private web address above. Payload type: Json.</li>
              <li>Data: add name, email, phone, company and message, mapped from the trigger.</li>
              <li>Test the step. The lead shows up in the list below.</li>
            </ol>
            <p className="mt-3 text-xs text-ink-2">Field names like full_name, e-mail or tel also work.</p>
          </div>
        </div>
        <div id="auto-follow-ups" className="mt-6 border-t border-ink pt-4 scroll-mt-24">
          <Toggle on={c.auto_enroll} onChange={(v) => save({ auto_enroll: v })} testid="connect-auto-enroll"
            label={`Enroll new leads automatically${c.sequence_on ? "" : " (your sequence is Off right now)"}. Their follow-up emails go out on their own, without asking you first. This includes chatbot leads, your lead web address and lead email, and CSV imports. People who unsubscribed or were stopped are never enrolled again.`} />
          <ChatbotLeadsLine c={c} testid="connect-chatbot-leads-route" />
          <Toggle on={c.crm_push} onChange={(v) => save({ crm_push: v })} testid="connect-crm-push" disabled={!c.crm_connected && !c.crm_push}
            label={c.crm_connected ? "Also send new leads to my connected CRM" : "Send new leads to my CRM (connect HubSpot or Pipedrive in CRM Data Entry first)"} />
          <form onSubmit={(e) => { e.preventDefault(); save({ thank_you_url: ty }); }} className="mt-3 flex flex-wrap gap-3 items-end">
            <div className="min-w-0 flex-1"><label htmlFor="connect-thanks" className="label">Thank-you page after a form is sent (optional)</label>
              <input id="connect-thanks" value={ty} onChange={(e) => setTy(e.target.value)} placeholder="https://yoursite.com/thanks" className="field !text-base w-full" data-testid="connect-thank-you" /></div>
            <button className="btn-ink" data-testid="connect-thank-you-save">Save</button>
          </form>
        </div>
      </Block>
      <Block n="05" title="Leads" testid="connect-leads" right={<span className="font-mono text-xs text-ink-2">{list.length} total</span>}>
        <CsvImport onDone={load} />
        {list.length === 0 ? <Empty>No leads yet. Send a test from your form or Zap, or forward a lead email.</Empty> : (
          <ul className="mt-6" data-testid="connect-lead-list">{list.map((l) => <LeadItem key={l.id} l={l} onEnrolled={load} />)}</ul>
        )}
      </Block>
    </>
  );
};
