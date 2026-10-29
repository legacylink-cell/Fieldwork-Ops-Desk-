import { useEffect, useState } from "react";
import { useOutletContext, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Check } from "lucide-react";
import { http, errText, num } from "@/lib/api";
import { Block, Pill, Figure } from "@/components/app/Ui";

export const CANCELLED = "Checkout cancelled — you haven't been charged";

export const startCheckout = async (plan) => {
  const { data } = await http.post("/billing/checkout", { plan, origin_url: window.location.origin });
  if (data.checkout_url) window.location.href = data.checkout_url;
  return data;
};

export const PlanButtons = ({ billing, onChanged, testidPrefix = "plan" }) => {
  const [busy, setBusy] = useState(null);
  const [confirm, setConfirm] = useState(null);
  const go = async (key) => {
    if (billing.active && confirm !== key) { setConfirm(key); return; }
    setBusy(key); setConfirm(null);
    try {
      const data = await startCheckout(key);
      if (data.changed) { onChanged?.(data.billing, `You're now on ${data.billing.plan_name}. New limits apply right away.`); setBusy(null); }
    } catch (e) { toast(errText(e)); setBusy(null); }
  };
  return (
    <div className="grid grid-cols-1 md:grid-cols-3 border border-ink divide-y md:divide-y-0 md:divide-x divide-ink" data-testid={`${testidPrefix}-buttons`}>
      {billing.plans.map((p) => {
        const current = billing.active && billing.plan === p.key;
        const label = current ? "Current plan" : confirm === p.key ? `Confirm switch to ${p.name}` : billing.active ? `Switch to ${p.name}` : `Subscribe to ${p.name}`;
        return (
          <div key={p.key} className={`p-6 flex flex-col ${current ? "bg-ink text-paper" : "bg-sheet"}`} data-testid={`${testidPrefix}-card-${p.key}`}>
            <p className="display text-3xl font-medium">{p.name}</p>
            <p className="mt-3"><span className="figure text-4xl">${num(p.price)}</span><span className="font-mono text-sm"> / month</span></p>
            <ul className="mt-5 space-y-2 text-sm flex-1">{p.features.map((f) => <li key={f} className="flex gap-2"><Check size={15} className="text-vermilion mt-0.5 shrink-0" />{f}</li>)}</ul>
            <button disabled={current || !!busy} onClick={() => go(p.key)} className={`mt-6 ${current ? "btn-line !border-paper !text-paper" : "btn-accent"}`} data-testid={`${testidPrefix}-subscribe-${p.key}`}>
              {busy === p.key ? "Opening…" : label}
            </button>
          </div>
        );
      })}
    </div>
  );
};

const statusPill = (b) => (b.plan_status ? <Pill status={b.plan_status === "Active" ? "Live" : "Paused"} testid="billing-status-pill" /> : null);

export function PortalBilling() {
  const { reload } = useOutletContext();
  const [params, setParams] = useSearchParams();
  const [b, setB] = useState(null);
  const [note, setNote] = useState(params.get("checkout") === "cancelled" ? CANCELLED : "");
  const sessionId = params.get("session_id");

  useEffect(() => {
    let stop = false;
    const load = async () => {
      if (!sessionId) { const { data } = await http.get("/billing"); if (!stop) setB(data); return; }
      for (let i = 0; i < 15 && !stop; i++) {
        const { data } = await http.get(`/billing/session/${sessionId}`);
        setB(data.billing);
        if (data.payment_status === "paid" && data.billing.active) {
          setNote(`Payment confirmed — you're on ${data.billing.plan_name}.`);
          setParams({}, { replace: true });
          reload();
          return;
        }
        await new Promise((r) => setTimeout(r, 2000));
      }
      if (!stop) setNote("We're still waiting for Stripe to confirm. Refresh in a minute.");
    };
    load().catch((e) => setNote(errText(e)));
    return () => { stop = true; };
  }, [sessionId, setParams, reload]);

  const changed = (billing, msg) => { setB(billing); setNote(msg); reload(); };

  const manage = async () => {
    try { const { data } = await http.post("/billing/portal", { origin_url: window.location.origin }); window.location.href = data.url; }
    catch (e) { toast(errText(e)); }
  };

  return (
    <Block n="—" title="Plan & billing" testid="portal-billing">
      {note && <p className="mb-6 border-l-2 border-vermilion pl-4 py-1" data-testid="billing-notice">{note}</p>}
      {!b ? <p className="kicker">Checking your plan…</p> : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-3 border-y border-ink sm:divide-x divide-rule mb-10">
            <div className="sm:pr-6"><Figure label="Plan" value={b.plan_name || "None"} testid="billing-plan-name" /></div>
            <div className="sm:px-6 border-t sm:border-t-0 border-rule py-6">
              <p className="kicker">Status</p>
              <p className="display text-4xl mt-2" data-testid="billing-plan-status">{b.plan_status === "Active" ? "Active" : b.plan_status ? "Inactive" : "No plan"}</p>
              <div className="mt-2">{statusPill(b)}</div>
            </div>
            <div className="sm:pl-6 border-t sm:border-t-0 border-rule"><Figure label="Chats this month" value={`${num(b.chats_used, 0)} / ${b.chats_limit === null ? "∞" : num(b.chats_limit, 0)}`} sub={`${b.domains_limit} domain${b.domains_limit === 1 ? "" : "s"} allowed`} testid="billing-chats" /></div>
          </div>
          {b.can_manage && <button onClick={manage} className="btn-ink mb-8" data-testid="billing-manage-button">Manage billing</button>}
          <PlanButtons billing={b} onChanged={changed} testidPrefix="billing" />
          <p className="mt-4 text-sm text-ink-2">Monthly, cancel any time from Manage billing. Payments run through Stripe; we never see your card.</p>
        </>
      )}
    </Block>
  );
}
