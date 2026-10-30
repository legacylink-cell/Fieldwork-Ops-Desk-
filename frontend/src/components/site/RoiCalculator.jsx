import { useEffect, useMemo, useState } from "react";
import { computeRoi, roiSentence, roiQuery, parseRoiParams, RANGES, SETUP_COST, PLAN_MONTHLY } from "@/lib/roi";
import { money, num } from "@/lib/api";
import { RoiShare } from "@/components/site/RoiShare";

const SLIDERS = [
  { key: "team", label: "People on the team", ...RANGES.team, fmt: (v) => `${v} ${v === 1 ? "person" : "people"}` },
  { key: "rate", label: "Hourly cost of a team member ($)", ...RANGES.rate, fmt: (v) => `$${v}/h`, say: (v) => `${v} dollars an hour` },
  { key: "volume", label: "Repetitive tasks per person, per week", ...RANGES.volume, fmt: (v) => `${v} ${v === 1 ? "task" : "tasks"}` },
  { key: "minutes", label: "Minutes each task takes by hand", ...RANGES.minutes, fmt: (v) => `${v} min`, say: (v) => `${v} minute${v === 1 ? "" : "s"}` },
  { key: "pct", label: "How much automation takes over", hint: "Most clients start around 40 to 60%.", ...RANGES.pct, fmt: (v) => `${v}%`, say: (v) => `${v} percent` },
];

const Slider = ({ s, value, onChange }) => {
  const fill = ((value - s.min) / (s.max - s.min)) * 100;
  return (
    <div className="py-4 border-b border-rule">
      <div className="flex items-baseline justify-between gap-4">
        <label htmlFor={`roi-${s.key}`} className="text-sm sm:text-[15px] font-medium">{s.label}</label>
        <span className="figure text-base sm:text-lg shrink-0" data-testid={`roi-value-${s.key}`}>{s.fmt(value)}</span>
      </div>
      {s.hint && <p id={`roi-${s.key}-hint`} className="mt-1 text-[13px] text-ink-2" data-testid={`roi-hint-${s.key}`}>{s.hint}</p>}
      <div className="range-wrap mt-2">
        <div className="range-track" />
        <div className="range-fill" style={{ width: `${fill}%` }} />
        <input id={`roi-${s.key}`} type="range" className="range" min={s.min} max={s.max} step={s.step} value={value}
          aria-valuetext={(s.say || s.fmt)(value)} aria-describedby={s.hint ? `roi-${s.key}-hint` : undefined}
          onChange={(e) => onChange(s.key, Number(e.target.value))} data-testid={`roi-slider-${s.key}`} />
      </div>
    </div>
  );
};

const Output = ({ label, value, testid, big }) => (
  <div className="py-5 border-b border-paper/20 last:border-0">
    <p className="kicker !text-paper/60">{label}</p>
    <p className={`figure mt-2 ${big ? "text-5xl sm:text-6xl" : "text-3xl sm:text-4xl"}`} data-testid={testid}>{value}</p>
  </div>
);

export const RoiCalculator = ({ testid = "roi-calculator", syncUrl = false }) => {
  const [v, setV] = useState(() => parseRoiParams(window.location.search));
  const r = useMemo(() => computeRoi(v), [v]);
  const set = (k, val) => setV((p) => ({ ...p, [k]: val }));
  const query = roiQuery(v);
  useEffect(() => {
    if (syncUrl) window.history.replaceState(window.history.state, "", `${window.location.pathname}?${query}`);
  }, [syncUrl, query]);
  const sentence = roiSentence(v, r);
  const link = `${window.location.origin}/roi-calculator?${query}`;
  const auditHref = `/audit?${new URLSearchParams({ from: "calculator", team_size: v.team, hourly_cost: v.rate, tasks: v.volume })}`;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 border border-ink" data-testid={testid}>
      <div className="lg:col-span-7 p-5 sm:p-8 bg-sheet">
        <p className="kicker-accent">Inputs: drag to change</p>
        <div className="mt-2">{SLIDERS.map((s) => <Slider key={s.key} s={s} value={v[s.key]} onChange={set} />)}</div>
        <p className="mt-6 text-[15px] sm:text-base leading-relaxed" data-testid="roi-summary">{sentence}</p>
        <p className="mt-3 font-mono text-[12px] leading-relaxed text-ink-2" data-testid="roi-formula">
          {v.team} × {v.volume} × {v.minutes} min × {v.pct}% ÷ 60 = {num(r.hoursWeek, 2)} h/wk · × 52 × ${v.rate} = {money(r.annual)}/yr
        </p>
        <RoiShare sentence={sentence} link={link} auditHref={auditHref} />
      </div>
      <div className="lg:col-span-5 p-5 sm:p-8 bg-ink text-paper flex flex-col">
        <p className="kicker !text-vermilion-bright">Estimate</p>
        <Output big label="Hours back per week" value={num(r.hoursWeek, 1)} testid="roi-hours-week" />
        <Output label="Saved per year" value={money(r.annual)} testid="roi-annual" />
        <Output label="Payback" value={r.payback === null ? "Not yet" : `${num(r.payback, 1)} mo`} testid="roi-payback" />
        <p className="mt-auto pt-6 text-[13px] leading-relaxed text-paper/60" data-testid="roi-assumption">
          Payback assumes a typical build of {money(SETUP_COST)} one-time plus ${PLAN_MONTHLY}/mo in running costs, paid from monthly savings. Your audit gives a tighter number.
        </p>
      </div>
    </div>
  );
};
