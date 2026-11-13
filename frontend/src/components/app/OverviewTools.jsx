import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, AlertTriangle } from "lucide-react";
import { Pill } from "@/components/app/Ui";

const LABEL = { chats: "Chat", drafts: "Email draft", review_replies: "Review reply", followup_emails: "Follow-up email", quotes_sent: "Quote sent",
  invoice_reminders: "Invoice reminder", onboarding_sent: "Onboarding pack sent", appt_reminders: "Appointment reminder", crm_records: "CRM record", triage_emails: "Support email sorted" };

const plural = (k, w) => `${k} ${w}${k === 1 ? "" : "s"}`;

export const OverviewSummary = ({ o }) => (
  <div className="mt-8 border-y border-ink py-6" data-testid="overview-summary">
    <p className="display text-2xl sm:text-3xl font-medium" data-testid="overview-summary-line">
      {plural(o.tools.length, "tool")} on. {o.running} running{o.needs_setup ? `, ${o.needs_setup} ${o.needs_setup === 1 ? "needs" : "need"} setup` : ""}.
      {o.alerts.length ? <span className="text-vermilion"> {plural(o.alerts.length, "thing")} to check.</span> : " Nothing needs you right now."}
    </p>
    {o.alerts.length > 0 && (
      <ul className="mt-4 space-y-2" data-testid="overview-alerts">
        {o.alerts.map((a) => (
          <li key={a.key} data-testid={`overview-alert-${a.key}`}>
            <Link to={a.path} className="group flex items-start gap-3 border-l-2 border-vermilion pl-3 py-1 text-sm sm:text-base hover:text-vermilion transition-colors" data-testid={`overview-alert-${a.key}-link`}>
              <AlertTriangle className="w-4 h-4 mt-1 shrink-0 text-vermilion" aria-hidden />
              <span className="flex-1">{a.text}</span>
              <ArrowUpRight className="w-4 h-4 mt-1 shrink-0 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" aria-hidden />
            </Link>
          </li>
        ))}
      </ul>
    )}
  </div>
);

export const SavingsEstimate = ({ s }) => {
  const [open, setOpen] = useState(false);
  const rows = Object.entries(s.minutes_per_action);
  return (
    <div className="py-6 border-b border-rule" data-testid="overview-savings">
      <p className="kicker">Estimated time saved, last {s.window_days} days</p>
      <p className="figure text-5xl sm:text-6xl mt-2" data-testid="overview-savings-hours">{s.hours}<span className="text-xl ml-2">hours</span></p>
      <p className="mt-1 text-sm text-ink-2" data-testid="overview-savings-sub">
        Estimate from {plural(s.actions, "action")} your tools handled.{" "}
        <button type="button" onClick={() => setOpen(!open)} className="underline underline-offset-4" aria-expanded={open} data-testid="overview-savings-method-toggle">
          {open ? "Hide how we estimate" : "How we estimate"}
        </button>
      </p>
      {open && (
        <div className="mt-4 max-w-xl text-sm" data-testid="overview-savings-method">
          <p className="text-ink-2">Method: each action your tools completed in the last {s.window_days} days, times a fixed number of minutes it would take by hand. It is an estimate, not a measurement. The same minutes are used in your Weekly Ops Report.</p>
          <ul className="mt-3 border-t border-rule">
            {rows.map(([k, m]) => <li key={k} className="flex justify-between py-1.5 border-b border-rule font-mono text-xs"><span>{LABEL[k] || k}</span><span>{m} min</span></li>)}
          </ul>
        </div>
      )}
    </div>
  );
};

const ToolCard = ({ t }) => {
  const running = t.state === "Running";
  return (
    <li className="p-5 sm:p-6 border-b border-r border-ink bg-sheet flex flex-col" data-testid={`overview-tool-${t.slug}`}>
      <div className="flex flex-wrap items-center gap-2">
        <Pill status={running ? "Live" : "Due"} label={running ? "Running" : "Needs setup"} testid={`overview-tool-${t.slug}-state`} />
        <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-3" data-testid={`overview-tool-${t.slug}-access`}>{t.access.label}</span>
      </div>
      <p className="display text-2xl font-medium mt-3">{t.name}</p>
      <p className="mt-2 font-mono text-xs text-ink-2" data-testid={`overview-tool-${t.slug}-stats`}>{t.stats.join(" · ")}</p>
      {!running && <p className="mt-3 text-sm border-l-2 border-vermilion pl-3" data-testid={`overview-tool-${t.slug}-next`}>Next step: {t.next_step}</p>}
      {t.setup_request && <p className="mt-2 font-mono text-xs" data-testid={`overview-tool-${t.slug}-setup`}>Done-for-you setup: {t.setup_request}</p>}
      <div className="mt-auto pt-5">
        <Link to={running ? t.path : t.setup_path || t.path} className={running ? "btn-line !py-2" : "btn-ink !py-2"} data-testid={`overview-tool-${t.slug}-link`}>
          {running ? "Open" : "Finish setup"}
        </Link>
      </div>
    </li>
  );
};

export const ToolCards = ({ tools }) => (
  <ul className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 border-t border-l border-ink" data-testid="overview-tools-grid">
    {tools.map((t) => <ToolCard key={t.slug} t={t} />)}
  </ul>
);

export const MoreTools = ({ others }) => (
  <div className="mt-10 flex flex-wrap items-baseline gap-x-4 gap-y-2 text-sm" data-testid="overview-more-tools">
    <span className="kicker">More tools</span>
    {others.length ? others.map((t) => (
      <Link key={t.slug} to={`/portal/automations#${t.slug}`} className="link-u" data-testid={`overview-more-${t.slug}`}>{t.name}</Link>
    )) : <span className="text-ink-2">You have every tool we offer.</span>}
    <Link to="/portal/automations" className="link-u text-vermilion" data-testid="overview-more-menu-link">See the menu</Link>
  </div>
);

const PlanItem = ({ it, i }) => (
  <li className="p-5 sm:p-6 border-b border-r border-ink bg-sheet flex flex-col" data-testid={`overview-plan-${it.slug}`}>
    <p className="figure text-3xl text-vermilion leading-none">{String(i + 1).padStart(2, "0")}</p>
    <p className="display text-2xl font-medium mt-3">{it.name}</p>
    <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.14em] text-ink-3" data-testid={`overview-plan-${it.slug}-state`}>{it.state}</p>
    {it.annual_usd > 0 && <p className="mt-2 font-mono text-xs text-ink-2" data-testid={`overview-plan-${it.slug}-savings`}>About ${Math.round(it.annual_usd).toLocaleString("en-US")} a year from your audit (estimate)</p>}
    <p className="mt-3 text-sm border-l-2 border-vermilion pl-3" data-testid={`overview-plan-${it.slug}-next`}>Next step: {it.next_step}</p>
    {it.setup_request && <p className="mt-2 font-mono text-xs" data-testid={`overview-plan-${it.slug}-setup`}>Done-for-you setup: {it.setup_request}</p>}
    <div className="mt-auto pt-5">
      <Link to={it.path} className={it.state === "Running" ? "btn-line !py-2" : "btn-ink !py-2"} data-testid={`overview-plan-${it.slug}-link`}>
        {it.state === "Running" ? "Open" : it.has_access ? "Finish setup" : "See this tool"}
      </Link>
    </div>
  </li>
);

export const PlanBlock = ({ plan }) => {
  const audit = plan.kind === "audit";
  return (
    <section className="mt-8" data-testid="overview-plan">
      <div className="flex flex-wrap items-baseline justify-between gap-3 pb-4">
        <div>
          <p className="kicker">{audit ? "From your audit" : plan.basis === "popular" ? "Popular with other owners" : "A good place to start"}</p>
          <h2 className="display text-3xl sm:text-4xl font-medium mt-1" data-testid="overview-plan-title">{audit ? "Your 30-day plan" : "Start here"}</h2>
        </div>
        {audit
          ? <Link to={plan.report_path} className="link-u text-sm" data-testid="overview-plan-report-link">See your audit report</Link>
          : <Link to={plan.audit_path} className="link-u text-sm text-vermilion" data-testid="overview-plan-audit-link">Take the free audit for a plan built on your numbers</Link>}
      </div>
      <ol className="grid grid-cols-1 md:grid-cols-3 border-t border-l border-ink">{plan.items.map((it, i) => <PlanItem key={it.slug} it={it} i={i} />)}</ol>
    </section>
  );
};
