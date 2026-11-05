import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Upload, FileText } from "lucide-react";
import { http, errText, fmtDate } from "@/lib/api";
import { Block, Pill, Empty } from "@/components/app/Ui";
import { ToolGate, cur } from "@/components/app/ToolGate";
import { TrialMeters, usageChanged } from "@/components/app/Trial";
import { ConfirmPlan, PauseAll, StepPreviews } from "@/components/app/ChaserSafety";

const iso = (d) => d.toISOString().slice(0, 10);
const BUCKETS = [["not_due", "Not due"], ["d1_30", "1 to 30 days"], ["d31_60", "31 to 60 days"], ["d61_plus", "61+ days"]];

const Dashboard = ({ d }) => (
  <div data-testid="chaser-dashboard">
    <dl className="grid grid-cols-1 sm:grid-cols-3 border-y border-ink">
      {[["Outstanding", d.outstanding, "chaser-outstanding"], ["Overdue", d.overdue, "chaser-overdue"], ["Collected this month", d.collected_this_month, "chaser-collected"]].map(([l, v, id]) => (
        <div key={id} className="py-5 pr-4"><dt className="kicker">{l}</dt><dd className="figure text-4xl mt-1" data-testid={id}>{cur(v, d.currency)}</dd></div>
      ))}
    </dl>
    <div className="mt-4 grid grid-cols-2 md:grid-cols-4 gap-px bg-rule border border-rule" data-testid="chaser-aging">
      {BUCKETS.map(([k, l]) => (
        <div key={k} className="bg-paper p-4" data-testid={`chaser-bucket-${k}`}><p className="kicker">{l}</p>
          <p className="figure text-2xl mt-1">{cur(d.buckets[k].amount, d.currency)}</p><p className="font-mono text-xs text-ink-2">{d.buckets[k].count} invoice{d.buckets[k].count === 1 ? "" : "s"}</p></div>
      ))}
    </div>
  </div>
);

const AddInvoice = ({ onDone }) => {
  const blank = { customer_name: "", customer_email: "", invoice_number: "", amount: "", currency: "USD", issue_date: iso(new Date()), due_date: iso(new Date(Date.now() + 14 * 864e5)), pay_link: "" };
  const [f, setF] = useState(blank);
  const [err, setErr] = useState("");
  const [plan, setPlan] = useState(null);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const go = async (e) => {
    e.preventDefault(); setErr("");
    try { setPlan((await http.post("/portal/chaser/plan", { customer_email: f.customer_email, due_date: f.due_date })).data); }
    catch (e2) { setErr(errText(e2)); }
  };
  const save = async (chase) => {
    try {
      await http.post("/portal/chaser", { ...f, amount: Number(f.amount), chase });
      setF(blank); setPlan(null); usageChanged(); onDone();
      toast(chase && !plan.held ? "Invoice added. Reminders are scheduled." : "Invoice saved. Nothing will be sent until you resume it.");
    } catch (e2) { setErr(errText(e2)); setPlan(null); }
  };
  const fields = [["customer_name", "Customer name", "text"], ["customer_email", "Customer email", "email"], ["invoice_number", "Invoice number", "text"], ["amount", "Amount", "number"],
    ["issue_date", "Issue date", "date"], ["due_date", "Due date", "date"], ["pay_link", "Pay link (optional)", "url"]];
  return (
    <form onSubmit={go} className="grid grid-cols-1 md:grid-cols-4 gap-x-6 gap-y-4" data-testid="chaser-add-form">
      {fields.map(([k, l, t]) => (
        <div key={k} className={k === "pay_link" ? "md:col-span-2" : ""}><label className="label" htmlFor={`inv-${k}`}>{l}</label>
          <input id={`inv-${k}`} type={t} step={t === "number" ? "0.01" : undefined} required={k !== "pay_link"} className="field !text-base" value={f[k]} onChange={set(k)} data-testid={`chaser-add-${k}`} /></div>
      ))}
      <div><label className="label" htmlFor="inv-cur">Currency</label>
        <select id="inv-cur" className="field !text-base" value={f.currency} onChange={set("currency")} data-testid="chaser-add-currency">{["USD", "CAD", "AUD", "NZD", "EUR", "GBP"].map((c) => <option key={c}>{c}</option>)}</select></div>
      <div className="md:col-span-4"><button className="btn-accent" disabled={!!plan} data-testid="chaser-add-submit">Add invoice</button>{err && <p className="err" data-testid="chaser-add-error">{err}</p>}
        {plan && <ConfirmPlan plan={plan} testid="chaser-add-confirm" onStart={() => save(true)} onSave={() => save(false)} onCancel={() => setPlan(null)} />}</div>
    </form>
  );
};

const ImportCsv = ({ onDone }) => {
  const ref = useRef(null);
  const [rep, setRep] = useState(null);
  const [pre, setPre] = useState(null);
  const [err, setErr] = useState("");
  const go = async (file) => {
    setErr(""); setRep(null); setPre(null);
    if (!file) return;
    try { const csv = await file.text(); const { data } = await http.post("/portal/chaser/import/preview", { csv }); setPre({ ...data, csv }); }
    catch (e) { setErr(errText(e)); } finally { ref.current.value = ""; }
  };
  const run = async (chase) => {
    try { const { data } = await http.post("/portal/chaser/import", { csv: pre.csv, chase }); setRep(data); setPre(null); usageChanged(); onDone(); }
    catch (e) { setErr(errText(e)); setPre(null); }
  };
  return (
    <div data-testid="chaser-import">
      <p className="text-sm text-ink-2 max-w-2xl">Columns we recognize: customer name, email, invoice number, amount, due date, plus optional currency, issue date and pay link. Header names can vary.</p>
      <input ref={ref} type="file" accept=".csv,text/csv" className="hidden" onChange={(e) => go(e.target.files[0])} data-testid="chaser-import-input" />
      <button onClick={() => ref.current.click()} className="btn-line mt-4" data-testid="chaser-import-button"><Upload size={15} /> Import a CSV</button>
      {err && <p className="err" data-testid="chaser-import-error">{err}</p>}
      {pre && <ConfirmPlan plan={{ message: pre.summary, steps: [] }} testid="chaser-import-confirm" startLabel="Import and start chasing" saveLabel="Import without chasing"
        onStart={pre.ready ? () => run(true) : null} onSave={pre.ready ? () => run(false) : null} onCancel={() => setPre(null)} />}
      {rep && (
        <div className="mt-4 border border-ink p-4" data-testid="chaser-import-report">
          <p className="display text-2xl" data-testid="chaser-import-summary">{rep.summary}</p>
          <p className="mt-1 font-mono text-xs text-ink-2">Mapped: {Object.entries(rep.mapping).filter(([, v]) => v).map(([k, v]) => `${v} → ${k.replace("_", " ")}`).join(", ")}</p>
          {rep.reasons.length > 0 && <ul className="mt-3 text-sm">{rep.reasons.map((r) => <li key={r.row} data-testid={`chaser-import-reason-${r.row}`}>Row {r.row}{r.invoice_number ? ` (${r.invoice_number})` : ""}: {r.reason}</li>)}</ul>}
        </div>
      )}
    </div>
  );
};

const Reminders = () => {
  const [s, setS] = useState(null);
  const [busy, setBusy] = useState(false);
  const [ver, setVer] = useState(0);
  useEffect(() => { http.get("/portal/chaser/settings").then(({ data }) => setS(data)); }, []);
  if (!s) return <p className="kicker">Loading…</p>;
  const write = async () => {
    setBusy(true);
    try { const { data } = await http.post("/portal/chaser/settings/write"); setS(data); toast("Reminders written in your voice. Review and save any edits."); }
    catch (e) { toast(errText(e)); } finally { setBusy(false); }
  };
  const save = async () => {
    try { const { data } = await http.put("/portal/chaser/settings", { schedule: s.schedule.map(Number), steps: s.steps, send_hour: Number(s.send_hour) }); setS(data); setVer((v) => v + 1); toast("Reminder schedule saved."); }
    catch (e) { toast(errText(e)); }
  };
  const setStep = (i, p) => setS({ ...s, steps: s.steps.map((x, j) => (j === i ? { ...x, ...p } : x)) });
  const when = (d) => (Number(d) < 0 ? `${-d} days before due` : Number(d) === 0 ? "On the due date" : `${d} days after due`);
  return (
    <div data-testid="chaser-reminders">
      <div className="flex flex-wrap gap-3 items-center">
        <button onClick={write} disabled={busy} className="btn-accent" data-testid="chaser-write-reminders">{busy ? "Writing…" : "Write my reminders"}</button>
        <p className="font-mono text-xs text-ink-2">Placeholders: {s.placeholders.map((p) => `{${p}}`).join(" ")}</p>
      </div>
      <div className="mt-5 flex flex-wrap items-end gap-3" data-testid="chaser-send-time">
        <div><label className="label" htmlFor="chaser-hour">Send reminders at</label>
          <select id="chaser-hour" className="field !text-base !w-40" value={s.send_hour} onChange={(e) => setS({ ...s, send_hour: e.target.value })} data-testid="chaser-send-hour">
            {Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{new Date(2000, 0, 1, h).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })}</option>)}
          </select></div>
        <p className="font-mono text-xs text-ink-2 pb-3" data-testid="chaser-timezone">Your time zone: {s.timezone}. Change it in your business profile.</p>
      </div>
      <ol className="mt-6 border-t border-ink">
        {s.steps.map((st, i) => (
          <li key={i} className="py-5 border-b border-rule grid grid-cols-1 md:grid-cols-12 gap-4" data-testid={`chaser-step-${i}`}>
            <div className="md:col-span-3"><p className="figure text-sm text-vermilion">Step {i + 1}</p>
              <label className="label mt-2" htmlFor={`st-d-${i}`}>Day offset</label>
              <input id={`st-d-${i}`} type="number" className="field !text-base !w-24" value={s.schedule[i]} onChange={(e) => setS({ ...s, schedule: s.schedule.map((x, j) => (j === i ? e.target.value : x)) })} data-testid={`chaser-step-${i}-offset`} />
              <p className="font-mono text-xs text-ink-2 mt-1">{when(s.schedule[i])}</p></div>
            <div className="md:col-span-9 space-y-2">
              <input className="field !text-base" value={st.subject} onChange={(e) => setStep(i, { subject: e.target.value })} aria-label="Subject" data-testid={`chaser-step-${i}-subject`} />
              <textarea rows={6} className="field !text-sm" value={st.body} onChange={(e) => setStep(i, { body: e.target.value })} aria-label="Body" data-testid={`chaser-step-${i}-body`} />
            </div>
          </li>
        ))}
      </ol>
      <button onClick={save} className="btn-ink mt-6" data-testid="chaser-save-reminders">Save schedule</button>
      <StepPreviews version={ver} />
    </div>
  );
};

const ACTIONS = { "Not due": ["paid", "pause", "dispute"], Overdue: ["paid", "pause", "dispute"], Paused: ["resume", "paid"], Disputed: ["reopen", "paid"], "Payment claimed": ["paid", "resume"], Paid: ["reopen"] };
const LABEL = { paid: "Mark paid", pause: "Pause", resume: "Resume", dispute: "Disputed", reopen: "Reopen" };

const Row = ({ inv, reload, open, setOpen, tz, paused }) => {
  const at = (iso) => new Date(iso).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: tz, timeZoneName: "short" });
  const pdfRef = useRef(null);
  const [plan, setPlan] = useState(null);
  const post = async (a) => { try { await http.post(`/portal/chaser/${inv.id}/status`, { action: a }); setPlan(null); reload(); } catch (e) { toast(errText(e)); setPlan(null); } };
  const act = async (a) => {
    if (a !== "resume" && a !== "reopen") return post(a);
    try { setPlan({ ...(await http.get(`/portal/chaser/${inv.id}/plan`)).data, action: a }); } catch (e) { toast(errText(e)); }
  };
  const del = async () => { await http.delete(`/portal/chaser/${inv.id}`); reload(); };
  const pdf = async (file) => {
    if (!file) return;
    const fd = new FormData(); fd.append("file", file);
    try { await http.post(`/portal/chaser/${inv.id}/pdf`, fd); toast("Invoice PDF attached."); reload(); } catch (e) { toast(errText(e)); }
  };
  return (
    <li className="border-b border-rule" data-testid={`chaser-row-${inv.invoice_number}`}>
      <button onClick={() => setOpen(open ? null : inv.id)} className="w-full py-3 grid grid-cols-12 gap-3 items-center text-left hover:bg-sheet">
        <span className="col-span-4 sm:col-span-2 font-mono text-sm">{inv.invoice_number}</span>
        <span className="col-span-8 sm:col-span-3">{inv.customer_name}</span>
        <span className="col-span-4 sm:col-span-2 font-mono text-xs text-ink-2">Due {fmtDate(inv.due_date)}</span>
        <span className="col-span-4 sm:col-span-2 figure text-right">{cur(inv.amount, inv.currency)}</span>
        <span className="col-span-4 sm:col-span-3 text-right"><Pill status={inv.status === "Overdue" ? `Overdue ${inv.days_overdue}d` : inv.status} testid={`chaser-row-${inv.invoice_number}-status`} /></span>
      </button>
      {open && (
        <div className="pb-5 pl-1" data-testid={`chaser-detail-${inv.invoice_number}`}>
          <p className="text-sm text-ink-2">{inv.customer_email}{inv.pay_link ? ` · ${inv.pay_link}` : ""}{inv.has_pdf ? " · PDF attached" : ""}</p>
          {inv.pause_reason && inv.status !== "Open" && <p className="mt-2 text-sm font-semibold" data-testid={`chaser-reason-${inv.invoice_number}`}>{inv.pause_reason}</p>}
          {inv.last_reply && (
            <div className="mt-3 border-l-2 border-vermilion pl-3" data-testid={`chaser-reply-${inv.invoice_number}`}>
              <p className="kicker">Reply from {inv.last_reply.from} · {fmtDate(inv.last_reply.at)}</p>
              <p className="mt-1 text-sm whitespace-pre-wrap">{inv.last_reply.text || "(no text)"}</p>
            </div>
          )}
          <ol className="mt-3 flex flex-wrap gap-2" data-testid={`chaser-steps-${inv.invoice_number}`}>
            {inv.steps.map((s) => <li key={s.step} className="border border-rule px-2 py-1 font-mono text-xs" title={s.error || ""}>Step {s.step}: {s.status}{s.sent_at ? ` ${at(s.sent_at)}` : s.due_at ? ` ${at(s.due_at)}` : ""}</li>)}
          </ol>
          <div className="mt-4 flex flex-wrap gap-2">
            {(ACTIONS[inv.status] || []).filter((a) => !((inv.unsubscribed || paused) && (a === "resume" || a === "reopen"))).map((a) => <button key={a} onClick={() => act(a)} className={a === "paid" ? "btn-ink !py-2" : "btn-line !py-2"} data-testid={`chaser-${a}-${inv.invoice_number}`}>{LABEL[a]}</button>)}
            <input ref={pdfRef} type="file" accept="application/pdf,.pdf" className="hidden" onChange={(e) => pdf(e.target.files[0])} />
            <button onClick={() => pdfRef.current.click()} className="btn-line !py-2" data-testid={`chaser-pdf-${inv.invoice_number}`}><FileText size={14} /> {inv.has_pdf ? "Replace PDF" : "Attach PDF"}</button>
            <button onClick={del} className="text-sm underline underline-offset-4 text-vermilion ml-2" data-testid={`chaser-delete-${inv.invoice_number}`}>Delete</button>
          </div>
          {plan && <ConfirmPlan plan={plan} testid={`chaser-resume-confirm-${inv.invoice_number}`} startLabel="Start chasing" onStart={() => post(plan.action)} onCancel={() => setPlan(null)} />}
        </div>
      )}
    </li>
  );
};

function ChaserInner() {
  const [params] = useSearchParams();
  const [invs, setInvs] = useState(null);
  const [dash, setDash] = useState(null);
  const [open, setOpen] = useState(params.get("open"));
  const [paused, setPaused] = useState(false);
  const [tz, setTz] = useState(undefined);
  const load = () => {
    http.get("/portal/chaser").then(({ data }) => setInvs(data)); http.get("/portal/chaser/dashboard").then(({ data }) => setDash(data));
    http.get("/portal/chaser/settings").then(({ data }) => { setPaused(!!data.paused_all); setTz(data.timezone || undefined); });
  };
  useEffect(load, []);
  return (
    <div data-testid="chaser-page">
      <TrialMeters only={["invoice-chaser"]} testid="chaser-trial-meters" />
      <Block n="01" title="Money owed to you" testid="chaser-dashboard-block">{dash ? <Dashboard d={dash} /> : <p className="kicker">Loading…</p>}</Block>
      <Block n="02" title="Invoices" testid="chaser-list">
        <PauseAll paused={paused} onChange={load} />
        {!invs ? <p className="kicker">Loading…</p> : !invs.length ? <Empty testid="chaser-empty">No invoices yet. Add one below or import a CSV.</Empty> : (
          <ul className="border-t border-ink">{invs.map((i) => <Row key={i.id} inv={i} reload={load} open={open === i.id} setOpen={setOpen} tz={tz} paused={paused} />)}</ul>
        )}
      </Block>
      <Block n="03" title="Add an invoice" testid="chaser-add"><AddInvoice onDone={load} /><div className="mt-10"><ImportCsv onDone={load} /></div></Block>
      <Block n="04" title="Reminder schedule" testid="chaser-schedule"><Reminders /></Block>
    </div>
  );
}

export function PortalChaser() {
  return <ToolGate slug="invoice-chaser"><ChaserInner /></ToolGate>;
}
