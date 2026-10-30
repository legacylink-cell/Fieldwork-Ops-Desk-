import { useEffect, useState } from "react";
import { toast } from "sonner";
import { http, errText } from "@/lib/api";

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
    <section className="mt-10 border border-ink bg-sheet p-5 sm:p-7" data-testid="admin-stripe-status">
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
