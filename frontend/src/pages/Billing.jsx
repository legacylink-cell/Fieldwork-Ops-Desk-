import { useEffect, useState } from "react";
import { useOutletContext, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Check } from "lucide-react";
import { http, errText, num, fmtDate } from "@/lib/api";
import { Block, Pill } from "@/components/app/Ui";
import { dayLabel } from "@/components/app/FreeAccess";

export const CANCELLED = "Checkout canceled, you haven't been charged.";
const STATUS = { active: ["Live", "Active"], canceling: ["Ending", "Ends at period end"], payment_issue: ["Paused", "Payment issue"], trial: ["Trial", "Free trial"], included: ["Included", "Included"], inactive: [null, "Not active"] };

export const startCheckout = async (tool) => {
  const { data } = await http.post("/billing/checkout", { tool });
  if (data.checkout_url) window.location.href = data.checkout_url;
  return data;
};

export const GetStarted = ({ slug, testid, className = "btn-accent", label = "Get started" }) => {
  const [busy, setBusy] = useState(false);
  const go = async () => { setBusy(true); try { await startCheckout(slug); } catch (e) { toast(errText(e)); setBusy(false); } };
  return <button onClick={go} disabled={busy} className={className} data-testid={testid}>{busy ? "Opening checkout…" : label}</button>;
};

export const ToolCard = ({ t, onCancel, onResume, highlight }) => {
  const [confirm, setConfirm] = useState(false);
  const [pill, label] = STATUS[t.status] || STATUS.inactive;
  const on = t.status === "active" || t.status === "canceling" || t.status === "included";
  return (
    <article className={`p-6 sm:p-7 flex flex-col border-b border-r border-ink ${highlight ? "bg-paper" : "bg-sheet"}`} data-testid={`billing-tool-${t.slug}`}>
      <div className="flex items-center justify-between gap-3">
        <p className="display text-2xl sm:text-3xl">{t.name}</p>
        {pill && <Pill status={pill} testid={`billing-tool-${t.slug}-pill`} />}
      </div>
      <p className="mt-3 text-sm text-ink-2">{t.summary}</p>
      <ul className="mt-4 space-y-1.5 text-sm flex-1">{t.points.map((p) => <li key={p} className="flex gap-2"><Check size={15} className="text-vermilion mt-0.5 shrink-0" />{p}</li>)}</ul>
      <p className="mt-5 font-mono text-sm" data-testid={`billing-tool-${t.slug}-price`}>
        {t.your_monthly != null ? <>Your price: {t.your_effective < t.your_monthly ? <><s className="text-ink-3">${num(t.your_monthly, 2)}</s> ${num(t.your_effective, 2)}</> : `$${num(t.your_monthly, 2)}`}/month</>
          : <>${num(t.setup, 0)} setup + {t.monthly_effective < t.monthly ? <><s className="text-ink-3">${t.monthly}</s> ${num(t.monthly_effective, 2)}</> : `$${t.monthly}`}/month</>}
      </p>
      {t.price_change && <p className="mt-1 text-sm border-l-2 border-vermilion pl-3" data-testid={`billing-tool-${t.slug}-price-change`}>Your price changes to ${num(t.price_change.new, 2)} on {dayLabel(String(t.price_change.at).slice(0, 10))}.</p>}
      <p className="mt-1 font-mono text-xs uppercase tracking-[0.12em] text-ink-2" data-testid={`billing-tool-${t.slug}-status`}>
        {t.status === "included" ? (t.free_until ? `Included until ${dayLabel(t.free_until)}` : "Included, no end date") : label}{t.period_end && on && t.status !== "included" ? ` · ${t.status === "canceling" ? "until" : "renews"} ${fmtDate(new Date(t.period_end * 1000).toISOString())}` : ""}
      </p>
      {t.message && <p className="mt-3 border-l-2 border-vermilion pl-3 text-sm" data-testid={`billing-tool-${t.slug}-message`}>{t.message}</p>}
      {t.trial_note && <p className="mt-3 border-l-2 border-ink pl-3 text-sm" data-testid={`billing-tool-${t.slug}-trial-note`}>{t.trial_note}</p>}
      <a href={`/faq#tool-${t.slug}`} target="_blank" rel="noopener" className="mt-3 self-start link-u text-sm text-ink-2" data-testid={`billing-tool-${t.slug}-faq`}>How it connects</a>
      <div className="mt-5">
        {!on && t.status !== "payment_issue" && <GetStarted slug={t.slug} testid={`billing-get-started-${t.slug}`} label={t.status === "trial" ? "Buy now" : "Get started"} />}
        {t.status === "active" && t.source === "stripe" && onCancel && (
          <button onClick={() => (confirm ? onCancel(t.slug) : setConfirm(true))} className={confirm ? "btn-accent" : "btn-line"} data-testid={`billing-cancel-${t.slug}`}>
            {confirm ? "Confirm: cancel at period end" : "Cancel this tool"}
          </button>
        )}
        {t.status === "canceling" && t.source === "stripe" && onResume && (
          <button onClick={() => onResume(t.slug)} className="btn-line" data-testid={`billing-resume-${t.slug}`}>Keep this tool</button>
        )}
      </div>
    </article>
  );
};

export function PortalBilling() {
  const { reload } = useOutletContext();
  const [params, setParams] = useSearchParams();
  const [b, setB] = useState(null);
  const [note, setNote] = useState(["canceled", "cancelled"].includes(params.get("checkout")) ? CANCELLED : "");
  const sessionId = params.get("session_id");
  const focus = params.get("tool");

  useEffect(() => {
    let stop = false;
    const load = async () => {
      if (!sessionId) { const { data } = await http.get("/billing"); if (!stop) setB(data); return; }
      for (let i = 0; i < 15 && !stop; i++) {
        const { data } = await http.get(`/billing/session/${sessionId}`);
        setB(data.billing);
        const tool = data.billing.tools.find((x) => x.slug === data.tool);
        if (data.payment_status === "paid" && tool && tool.status === "active") {
          setNote(`Payment confirmed. ${tool.name} is on.`);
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

  const cancel = async (slug) => {
    try { const { data } = await http.post(`/billing/tools/${slug}/cancel`); setB(data); setNote("Canceled. The tool keeps working until the end of the period you've paid for."); reload(); }
    catch (e) { toast(errText(e)); }
  };
  const resume = async (slug) => {
    try { const { data } = await http.post(`/billing/tools/${slug}/resume`); setB(data); setNote("Done. The tool keeps renewing as normal."); reload(); }
    catch (e) { toast(errText(e)); }
  };
  const manage = async () => {
    try { const { data } = await http.post("/billing/portal", {}); window.location.href = data.url; }
    catch (e) { toast(errText(e)); }
  };

  return (
    <Block n="·" title="Tools & billing" testid="portal-billing">
      {note && <p className="mb-6 border-l-2 border-vermilion pl-4 py-1" data-testid="billing-notice">{note}</p>}
      {!b ? <p className="kicker">Checking your tools…</p> : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
            <p className="text-ink-2 max-w-2xl" data-testid="billing-discount-note">
              {b.discount_active ? `You pay for ${b.active_count} tools, so every monthly price is ${b.discount_percent}% off.` : `Pay for ${b.discount_min ?? 3} or more renewing tools and every monthly price is ${b.discount_percent}% off. You pay for ${b.active_count} right now. Trial, included and canceled tools don't count.`}
            </p>
            {b.can_manage && <button onClick={manage} className="btn-ink" data-testid="billing-manage-button">Manage billing</button>}
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 border-t border-l border-ink" data-testid="billing-tools">
            {b.tools.map((t) => <ToolCard key={t.slug} t={t} onCancel={cancel} onResume={resume} highlight={focus === t.slug} />)}
          </div>
          <p className="mt-4 text-sm text-ink-2" data-testid="billing-usage">
            Chats this month: {num(b.chats_used, 0)}{b.chats_limit ? ` / ${num(b.chats_limit, 0)}` : ""}. Follow-up emails this month: {num(b.emails_used, 0)}{b.emails_limit ? ` / ${num(b.emails_limit, 0)}` : ""}.
            One setup fee per tool, then monthly. Payments run through Stripe; we never see your card.
          </p>
        </>
      )}
    </Block>
  );
}
