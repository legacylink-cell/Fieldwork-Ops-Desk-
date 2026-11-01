import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { ArrowUp, ArrowDown, X, Plus, FileDown, Copy } from "lucide-react";
import { http, errText, fmtDate, SEND_FAIL } from "@/lib/api";
import { Block, Pill, Empty } from "@/components/app/Ui";
import { ToolGate, cur, openPdf } from "@/components/app/ToolGate";
import { TrialMeters, usageChanged } from "@/components/app/Trial";

const newId = () => Math.random().toString(36).slice(2, 12);

const Rates = ({ rates, reload }) => {
  const blank = { name: "", unit: "each", unit_price: "", description: "" };
  const [f, setF] = useState(blank);
  const [edit, setEdit] = useState(null);
  const save = async (e) => {
    e.preventDefault();
    const body = { ...f, unit_price: Number(f.unit_price) };
    try { edit ? await http.put(`/portal/quotes/rates/${edit}`, body) : await http.post("/portal/quotes/rates", body); setF(blank); setEdit(null); reload(); }
    catch (e2) { toast(errText(e2)); }
  };
  const del = async (id) => { await http.delete(`/portal/quotes/rates/${id}`); reload(); };
  return (
    <Block n="03" title="Your rate card" testid="rate-card">
      <p className="text-ink-2 -mt-2 mb-4 max-w-2xl">Every price on a quote comes from here. Work that isn't on your rate card is flagged so you can price it yourself.</p>
      <ul className="border-t border-ink">
        {rates.map((r) => (
          <li key={r.id} className="py-3 border-b border-rule grid grid-cols-12 gap-3 items-center" data-testid={`rate-row-${r.id}`}>
            <div className="col-span-12 sm:col-span-6"><p className="font-medium">{r.name}</p>{r.description && <p className="text-sm text-ink-2">{r.description}</p>}</div>
            <p className="col-span-6 sm:col-span-3 figure text-lg">{cur(r.unit_price)} <span className="font-mono text-xs text-ink-2">/ {r.unit}</span></p>
            <div className="col-span-6 sm:col-span-3 flex justify-end gap-3 text-sm">
              <button onClick={() => { setEdit(r.id); setF({ ...r }); }} className="underline underline-offset-4" data-testid={`rate-edit-${r.id}`}>Edit</button>
              <button onClick={() => del(r.id)} className="underline underline-offset-4 text-vermilion" data-testid={`rate-delete-${r.id}`}>Remove</button>
            </div>
          </li>
        ))}
        {!rates.length && <li className="py-4 text-ink-2" data-testid="rate-empty">No items yet. Add the services you charge for.</li>}
      </ul>
      <form onSubmit={save} className="mt-6 grid grid-cols-1 md:grid-cols-12 gap-4 items-end" data-testid="rate-form">
        <div className="md:col-span-4"><label className="label" htmlFor="r-name">Item</label><input id="r-name" className="field !text-base" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid="rate-name" /></div>
        <div className="md:col-span-2"><label className="label" htmlFor="r-unit">Unit</label><input id="r-unit" className="field !text-base" value={f.unit} onChange={(e) => setF({ ...f, unit: e.target.value })} data-testid="rate-unit" /></div>
        <div className="md:col-span-2"><label className="label" htmlFor="r-price">Price</label><input id="r-price" type="number" step="0.01" min="0" required className="field !text-base" value={f.unit_price} onChange={(e) => setF({ ...f, unit_price: e.target.value })} data-testid="rate-price" /></div>
        <div className="md:col-span-4"><label className="label" htmlFor="r-desc">Description</label><input id="r-desc" className="field !text-base" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} data-testid="rate-description" /></div>
        <div className="md:col-span-12 flex gap-3">
          <button className="btn-ink" data-testid="rate-save">{edit ? "Save item" : "Add item"}</button>
          {edit && <button type="button" onClick={() => { setEdit(null); setF(blank); }} className="btn-line" data-testid="rate-cancel">Cancel</button>}
        </div>
      </form>
    </Block>
  );
};

const NewQuote = ({ onCreated }) => {
  const [f, setF] = useState({ name: "", email: "", phone: "", job: "" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const go = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      const { data } = await http.post("/portal/quotes/draft", { customer: { name: f.name, email: f.email, phone: f.phone }, job: f.job });
      setF({ name: "", email: "", phone: "", job: "" }); usageChanged(); onCreated(data);
    } catch (e2) { setErr(errText(e2)); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={go} className="grid grid-cols-1 md:grid-cols-3 gap-x-8 gap-y-5" data-testid="new-quote-form">
      <div><label className="label" htmlFor="nq-name">Customer name</label><input id="nq-name" className="field !text-base" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid="new-quote-name" /></div>
      <div><label className="label" htmlFor="nq-email">Customer email</label><input id="nq-email" type="email" className="field !text-base" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} data-testid="new-quote-email" /></div>
      <div><label className="label" htmlFor="nq-phone">Phone</label><input id="nq-phone" className="field !text-base" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} data-testid="new-quote-phone" /></div>
      <div className="md:col-span-3"><label className="label" htmlFor="nq-job">What's the job?</label>
        <textarea id="nq-job" rows={4} required minLength={3} className="field !text-base" placeholder="Describe the work in plain words, the way the customer asked for it." value={f.job} onChange={(e) => setF({ ...f, job: e.target.value })} data-testid="new-quote-job" /></div>
      <div className="md:col-span-3">
        <button className="btn-accent" disabled={busy} data-testid="new-quote-submit">{busy ? "Drafting from your rate card…" : "Draft the quote"}</button>
        {err && <p className="err" data-testid="new-quote-error">{err}</p>}
      </div>
    </form>
  );
};

const LineRow = ({ ln, i, n, locked, upd, move, del }) => (
  <li className={`py-3 border-b border-rule grid grid-cols-12 gap-3 items-start ${ln.unit_price === null || ln.unit_price === "" ? "bg-vermilion/5" : ""}`} data-testid={`quote-line-${i}`}>
    <div className="col-span-12 md:col-span-5">
      <input className="field !text-base !py-1" value={ln.name} disabled={locked} onChange={(e) => upd({ name: e.target.value })} aria-label="Item" data-testid={`quote-line-${i}-name`} />
      {ln.custom && (ln.unit_price === null || ln.unit_price === "") ? <p className="mt-1 font-mono text-xs text-vermilion" data-testid={`quote-line-${i}-custom`}>Custom, set a price</p>
        : ln.description && <p className="mt-1 text-xs text-ink-2">{ln.description}</p>}
    </div>
    <div className="col-span-4 md:col-span-2"><input type="number" min="0.01" step="0.01" className="field !text-base !py-1" value={ln.qty} disabled={locked} onChange={(e) => upd({ qty: e.target.value })} aria-label="Quantity" data-testid={`quote-line-${i}-qty`} />
      {ln.unit && <p className="font-mono text-xs text-ink-2">{ln.unit}</p>}</div>
    <div className="col-span-4 md:col-span-2"><input type="number" min="0" step="0.01" placeholder="Price" className="field !text-base !py-1" value={ln.unit_price ?? ""} disabled={locked} onChange={(e) => upd({ unit_price: e.target.value === "" ? null : e.target.value })} aria-label="Unit price" data-testid={`quote-line-${i}-price`} /></div>
    <p className="col-span-4 md:col-span-2 figure text-lg text-right pt-1" data-testid={`quote-line-${i}-total`}>{ln.total === null || ln.total === undefined ? "" : cur(ln.total)}</p>
    {!locked && (
      <div className="col-span-12 md:col-span-1 flex md:flex-col gap-2 justify-end md:items-end">
        <button type="button" disabled={i === 0} onClick={() => move(-1)} aria-label="Move up" data-testid={`quote-line-${i}-up`}><ArrowUp size={15} /></button>
        <button type="button" disabled={i === n - 1} onClick={() => move(1)} aria-label="Move down" data-testid={`quote-line-${i}-down`}><ArrowDown size={15} /></button>
        <button type="button" onClick={del} aria-label="Remove line" className="text-vermilion" data-testid={`quote-line-${i}-remove`}><X size={15} /></button>
      </div>
    )}
  </li>
);

const Editor = ({ q0, rates, onChange, onClose }) => {
  const [q, setQ] = useState(q0);
  const [saving, setSaving] = useState(false);
  const [busy, setBusy] = useState(false);
  const timer = useRef(null);
  const locked = q.status !== "Draft";
  useEffect(() => setQ(q0), [q0]);
  const persist = useCallback(async (next) => {
    setSaving(true);
    try {
      const body = { customer: next.customer, job: next.job, tax_rate: Number(next.tax_rate) || 0, valid_until: next.valid_until, terms: next.terms, message: next.message || "", reminders_on: next.reminders_on,
        lines: next.lines.map(({ total, ...l }) => ({ ...l, qty: Number(l.qty) || 1, unit_price: l.unit_price === null || l.unit_price === "" ? null : Number(l.unit_price) })) };
      const { data } = await http.put(`/portal/quotes/${next.id}`, body);
      setQ((cur0) => ({ ...cur0, ...data, lines: data.lines })); onChange(data);
    } catch (e) { toast(errText(e)); } finally { setSaving(false); }
  }, [onChange]);
  const change = (patch) => {
    const next = { ...q, ...patch };
    setQ(next);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => persist(next), 600);
  };
  const lines = q.lines;
  const setLine = (i, p) => change({ lines: lines.map((l, j) => (j === i ? { ...l, ...p, total: null } : l)) });
  const move = (i, d) => { const ls = [...lines]; [ls[i], ls[i + d]] = [ls[i + d], ls[i]]; change({ lines: ls }); };
  const addRate = (id) => { const r = rates.find((x) => x.id === id); if (r) change({ lines: [...lines, { id: newId(), rate_id: r.id, name: r.name, description: r.description, unit: r.unit, qty: 1, unit_price: r.unit_price, custom: false }] }); };
  const addCustom = () => change({ lines: [...lines, { id: newId(), rate_id: null, name: "Custom work", description: "Custom, set a price", unit: "", qty: 1, unit_price: null, custom: true }] });
  const send = async () => {
    clearTimeout(timer.current);
    setBusy(true);
    try { await persist(q); const { data } = await http.post(`/portal/quotes/${q.id}/send`); setQ(data); onChange(data); toast(`Quote ${data.number} sent to ${data.customer.email}.`); }
    catch (e) { toast(errText(e, SEND_FAIL)); } finally { setBusy(false); }
  };
  const del = async () => { await http.delete(`/portal/quotes/${q.id}`); onChange(null, q.id); onClose(); };
  const unpriced = lines.some((l) => l.unit_price === null || l.unit_price === "");
  return (
    <Block n="02" title={`Quote ${q.number}`} testid="quote-editor"
      right={<div className="flex items-center gap-3"><Pill status={q.status} testid="quote-editor-status" /><span className="font-mono text-xs text-ink-2" data-testid="quote-editor-saving">{saving ? "Saving…" : locked ? "" : "Saved"}</span>
        <button onClick={onClose} className="text-sm underline underline-offset-4" data-testid="quote-editor-close">Close</button></div>}>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-x-8 gap-y-4">
        {["name", "email", "phone"].map((k) => (
          <div key={k}><label className="label" htmlFor={`qe-${k}`}>Customer {k}</label>
            <input id={`qe-${k}`} className="field !text-base" disabled={locked} value={q.customer[k] || ""} onChange={(e) => change({ customer: { ...q.customer, [k]: e.target.value } })} data-testid={`quote-customer-${k}`} /></div>
        ))}
      </div>
      {q.job && <p className="mt-5 text-sm text-ink-2 max-w-3xl" data-testid="quote-job"><span className="kicker mr-2">Job</span>{q.job}</p>}
      <div className="mt-6 hidden md:grid grid-cols-12 gap-3 kicker pb-2 border-b border-ink"><span className="col-span-5">Item</span><span className="col-span-2">Qty</span><span className="col-span-2">Unit price</span><span className="col-span-2 text-right">Amount</span></div>
      <ul data-testid="quote-lines">{lines.map((ln, i) => <LineRow key={ln.id} ln={ln} i={i} n={lines.length} locked={locked} upd={(p) => setLine(i, p)} move={(d) => move(i, d)} del={() => change({ lines: lines.filter((_, j) => j !== i) })} />)}</ul>
      {!locked && (
        <div className="mt-4 flex flex-wrap gap-3 items-center">
          <select className="field !w-auto !text-base" value="" onChange={(e) => addRate(e.target.value)} data-testid="quote-add-rate"><option value="">Add from rate card…</option>{rates.map((r) => <option key={r.id} value={r.id}>{r.name} ({cur(r.unit_price)} / {r.unit})</option>)}</select>
          <button type="button" onClick={addCustom} className="btn-line !py-2" data-testid="quote-add-custom"><Plus size={14} /> Custom line</button>
        </div>
      )}
      <div className="mt-8 grid grid-cols-1 md:grid-cols-2 gap-8">
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div><label className="label" htmlFor="qe-tax">Tax rate (%)</label><input id="qe-tax" type="number" step="0.01" min="0" max="50" disabled={locked} className="field !text-base" value={q.tax_rate} onChange={(e) => change({ tax_rate: e.target.value })} data-testid="quote-tax-rate" /></div>
            <div><label className="label" htmlFor="qe-valid">Valid until</label><input id="qe-valid" type="date" disabled={locked} className="field !text-base" value={q.valid_until} onChange={(e) => change({ valid_until: e.target.value })} data-testid="quote-valid-until" /></div>
          </div>
          <div><label className="label" htmlFor="qe-message">Message to the customer</label><textarea id="qe-message" rows={3} disabled={locked} className="field !text-base" value={q.message || ""} onChange={(e) => change({ message: e.target.value })} placeholder="A short note sent with the quote, in your brand voice." data-testid="quote-message" /></div>
          <div><label className="label" htmlFor="qe-terms">Terms</label><textarea id="qe-terms" rows={3} disabled={locked} className="field !text-base" value={q.terms} onChange={(e) => change({ terms: e.target.value })} data-testid="quote-terms" /></div>
          <label className="flex items-center gap-3 text-sm"><input type="checkbox" checked={q.reminders_on} onChange={(e) => change({ reminders_on: e.target.checked })} data-testid="quote-reminders-toggle" disabled={["Accepted", "Declined", "Expired"].includes(q.status)} />
            Send the customer a reminder 3 and 7 days after sending{q.reminders_sent?.length ? ` (sent: day ${q.reminders_sent.join(", day ")})` : ""}</label>
        </div>
        <dl className="border-t border-ink self-start" data-testid="quote-totals">
          <div className="flex justify-between py-2 border-b border-rule"><dt>Subtotal</dt><dd className="figure" data-testid="quote-subtotal">{cur(q.subtotal, q.currency)}</dd></div>
          <div className="flex justify-between py-2 border-b border-rule"><dt>Tax ({Number(q.tax_rate) || 0}%)</dt><dd className="figure" data-testid="quote-tax">{cur(q.tax, q.currency)}</dd></div>
          <div className="flex justify-between py-3"><dt className="display text-2xl">Total</dt><dd className="figure text-3xl" data-testid="quote-total">{cur(q.total, q.currency)}</dd></div>
          {unpriced && <p className="text-sm text-vermilion" data-testid="quote-unpriced-note">Set a price for every line before sending.</p>}
        </dl>
      </div>
      <div className="mt-8 flex flex-wrap gap-3 items-center">
        {!locked && <button onClick={send} disabled={busy || unpriced || !lines.length} className="btn-accent" data-testid="quote-send">{busy ? "Sending…" : "Send to customer"}</button>}
        <button onClick={() => openPdf(`/portal/quotes/${q.id}/pdf`, `${q.number}.pdf`).catch((e) => toast(errText(e)))} className="btn-line" data-testid="quote-pdf"><FileDown size={15} /> PDF</button>
        {q.public_url && <button onClick={() => { navigator.clipboard?.writeText(q.public_url); toast("Link copied."); }} className="btn-line" data-testid="quote-copy-link"><Copy size={15} /> Copy customer link</button>}
        {!locked && <button onClick={del} className="text-sm underline underline-offset-4 text-vermilion" data-testid="quote-delete">Delete draft</button>}
      </div>
      {(q.sent_at || q.accepted || q.declined) && (
        <ul className="mt-6 font-mono text-xs text-ink-2 space-y-1" data-testid="quote-timeline">
          {q.sent_at && <li>Sent {fmtDate(q.sent_at)}</li>}
          {q.viewed_at && <li>Viewed {fmtDate(q.viewed_at)}</li>}
          {q.accepted && <li data-testid="quote-accepted-info">Accepted by {q.accepted.name} on {fmtDate(q.accepted.at)} (IP {q.accepted.ip})</li>}
          {q.declined && <li data-testid="quote-declined-info">Declined {fmtDate(q.declined.at)}{q.declined.reason ? `: ${q.declined.reason}` : ""}</li>}
        </ul>
      )}
    </Block>
  );
};

const Updates = () => {
  const [n, setN] = useState([]);
  useEffect(() => { http.get("/portal/notifications").then(({ data }) => setN(data.filter((x) => !x.read))); }, []);
  if (!n.length) return null;
  const read = async () => { await http.post("/portal/notifications/read"); setN([]); };
  return (
    <div className="mt-8 border border-ink bg-sheet p-5" data-testid="quote-updates">
      <div className="flex justify-between items-center"><p className="kicker">New updates</p><button onClick={read} className="text-sm underline underline-offset-4" data-testid="quote-updates-read">Mark as read</button></div>
      <ul className="mt-2">{n.map((x) => <li key={x.id} className="py-1.5" data-testid={`quote-update-${x.id}`}>{x.text} <span className="font-mono text-xs text-ink-2">{fmtDate(x.created_at)}</span></li>)}</ul>
    </div>
  );
};

function QuotesInner() {
  const [params, setParams] = useSearchParams();
  const [quotes, setQuotes] = useState(null);
  const [rates, setRates] = useState([]);
  const open = params.get("open");
  const loadRates = () => http.get("/portal/quotes/rates").then(({ data }) => setRates(data));
  useEffect(() => { http.get("/portal/quotes").then(({ data }) => setQuotes(data)); loadRates(); }, []);
  const onChange = useCallback((q, removed) => setQuotes((qs) => (removed ? qs.filter((x) => x.id !== removed) : qs.map((x) => (x.id === q.id ? q : x)))), []);
  const sel = quotes?.find((x) => x.id === open);
  return (
    <div data-testid="quotes-page">
      <TrialMeters only={["quote-generator"]} testid="quotes-trial-meters" />
      <Updates />
      {sel ? <Editor q0={sel} rates={rates} onChange={onChange} onClose={() => setParams({})} /> : (
        <Block n="01" title="New quote" testid="new-quote">
          <NewQuote onCreated={(q) => { setQuotes((qs) => [q, ...(qs || [])]); setParams({ open: q.id }); }} />
        </Block>
      )}
      <Block n={sel ? "04" : "02"} title="Quotes" testid="quote-list">
        {!quotes ? <p className="kicker">Loading…</p> : !quotes.length ? <Empty testid="quote-list-empty">No quotes yet.</Empty> : (
          <ul className="border-t border-ink">
            {quotes.map((q) => (
              <li key={q.id} className="border-b border-rule">
                <button onClick={() => setParams({ open: q.id })} className="w-full py-3 grid grid-cols-12 gap-3 items-center text-left hover:bg-sheet" data-testid={`quote-row-${q.number}`}>
                  <span className="col-span-3 sm:col-span-2 font-mono text-sm">{q.number}</span>
                  <span className="col-span-9 sm:col-span-4">{q.customer.name}</span>
                  <span className="col-span-6 sm:col-span-2 font-mono text-xs text-ink-2">{fmtDate(q.created_at)}</span>
                  <span className="col-span-3 sm:col-span-2 figure text-right">{q.missing_prices ? "" : cur(q.total, q.currency)}</span>
                  <span className="col-span-3 sm:col-span-2 text-right"><Pill status={q.status} testid={`quote-row-${q.number}-status`} /></span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </Block>
      <Rates rates={rates} reload={loadRates} />
    </div>
  );
}

export function PortalQuotes() {
  return <ToolGate slug="quote-generator"><QuotesInner /></ToolGate>;
}
