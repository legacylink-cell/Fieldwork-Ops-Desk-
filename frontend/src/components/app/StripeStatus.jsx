import { useEffect, useState } from "react";
import { toast } from "sonner";
import { http, errText, fmtDate } from "@/lib/api";

const CheckoutCheck = ({ last }) => {
  const [r, setR] = useState(null);
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    try { const { data } = await http.post("/admin/stripe/checkout-check"); setR(data); toast(data.ok ? "Checkout works in this Stripe mode." : `Checkout fails: ${data.failed[0].step}: ${data.failed[0].detail}`); }
    catch (e) { toast(errText(e)); }
    finally { setBusy(false); }
  };
  return (
    <div className="mt-5 border-t border-rule pt-4" data-testid="admin-checkout-check">
      {last && <p className="text-sm border-l-2 border-vermilion pl-3 mb-3" data-testid="admin-last-checkout-error">
        Last failed client checkout ({last.tool}, {fmtDate(last.at)}): <span className="font-mono text-xs">{last.reason}</span></p>}
      <button onClick={run} disabled={busy} className="btn-line" data-testid="admin-checkout-check-button">{busy ? "Checking…" : "Run checkout check"}</button>
      <span className="ml-3 text-xs text-ink-3">Creates and immediately cancels a test checkout. Nothing is charged.</span>
      {r && (
        <ul className="mt-3 font-mono text-xs" data-testid="admin-checkout-check-results">
          <li className={r.ok ? "text-ink" : "text-vermilion"} data-testid="admin-checkout-check-summary">{r.mode} mode: {r.ok ? "all steps passed" : `${r.failed.length} step(s) failed`}</li>
          {r.managed_payments && <li className="text-ink-2" data-testid="admin-checkout-check-managed">{r.managed_payments}</li>}
          {(r.ok ? [] : r.failed).concat(r.ok ? r.steps.filter((x) => !x.step.startsWith("price")) : []).map((x) => (
            <li key={x.step} className="py-1 border-b border-rule break-words"><span className={x.ok ? "" : "text-vermilion"}>{x.ok ? "ok" : "failed"}</span> {x.step}{x.ok ? "" : `: ${x.detail}`}</li>
          ))}
        </ul>
      )}
    </div>
  );
};

export const StripeStatus = () => {
  const [s, setS] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { http.get("/admin/stripe/status").then((r) => setS(r.data)).catch(() => setS({ error: "Couldn't load Stripe status" })); }, []);
  const resync = async () => {
    setBusy(true);
    try { const { data } = await http.post("/admin/stripe/resync"); setS(data); toast(data.error ? (data.error.startsWith("Stripe key is missing permission") ? data.error : "Stripe setup has a problem.") : "Stripe setup is in sync."); }
    catch (e) { toast(errText(e)); }
    finally { setBusy(false); }
  };
  if (!s) return <p className="kicker mt-8">Loading Stripe status…</p>;
  const live = s.mode === "live";
  return (
    <section id="stripe" className="mt-10 border border-ink bg-sheet p-5 sm:p-7 scroll-mt-24" data-testid="admin-stripe-status">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <p className="kicker">Stripe</p>
          <span className={`font-mono text-[11px] uppercase tracking-[0.14em] px-2 py-1 ${live ? "bg-vermilion text-sheet" : "border border-ink text-ink"}`} data-testid="admin-stripe-mode-badge">
            {live ? "Live" : s.mode === "test" ? "Test" : "Not connected"}
          </span>
          {s.account && <span className="font-mono text-xs text-ink-2" data-testid="admin-stripe-account">Account {s.account}</span>}
        </div>
        <button onClick={resync} disabled={busy} className="btn-line" data-testid="admin-stripe-resync">{busy ? "Syncing…" : "Re-sync Stripe setup"}</button>
      </div>
      {s.error && <p className="err mt-4" data-testid="admin-stripe-error">{s.error}</p>}
      <CheckoutCheck last={s.last_checkout_error} />
      <ul className="mt-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-x-6 gap-y-2 font-mono text-xs" data-testid="admin-stripe-items">
        {Object.entries(s.items || {}).map(([k, v]) => (
          <li key={k} className="flex justify-between border-b border-rule py-1.5"><span className="text-ink-2">{k}</span><span className={v === "missing" ? "text-vermilion" : "text-ink"}>{v}</span></li>
        ))}
        <li className="flex justify-between border-b border-rule py-1.5"><span className="text-ink-2">webhook secret</span><span>{s.webhook_secret}</span></li>
        <li className="flex justify-between border-b border-rule py-1.5"><span className="text-ink-2">key variable</span><span>{s.key_var}</span></li>
      </ul>
    </section>
  );
};
