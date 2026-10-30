import { useEffect, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { http, errText } from "@/lib/api";

export default function InvoicePaid() {
  const { token } = useParams();
  const [info, setInfo] = useState(null);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const ran = useRef(false);
  useEffect(() => {
    const m = document.createElement("meta");
    m.name = "robots"; m.content = "noindex, nofollow";
    document.head.appendChild(m);
    if (!ran.current) { ran.current = true; http.get(`/public/invoices/${token}`).then(({ data }) => setInfo(data)).catch(() => setErr("We couldn't find this invoice.")); }
    return () => m.remove();
  }, [token]);
  const claim = async () => {
    setBusy(true);
    try { const { data } = await http.post(`/public/invoices/${token}/paid`); setMsg(data.message); } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  const b = info?.business;
  return (
    <main className="relative min-h-screen bg-[#F4F2EE] grid place-items-center p-4 font-sans text-neutral-900" data-testid="invoice-paid-page">
      <article className="w-full max-w-lg bg-white p-8 border-t-4" style={{ borderColor: b?.color || "#141312" }}>
        {err ? <p data-testid="invoice-paid-error">{err}</p> : !info ? null : (
          <>
            {b.logo_url ? <img src={b.logo_url} alt={b.name} className="max-h-14 max-w-[200px] object-contain" /> : <p className="text-2xl font-serif">{b.name}</p>}
            <h1 className="mt-6 text-3xl font-serif">Invoice {info.invoice_number}</h1>
            <p className="mt-2 text-neutral-600">{info.amount}</p>
            {msg || info.status === "Payment claimed" ? <p className="mt-6 p-4 bg-neutral-50 border-l-4" style={{ borderColor: b.color }} data-testid="invoice-paid-message">{msg || `Thanks, we've already told ${b.name}. Reminders are paused while they check.`}</p>
              : info.status === "Paid" ? <p className="mt-6" data-testid="invoice-paid-done">This invoice is marked as paid. Thank you.</p>
              : <button onClick={claim} disabled={busy} className="mt-6 px-6 py-3 text-white font-semibold" style={{ background: b.color }} data-testid="invoice-paid-confirm">{busy ? "Sending…" : "I've already paid"}</button>}
          </>
        )}
      </article>
      <p className="absolute bottom-4 left-0 right-0 text-center text-xs text-neutral-500" data-testid="invoice-paid-credit">Sent with Fieldwork</p>
    </main>
  );
}
