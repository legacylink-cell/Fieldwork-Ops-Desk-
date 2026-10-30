import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { FileDown } from "lucide-react";
import { http, API, errText, fmtDate } from "@/lib/api";
import { cur } from "@/components/app/ToolGate";

const useNoIndex = (title) => {
  useEffect(() => {
    const m = document.createElement("meta");
    m.name = "robots";
    m.content = "noindex, nofollow";
    document.head.appendChild(m);
    if (title) document.title = title;
    return () => m.remove();
  }, [title]);
};

const Header = ({ b }) => (
  <header className="flex flex-wrap items-start justify-between gap-6 pb-6 border-b-4" style={{ borderColor: b.color }} data-testid="public-quote-header">
    {b.logo_url ? <img src={b.logo_url} alt={b.name} className="max-h-16 max-w-[220px] object-contain" data-testid="public-quote-logo" />
      : <p className="text-3xl font-serif" data-testid="public-quote-business">{b.name}</p>}
    <div className="text-right text-sm text-neutral-600"><p className="font-semibold text-neutral-900">{b.name}</p>{[b.address, b.phone, b.email].filter(Boolean).map((x) => <p key={x}>{x}</p>)}</div>
  </header>
);

const Actions = ({ q, token, setQ, color }) => {
  const [name, setName] = useState("");
  const [reason, setReason] = useState("");
  const [mode, setMode] = useState("accept");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const act = async (kind) => {
    setBusy(true); setErr("");
    try { const { data } = await http.post(`/public/quotes/${token}/${kind}`, kind === "accept" ? { name } : { reason }); setQ(data); }
    catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  if (q.accepted) return <p className="mt-8 p-5 border-l-4 bg-neutral-50" style={{ borderColor: color }} data-testid="public-quote-accepted">Accepted by {q.accepted.name} on {fmtDate(q.accepted.at)}. Thank you, {q.business.name} will be in touch.</p>;
  if (q.declined) return <p className="mt-8 p-5 border-l-4 border-neutral-400 bg-neutral-50" data-testid="public-quote-declined">You declined this quote on {fmtDate(q.declined.at)}. Thanks for letting us know.</p>;
  if (q.expired_message) return <p className="mt-8 p-5 border-l-4 border-neutral-400 bg-neutral-50" data-testid="public-quote-expired">{q.expired_message}</p>;
  return (
    <section className="mt-10 border border-neutral-300 p-6" data-testid="public-quote-actions">
      <div className="flex gap-6 text-sm mb-4">
        <button onClick={() => setMode("accept")} className={mode === "accept" ? "font-semibold underline underline-offset-4" : "text-neutral-500"} data-testid="public-quote-mode-accept">Accept</button>
        <button onClick={() => setMode("decline")} className={mode === "decline" ? "font-semibold underline underline-offset-4" : "text-neutral-500"} data-testid="public-quote-mode-decline">Decline</button>
      </div>
      {mode === "accept" ? (
        <form onSubmit={(e) => { e.preventDefault(); act("accept"); }} className="flex flex-wrap gap-3 items-end">
          <div className="flex-1 min-w-[14rem]"><label htmlFor="pq-name" className="block text-xs uppercase tracking-wider text-neutral-600 mb-1">Type your full name to accept</label>
            <input id="pq-name" value={name} onChange={(e) => setName(e.target.value)} className="w-full border-b border-neutral-400 py-2 text-lg outline-none focus:border-neutral-900" data-testid="public-quote-name" /></div>
          <button disabled={busy} className="px-6 py-3 text-white font-semibold" style={{ background: color }} data-testid="public-quote-accept">{busy ? "Accepting…" : `Accept quote for ${cur(q.total, q.currency)}`}</button>
        </form>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); act("decline"); }} className="space-y-3">
          <label htmlFor="pq-reason" className="block text-xs uppercase tracking-wider text-neutral-600">Reason (optional)</label>
          <textarea id="pq-reason" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} className="w-full border border-neutral-300 p-3 outline-none focus:border-neutral-900" data-testid="public-quote-reason" />
          <button disabled={busy} className="px-6 py-3 border border-neutral-900 font-semibold" data-testid="public-quote-decline">{busy ? "Sending…" : "Decline quote"}</button>
        </form>
      )}
      {err && <p className="mt-3 text-sm text-red-700" data-testid="public-quote-error">{err}</p>}
    </section>
  );
};

export default function QuotePublic() {
  const { token } = useParams();
  const [q, setQ] = useState(null);
  const [err, setErr] = useState("");
  useNoIndex(q ? `Quote ${q.number} from ${q.business.name}` : "Quote");
  useEffect(() => { http.get(`/public/quotes/${token}`).then(({ data }) => setQ(data)).catch(() => setErr("We couldn't find this quote. Check the link in your email.")); }, [token]);
  if (err) return <main className="min-h-screen bg-white grid place-items-center p-6"><p data-testid="public-quote-missing">{err}</p></main>;
  if (!q) return <main className="min-h-screen bg-white" />;
  const b = q.business;
  return (
    <main className="min-h-screen bg-[#F4F2EE] py-8 sm:py-14 px-3 font-sans text-neutral-900" data-testid="public-quote-page">
      <article className="max-w-3xl mx-auto bg-white p-6 sm:p-12 shadow-sm">
        <Header b={b} />
        <div className="mt-8 flex flex-wrap justify-between gap-6">
          <div><h1 className="text-4xl font-serif" data-testid="public-quote-number">Quote {q.number}</h1>
            <p className="mt-2 text-sm text-neutral-600">Prepared for {q.customer_name} · Valid until {fmtDate(q.valid_until)}</p></div>
          <a href={`${API}/public/quotes/${token}/pdf`} target="_blank" rel="noopener noreferrer" className="self-start inline-flex items-center gap-2 border border-neutral-900 px-4 py-2 text-sm font-semibold" data-testid="public-quote-pdf"><FileDown size={15} /> Download PDF</a>
        </div>
        {q.job && <p className="mt-6 text-neutral-700" data-testid="public-quote-job">{q.job}</p>}
        <table className="mt-8 w-full text-left" data-testid="public-quote-lines">
          <thead><tr className="border-b-2 border-neutral-900 text-xs uppercase tracking-wider text-neutral-600"><th className="py-2">Item</th><th className="py-2 text-right">Qty</th><th className="py-2 text-right">Unit price</th><th className="py-2 text-right">Amount</th></tr></thead>
          <tbody>{q.lines.map((l) => (
            <tr key={l.id} className="border-b border-neutral-200 align-top"><td className="py-3 pr-3"><p className="font-medium">{l.name}</p>{l.description && <p className="text-sm text-neutral-500">{l.description}</p>}</td>
              <td className="py-3 text-right whitespace-nowrap">{l.qty} {l.unit}</td><td className="py-3 text-right">{cur(l.unit_price, q.currency)}</td><td className="py-3 text-right">{cur(l.total, q.currency)}</td></tr>
          ))}</tbody>
        </table>
        <dl className="mt-4 ml-auto w-full sm:w-72 text-right">
          <div className="flex justify-between py-1"><dt>Subtotal</dt><dd>{cur(q.subtotal, q.currency)}</dd></div>
          <div className="flex justify-between py-1"><dt>Tax ({q.tax_rate}%)</dt><dd>{cur(q.tax, q.currency)}</dd></div>
          <div className="flex justify-between py-2 border-t-2 border-neutral-900 text-xl font-semibold"><dt>Total</dt><dd data-testid="public-quote-total">{cur(q.total, q.currency)}</dd></div>
        </dl>
        {q.terms && <section className="mt-8"><p className="text-xs uppercase tracking-wider text-neutral-600 font-sans">Terms</p><p className="mt-1 text-sm text-neutral-700 whitespace-pre-line">{q.terms}</p></section>}
        <Actions q={q} token={token} setQ={setQ} color={b.color} />
      </article>
      <p className="mt-6 text-center text-xs text-neutral-500" data-testid="public-quote-credit">Sent with Fieldwork</p>
    </main>
  );
}
