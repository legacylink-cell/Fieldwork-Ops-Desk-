import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { http, errText, fmtDate } from "@/lib/api";

export const MSG_CHECK = "Check your inbox to verify your email and start your free trial.";
export const MSG_VERIFY = "Verify your email to start your free trial";
export const usageChanged = () => window.dispatchEvent(new Event("fw:usage"));

export const useTrial = () => {
  const [t, setT] = useState(null);
  const load = useCallback(() => http.get("/portal/trial").then(({ data }) => setT(data)).catch(() => {}), []);
  useEffect(() => {
    load();
    window.addEventListener("fw:usage", load);
    return () => window.removeEventListener("fw:usage", load);
  }, [load]);
  return t;
};

const ResendButton = ({ testid }) => {
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    try { const { data } = await http.post("/auth/verify/resend"); toast(data.message); } catch (e) { toast(errText(e)); } finally { setBusy(false); }
  };
  return <button onClick={go} disabled={busy} className="btn-line !py-2" data-testid={testid}>{busy ? "Sending…" : "Resend email"}</button>;
};

const Bar = ({ children, testid }) => (
  <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-3 border border-ink bg-sheet px-5 py-4" data-testid={testid}>{children}</div>
);

export const TrialBanner = () => {
  const t = useTrial();
  if (!t) return null;
  if (t.email_verified === false) return (
    <Bar testid="trial-banner-unverified"><p className="flex-1 min-w-[16rem]" data-testid="trial-banner-message">{MSG_CHECK}</p><ResendButton testid="trial-banner-resend" /></Bar>
  );
  if (t.status === "running") return (
    <Bar testid="trial-banner">
      <p className="flex-1 min-w-[16rem]"><span className="display text-2xl" data-testid="trial-banner-days">Free trial: {t.days_left} day{t.days_left === 1 ? "" : "s"} left</span>
        <span className="ml-3 font-mono text-xs text-ink-2" data-testid="trial-banner-ends">Ends {fmtDate(t.ends_at)}</span></p>
      <Link to="/pricing" className="underline underline-offset-4" data-testid="trial-banner-pricing-link">See pricing</Link>
    </Bar>
  );
  if (t.status === "expired") return (
    <Bar testid="trial-banner-expired"><p className="flex-1 min-w-[16rem]">Your free trial has ended. Everything you set up is kept, so pick a tool and carry on where you left off.</p>
      <Link to="/portal/billing" className="btn-accent !py-2" data-testid="trial-banner-billing-link">Get started</Link></Bar>
  );
  if (t.status === "used") return (
    <Bar testid="trial-banner-used"><p className="flex-1 min-w-[16rem]">This email address has already had a free trial. Pick the tools you want to get started.</p>
      <Link to="/portal/billing" className="btn-accent !py-2" data-testid="trial-banner-billing-link">Get started</Link></Bar>
  );
  return null;
};

export const VerifyGate = ({ testid = "trial-verify-gate" }) => (
  <div className="mt-10 border border-ink bg-sheet p-6 sm:p-8 max-w-2xl" data-testid={testid}>
    <h2 className="display text-3xl sm:text-4xl" data-testid={`${testid}-message`}>{MSG_VERIFY}</h2>
    <p className="mt-3 text-ink-2">We sent a link to your inbox. Open it and every tool unlocks for 14 days. No card needed.</p>
    <div className="mt-6"><ResendButton testid={`${testid}-resend`} /></div>
  </div>
);

export const Meter = ({ m }) => {
  const pct = Math.min(100, Math.round((m.used / m.cap) * 100));
  return (
    <div className="min-w-[12rem] flex-1" data-testid={`trial-meter-${m.slug}`}>
      <p className="font-mono text-xs uppercase tracking-[0.12em] text-ink-2">{m.name}</p>
      <p className="mt-1 text-sm" data-testid={`trial-meter-${m.slug}-text`}>{m.used} of {m.cap} {m.unit} used</p>
      <div className="mt-2 h-1.5 bg-rule"><div className={`h-full ${pct >= 100 ? "bg-vermilion" : "bg-ink"}`} style={{ width: `${pct}%` }} /></div>
    </div>
  );
};

export const TrialMeters = ({ only, testid = "trial-meters" }) => {
  const t = useTrial();
  const list = (t?.meters || []).filter((m) => !only || only.includes(m.slug));
  if (!list.length) return null;
  return (
    <div className="mt-6 flex flex-wrap gap-6 border-y border-rule py-4" data-testid={testid}>
      <p className="w-full kicker">Free trial allowance</p>
      {list.map((m) => <Meter key={m.slug} m={m} />)}
    </div>
  );
};

export const useUnverified = () => useTrial()?.email_verified === false;
