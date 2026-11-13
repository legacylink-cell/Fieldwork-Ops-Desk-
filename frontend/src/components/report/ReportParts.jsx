import { useState } from "react";
import { money, num } from "@/lib/api";

export const BigFigures = ({ r }) => (
  <div className="grid grid-cols-1 sm:grid-cols-3 border-y border-ink" data-testid="report-figures">
    {[
      ["Hours back per week", num(r.totals.hours_week, 2), "report-total-hours-week"],
      ["Saved per year", money(r.totals.annual_usd), "report-total-annual"],
      ["Hours back per year", num(r.totals.hours_year, 0), "report-total-hours-year"],
    ].map(([l, v, id], i) => (
      <div key={id} className={`py-8 ${i ? "sm:pl-8 sm:border-l border-t sm:border-t-0 border-rule" : ""}`}>
        <p className="kicker">{l} <span className="text-vermilion">· estimate</span></p>
        <p className="figure text-5xl sm:text-5xl lg:text-7xl mt-3" data-testid={id}>{v}</p>
      </div>
    ))}
  </div>
);

export const OpportunityList = ({ opps }) => (
  <ol className="border-t border-ink" data-testid="report-opportunities">
    {opps.map((o) => (
      <li key={o.task_key} className="grid grid-cols-1 md:grid-cols-12 gap-4 md:gap-8 py-10 border-b border-rule" data-testid={`report-opportunity-${o.task_key}`}>
        <p className="md:col-span-1 figure text-4xl text-vermilion leading-none">{String(o.rank).padStart(2, "0")}</p>
        <div className="md:col-span-7">
          <p className="kicker">{o.label}</p>
          <h3 className="display text-3xl sm:text-4xl mt-2 font-medium">{o.title}</h3>
          <p className="mt-4 leading-relaxed">{o.rationale}</p>
          <p className="mt-3 leading-relaxed text-ink-2"><span className="font-semibold text-ink">How we'd do it. </span>{o.approach}</p>
        </div>
        <div className="md:col-span-4 md:pl-6 md:border-l border-rule">
          <p className="kicker">Estimate</p>
          <p className="figure text-4xl mt-2" data-testid={`report-opportunity-${o.task_key}-hours`}>{num(o.hours_week, 2)} <span className="text-base">h/wk</span></p>
          <p className="figure text-2xl mt-1" data-testid={`report-opportunity-${o.task_key}-annual`}>{money(o.annual_usd)}<span className="text-base">/yr</span></p>
          <p className="mt-4 font-mono text-[12px] leading-relaxed text-ink-2 break-words" data-testid={`report-opportunity-${o.task_key}-math`}>{o.math}</p>
        </div>
      </li>
    ))}
  </ol>
);

export const MathTable = ({ r }) => (
  <div className="overflow-x-auto border border-ink bg-sheet" data-testid="report-math-table">
    <table className="w-full min-w-[640px] text-sm">
      <thead>
        <tr className="border-b border-ink text-left font-mono text-[11px] uppercase tracking-[0.12em] text-ink-2">
          {["Task", "Per wk", "Min each", "Auto %", "Min saved/wk", "h/wk", "$/yr"].map((h, i) => <th key={h} className={`p-3 font-medium ${i ? "text-right" : ""}`}>{h}</th>)}
        </tr>
      </thead>
      <tbody className="font-mono tabular-nums">
        {r.opportunities.map((o) => (
          <tr key={o.task_key} className="border-b border-rule" data-testid={`report-math-row-${o.task_key}`}>
            <td className="p-3 font-sans">{o.label}</td>
            <td className="p-3 text-right">{o.volume}</td>
            <td className="p-3 text-right">{num(o.minutes, 2)}</td>
            <td className="p-3 text-right">{Math.round(o.automation_pct * 100)}%</td>
            <td className="p-3 text-right">{num(o.minutes_saved_week, 2)}</td>
            <td className="p-3 text-right">{num(o.hours_week, 2)}</td>
            <td className="p-3 text-right">{money(o.annual_usd)}</td>
          </tr>
        ))}
        <tr className="bg-ink text-paper font-semibold">
          <td className="p-3 font-sans">Total (estimate)</td>
          <td colSpan={4} className="p-3 text-right text-paper/60 font-normal">at ${num(r.hourly_cost, 2)}/h</td>
          <td className="p-3 text-right" data-testid="report-math-total-hours">{num(r.totals.hours_week, 2)}</td>
          <td className="p-3 text-right" data-testid="report-math-total-annual">{money(r.totals.annual_usd)}</td>
        </tr>
      </tbody>
    </table>
  </div>
);

export const Roadmap = ({ rm }) => (
  <div className="grid grid-cols-1 md:grid-cols-3 border-t border-ink" data-testid="report-roadmap">
    {[["day_30", "First 30 days"], ["day_60", "Days 31-60"], ["day_90", "Days 61-90"]].map(([k, l], i) => (
      <div key={k} className={`pt-6 pb-8 ${i ? "md:pl-8 md:border-l border-rule" : "md:pr-8"} border-b md:border-b-0 border-rule`} data-testid={`report-roadmap-${k}`}>
        <p className="figure text-5xl text-vermilion">{k.split("_")[1]}</p>
        <p className="kicker mt-2">{l}</p>
        <ol className="mt-5 space-y-5">
          {rm[k].map((it, j) => (
            <li key={j}>
              <p className="font-semibold">{it.title}</p>
              <p className="mt-1 text-sm leading-relaxed text-ink-2">{it.detail}</p>
            </li>
          ))}
        </ol>
      </div>
    ))}
  </div>
);

const cents = (n) => `$${Number(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const signed = (n) => (n < 0 ? `-${money(-n)}` : money(n));

const ModeToggle = ({ mode, setMode, dfy }) => (
  <div className="mb-6 inline-flex border border-ink text-sm" role="radiogroup" aria-label="Who sets it up?" data-testid="report-cost-toggle">
    {[["self", "I set it up (free)"], ["dfy", `Fieldwork sets it up (${money(dfy)})`]].map(([v, l]) => (
      <button key={v} type="button" role="radio" aria-checked={mode === v} onClick={() => setMode(v)}
        className={`px-3 sm:px-4 py-2 transition-colors ${mode === v ? "bg-ink text-paper" : "hover:bg-sheet"}`} data-testid={`report-cost-mode-${v}`}>{l}</button>
    ))}
  </div>
);

export const CostSection = ({ c }) => {
  const [mode, setMode] = useState("self");
  const s = c[mode];
  const dfy = mode === "dfy";
  return (
    <div data-testid="report-costs">
      <ModeToggle mode={mode} setMode={setMode} dfy={c.dfy_setup} />
      <div className="overflow-x-auto border border-ink bg-sheet">
        <table className="w-full min-w-[520px] text-sm">
          <thead>
            <tr className="border-b border-ink text-left font-mono text-[11px] uppercase tracking-[0.12em] text-ink-2">
              {["Tool", dfy ? "Done-for-you setup" : "Setup", "Monthly", "Saves a year"].map((h, i) => <th key={h} className={`p-3 font-medium ${i ? "text-right" : ""}`}>{h}</th>)}
            </tr>
          </thead>
          <tbody className="font-mono tabular-nums">
            {c.tools.map((t) => (
              <tr key={t.slug} className="border-b border-rule" data-testid={`report-cost-row-${t.slug}`}>
                <td className="p-3 font-sans">{t.name}</td>
                <td className="p-3 text-right">{dfy ? money(t.setup) : "Free"}</td>
                <td className="p-3 text-right">{money(t.monthly)}</td>
                <td className="p-3 text-right">{money(t.annual_usd)}</td>
              </tr>
            ))}
            <tr className="bg-ink text-paper font-semibold">
              <td className="p-3 font-sans">Total (estimate)</td>
              <td className="p-3 text-right" data-testid="report-cost-setup">{dfy ? money(s.setup) : "Free"}</td>
              <td className="p-3 text-right" data-testid="report-cost-monthly">{cents(c.monthly)}</td>
              <td className="p-3 text-right">{money(c.annual_savings)}</td>
            </tr>
          </tbody>
        </table>
      </div>
      {c.discounted && <p className="mt-3 font-mono text-[12px] text-ink-2" data-testid="report-cost-discount">Monthly total includes {c.percent}% off for {c.bundle_min} or more tools: {cents(c.full_monthly)} becomes {cents(c.monthly)}. Done-for-you setup is never discounted.</p>}
      <div className="mt-8 grid grid-cols-1 sm:grid-cols-3 border-y border-ink">
        <div className="py-6"><p className="kicker">Paid at checkout <span className="text-vermilion">· estimate</span></p><p className="figure text-4xl mt-2" data-testid="report-cost-first-charge">{cents(s.first_charge)}</p><p className="text-sm text-ink-2 mt-1">{dfy ? "Done-for-you setup plus the first month" : "The first month. Self-setup is free"}</p></div>
        <div className="py-6 sm:pl-8 sm:border-l border-t sm:border-t-0 border-rule"><p className="kicker">Pays for itself <span className="text-vermilion">· estimate</span></p>
          <p className="figure text-4xl mt-2" data-testid="report-cost-payback">{s.payback_weeks ? `${s.payback_weeks} ${s.payback_weeks === 1 ? "week" : "weeks"}` : "Not in 12 months"}</p>
          <p className="text-sm text-ink-2 mt-1">{s.payback_weeks ? (dfy ? "Counting setup and the first month up front" : "Counting the first month up front") : "At these numbers the savings don't cover the cost in the first year"}</p></div>
        <div className="py-6 sm:pl-8 sm:border-l border-t sm:border-t-0 border-rule"><p className="kicker">Net, first year <span className="text-vermilion">· estimate</span></p><p className={`figure text-4xl mt-2 ${s.net_first_year < 0 ? "text-vermilion" : ""}`} data-testid="report-cost-net">{signed(s.net_first_year)}</p><p className="text-sm text-ink-2 mt-1">{dfy ? "Savings minus setup and 12 months" : "Savings minus 12 months of fees"}</p></div>
      </div>
      {!s.payback_weeks && <p className="mt-4 border-l-2 border-vermilion pl-4 text-ink" data-testid="report-cost-no-payback">Honestly, at these numbers this plan doesn't pay for itself within 12 months. Starting with the top tool only, or checking the weekly volumes, is a better first step.</p>}
    </div>
  );
};
