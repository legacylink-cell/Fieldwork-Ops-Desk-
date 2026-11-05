import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2 } from "lucide-react";
import { http, errText, num, SEND_FAIL } from "@/lib/api";
import { Block, Empty } from "@/components/app/Ui";
import { VoiceStrip, failText } from "@/pages/Tools";
import { LeadConnector } from "@/components/app/LeadConnector";
import { ConfirmPlan, EmailPreviews } from "@/components/app/ChaserSafety";

export const LIMIT = "You've reached this month's email limit";
const UNITS = ["minutes", "hours", "days"];
const STEP_TONE = { Scheduled: "border-ink/50 text-ink", Sent: "bg-ink text-paper border-ink", Failed: "bg-vermilion text-sheet border-vermilion", Stopped: "border-rule text-ink-3" };
const when = (iso, tz) => (iso ? new Date(iso).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: tz || undefined, timeZoneName: tz ? "short" : undefined }) : "-");
const blank = () => ({ subject: "", body: "Hi {first_name},\n\n", delay_value: 1, delay_unit: "days" });

const StepEditor = ({ step, i, steps, setStep, remove, seqId }) => {
  const [busy, setBusy] = useState(false);
  const write = async () => {
    setBusy(true);
    try {
      const { data } = await http.post(`/portal/sequences/${seqId}/write`, { index: i, steps: steps.map((s) => ({ ...s, subject: s.subject || "-", body: s.body || "-" })), delay_value: step.delay_value, delay_unit: step.delay_unit });
      setStep({ ...step, subject: data.subject, body: data.body }); toast(`Step ${i + 1} written with ${data.model}. Save to keep it.`);
    } catch (e) { toast(failText(e)); } finally { setBusy(false); }
  };
  return (
    <li className="border border-ink p-5 sm:p-6 bg-sheet" data-testid={`followups-step-${i}`}>
      <div className="flex flex-wrap justify-between items-center gap-3">
        <p className="display text-2xl font-medium"><span className="figure text-sm text-vermilion mr-2">{String(i + 1).padStart(2, "0")}</span>Email {i + 1}</p>
        <div className="flex gap-2">
          <button type="button" onClick={write} disabled={busy} className="btn-line !py-2 !px-4 !text-xs" data-testid={`followups-step-${i}-write`}>{busy ? "Writing…" : "Write it for me"}</button>
          {steps.length > 1 && <button type="button" onClick={remove} className="p-2 border border-ink/30" aria-label={`Remove step ${i + 1}`} data-testid={`followups-step-${i}-remove`}><Trash2 size={15} /></button>}
        </div>
      </div>
      <div className="mt-4 flex flex-wrap items-end gap-3">
        <span className="text-sm">Send</span>
        <input type="number" min="0" max="365" value={step.delay_value} onChange={(e) => setStep({ ...step, delay_value: Number(e.target.value) })} className="field !text-base !w-20 font-mono" data-testid={`followups-step-${i}-delay-value`} />
        <select value={step.delay_unit} onChange={(e) => setStep({ ...step, delay_unit: e.target.value })} className="field !text-base !w-32 bg-transparent" data-testid={`followups-step-${i}-delay-unit`}>{UNITS.map((u) => <option key={u}>{u}</option>)}</select>
        <span className="text-sm">after {i === 0 ? "they're enrolled" : "the previous email"}</span>
      </div>
      <label className="label mt-5 block" htmlFor={`s-sub-${i}`}>Subject</label>
      <input id={`s-sub-${i}`} value={step.subject} onChange={(e) => setStep({ ...step, subject: e.target.value })} className="field !text-base" data-testid={`followups-step-${i}-subject`} />
      <label className="label mt-5 block" htmlFor={`s-body-${i}`}>Body</label>
      <textarea id={`s-body-${i}`} rows={7} value={step.body} onChange={(e) => setStep({ ...step, body: e.target.value })} className="w-full p-3 bg-paper border border-ink/30 focus:border-vermilion outline-none resize-y" data-testid={`followups-step-${i}-body`} />
    </li>
  );
};

const LeadRow = ({ l, onChange, tz }) => {
  const [plan, setPlan] = useState(null);
  const act = async (status) => { try { const { data } = await http.post(`/portal/sequence-leads/${l.id}/status`, { status }); onChange(data); } catch (e) { toast(errText(e)); } };
  const ask = async () => { try { setPlan((await http.post("/portal/sequences/plan", { email: l.email })).data); } catch (e) { toast(errText(e)); } };
  const start = async () => {
    try { const { data } = await http.post(`/portal/sequence-leads/${l.id}/start`); setPlan(null); onChange(data); toast("Follow-ups started."); } catch (e) { toast(errText(e)); }
  };
  return (
    <li className="py-4 border-b border-rule" data-testid={`followups-lead-${l.id}`}>
      <div className="flex flex-wrap justify-between gap-3">
        <div className="min-w-0"><p className="font-semibold">{l.name} <span className="font-mono text-[11px] text-ink-3 uppercase ml-2">{l.source}</span></p>
          <p className="text-sm text-ink-2 break-all">{l.email}{l.company ? ` · ${l.company}` : ""}</p></div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-[11px] uppercase tracking-[0.14em]" data-testid={`followups-lead-status-${l.id}`}>{l.status}</span>
          {l.status === "Not started" && <button onClick={ask} className="btn-line !py-1.5 !px-3 !text-xs" data-testid={`followups-lead-start-${l.id}`}>Start follow-ups</button>}
          {l.status === "Active" && <>
            <button onClick={() => act("Replied")} className="btn-line !py-1.5 !px-3 !text-xs" data-testid={`followups-lead-replied-${l.id}`}>Mark replied</button>
            <button onClick={() => act("Stop")} className="btn-line !py-1.5 !px-3 !text-xs" data-testid={`followups-lead-stop-${l.id}`}>Stop</button></>}
        </div>
      </div>
      {plan && <ConfirmPlan plan={plan} testid={`followups-lead-start-confirm-${l.id}`} startLabel="Start follow-ups" onStart={start} onCancel={() => setPlan(null)} />}
      {l.last_reply && (
        <div className="mt-3 border-l-2 border-vermilion pl-3" data-testid={`followups-lead-reply-${l.id}`}>
          <p className="kicker">Reply from {l.last_reply.from} · {when(l.last_reply.at, tz)}</p>
          <p className="mt-1 text-sm whitespace-pre-line break-words">{l.last_reply.text || "(no text)"}</p>
        </div>
      )}
      <ol className="mt-3 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">{l.steps.map((s) => (
        <li key={s.index} className="border border-rule p-2 text-xs" data-testid={`followups-lead-${l.id}-step-${s.index}`}>
          <div className="flex justify-between items-center gap-2"><span className="font-mono">Email {s.index + 1}</span>
            <span className={`border px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.12em] ${STEP_TONE[s.status]}`} data-testid={`followups-lead-${l.id}-step-${s.index}-status`}>{s.status}</span></div>
          <p className="mt-1 text-ink-2 font-mono">{s.status === "Sent" ? `Sent ${when(s.sent_at, tz)}` : s.status === "Scheduled" ? `Due ${when(s.due_at, tz)}` : when(s.sent_at || s.due_at, tz)}</p>
          {s.message_id && <p className="mt-1 font-mono text-[10px] text-ink-3 break-all" data-testid={`followups-lead-${l.id}-step-${s.index}-message-id`}>id {s.message_id}</p>}
          {s.note && <p className="mt-1 text-[11px] text-ink-2" data-testid={`followups-lead-${l.id}-step-${s.index}-note`}>{s.note}</p>}
          {s.error && s.status !== "Sent" && !s.note && <p className="mt-1 text-[11px] text-vermilion" data-testid={`followups-lead-${l.id}-step-${s.index}-error`}>{s.error}{s.retrying ? " (retrying once)" : ""}</p>}
        </li>))}</ol>
    </li>
  );
};

const Leads = ({ seq, reloadSeq }) => {
  const [rows, setRows] = useState([]);
  const [f, setF] = useState({ name: "", email: "", company: "" });
  const [err, setErr] = useState("");
  const [plan, setPlan] = useState(null);
  const load = useCallback(() => http.get(`/portal/sequences/${seq.id}/leads`).then(({ data }) => setRows(data)), [seq.id]);
  useEffect(() => { load(); const t = setInterval(load, 10000); return () => clearInterval(t); }, [load]);
  const add = async (e) => {
    e.preventDefault(); setErr("");
    try { setPlan((await http.post("/portal/sequences/plan", { email: f.email })).data); } catch (ex) { setErr(errText(ex)); }
  };
  const save = async (start) => {
    try {
      await http.post(`/portal/sequences/${seq.id}/leads`, { ...f, start }); setPlan(null); setF({ name: "", email: "", company: "" });
      toast(start ? "Lead added. Follow-ups started." : "Lead added without follow-ups."); load(); reloadSeq();
    } catch (ex) { setErr(errText(ex)); setPlan(null); }
  };
  return (
    <Block n="03" title="Leads" testid="followups-leads" right={<button onClick={load} className="font-mono text-xs underline underline-offset-4" data-testid="followups-leads-refresh">Refresh</button>}>
      <p className="mb-4 text-sm text-ink-2">Leads from your chatbot, lead web address, lead email and CSV join automatically only when "Enroll new leads automatically" is on in the lead connector below. Add others by hand. A reply stops the rest of a lead's emails on its own.</p>
      <form onSubmit={add} className="grid grid-cols-1 sm:grid-cols-4 gap-3 sm:items-end">
        <div><label htmlFor="l-name" className="label">Name</label><input id="l-name" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} className="field !text-base" data-testid="followups-lead-name" /></div>
        <div><label htmlFor="l-email" className="label">Email</label><input id="l-email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} className="field !text-base" data-testid="followups-lead-email" /></div>
        <div><label htmlFor="l-co" className="label">Company (optional)</label><input id="l-co" value={f.company} onChange={(e) => setF({ ...f, company: e.target.value })} className="field !text-base" data-testid="followups-lead-company" /></div>
        <button disabled={!f.name.trim()} className="btn-ink" data-testid="followups-lead-add">Add lead</button>
      </form>
      {err && <p className="err" data-testid="followups-lead-error">{err}</p>}
      {plan && <ConfirmPlan plan={plan} testid="followups-add-confirm" startLabel="Start follow-ups" saveLabel="Add without follow-ups" heldLabel="Add without follow-ups"
        onStart={() => save(true)} onSave={() => save(false)} onCancel={() => setPlan(null)} />}
      <ul className="mt-6 border-t border-rule">{rows.map((l) => <LeadRow key={l.id} l={l} tz={seq.timezone} onChange={(x) => setRows(rows.map((r) => (r.id === x.id ? x : r)))} />)}</ul>
      {rows.length === 0 && <div className="mt-4"><Empty testid="followups-leads-empty">No leads yet.</Empty></div>}
    </Block>
  );
};

export function FollowUps() {
  const [seq, setSeq] = useState(null);
  const [draft, setDraft] = useState(null);
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");
  const load = useCallback(() => http.get("/portal/sequences").then(({ data }) => { setSeq(data[0]); return data[0]; }), []);
  useEffect(() => { load().then((s) => setDraft({ name: s.name, steps: s.steps })).catch((e) => setErr(errText(e))); }, [load]);
  if (err && !seq) return <p className="err mt-8" data-testid="followups-load-error">{err}</p>;
  if (!seq || !draft) return <p className="kicker mt-8">Loading your sequence…</p>;
  const setStep = (i, s) => setDraft({ ...draft, steps: draft.steps.map((x, j) => (j === i ? s : x)) });
  const save = async () => {
    setBusy("save");
    try { const { data } = await http.put(`/portal/sequences/${seq.id}`, draft); setSeq(data); toast("Sequence saved."); } catch (e) { toast(errText(e)); } finally { setBusy(""); }
  };
  const toggle = async () => {
    setBusy("toggle");
    try { const { data } = await http.post(`/portal/sequences/${seq.id}/state`, { on: !seq.on }); setSeq(data); toast(data.on ? "Sequence is On. New leads will be enrolled." : "Sequence is Off. No new enrollments, sends paused."); } catch (e) { toast(errText(e)); } finally { setBusy(""); }
  };
  const test = async (n = 1) => {
    setBusy("test");
    try { const { data } = await http.post(`/portal/sequences/${seq.id}/test/${n}`); setSeq(data); toast(data.last_test.status === "Sent" ? `Test of email ${n} sent to ${data.last_test.to}.` : data.last_test.error); } catch (e) { toast(errText(e, SEND_FAIL)); } finally { setBusy(""); }
  };
  const dirty = JSON.stringify(draft) !== JSON.stringify({ name: seq.name, steps: seq.steps });
  return (
    <div data-testid="tools-followups">
      <VoiceStrip />
      <Block n="01" title={seq.name} testid="followups-sequence" right={
        <button role="switch" aria-checked={seq.on} onClick={toggle} disabled={busy === "toggle"} className="flex items-center gap-3" data-testid="followups-toggle">
          <span className={`relative w-14 h-7 border border-ink transition-colors ${seq.on ? "bg-vermilion" : "bg-sheet"}`}><span className={`absolute left-0 top-0.5 w-5 h-5 bg-ink transition-transform ${seq.on ? "translate-x-8" : "translate-x-0.5"}`} /></span>
          <span className="display text-2xl font-medium" data-testid="followups-state">{seq.on ? "On" : "Off"}</span>
        </button>}>
        <div className="flex flex-wrap gap-x-10 gap-y-2 mb-6 font-mono text-xs text-ink-2">
          <span data-testid="followups-emails-used">Emails this month: <b className="text-ink">{num(seq.emails_used, 0)} / {num(seq.emails_limit, 0)}</b></span>
          <span>{seq.leads} enrolled</span>
          <span>Placeholders: {"{first_name}"} · {"{company}"} (lead's company, or "your business")</span>
        </div>
        {seq.limit_reached && <p className="mb-6 border border-vermilion p-4" data-testid="followups-limit-message">{LIMIT}. Scheduled emails wait until next month.</p>}
        {!seq.on && <p className="mb-6 text-sm text-ink-2" data-testid="followups-off-note">While Off, no one new is enrolled and scheduled emails are held.</p>}
        <div className="mb-6"><label htmlFor="seq-name" className="label">Sequence name</label>
          <input id="seq-name" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} className="field !text-base max-w-md" data-testid="followups-name" /></div>
        <ol className="space-y-4">{draft.steps.map((s, i) => (
          <StepEditor key={i} step={s} i={i} steps={draft.steps} seqId={seq.id} setStep={(x) => setStep(i, x)} remove={() => setDraft({ ...draft, steps: draft.steps.filter((_, j) => j !== i) })} />))}</ol>
        <div className="mt-6 flex flex-wrap gap-3">
          {draft.steps.length < 4 && <button onClick={() => setDraft({ ...draft, steps: [...draft.steps, blank()] })} className="btn-line" data-testid="followups-add-step"><Plus size={15} /> Add email</button>}
          <button onClick={save} disabled={busy === "save" || !dirty} className="btn-accent" data-testid="followups-save">{busy === "save" ? "Saving…" : dirty ? "Save sequence" : "Saved"}</button>
        </div>
      </Block>
      <Block n="02" title="Preview and test" testid="followups-test">
        <p className="text-sm text-ink-2 mb-4">See each saved email as a lead gets it, with a sample lead, and send any step to your account address. Tests count toward this month's emails.</p>
        {dirty && <p className="mb-2 text-xs text-ink-3">Save first, so the preview and test match.</p>}
        {seq.last_test && <p className="mb-2 font-mono text-xs" data-testid="followups-test-status">Last test{seq.last_test.step ? ` of email ${seq.last_test.step}` : ""} {when(seq.last_test.at, seq.timezone)} to {seq.last_test.to}: <b className={seq.last_test.status === "Sent" ? "" : "text-vermilion"}>{seq.last_test.status === "Sent" ? "sent" : "failed"}</b>{seq.last_test.message_id ? ` · id ${seq.last_test.message_id}` : ""}{seq.last_test.error ? ` · ${seq.last_test.error}` : ""}</p>}
        <EmailPreviews url={`/portal/sequences/${seq.id}/preview`} version={JSON.stringify(seq.steps)} prefix="followups"
          onTest={test} busy={busy === "test" || dirty} kicker="Preview, with a sample lead." />
      </Block>
      <Leads seq={seq} reloadSeq={load} />
      <LeadConnector />
    </div>
  );
}
