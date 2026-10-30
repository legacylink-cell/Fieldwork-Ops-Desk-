import { useMemo, useState } from "react";
import { computeRoi, SETUP_COST, PLAN_MONTHLY } from "@/lib/roi";
import { money, num } from "@/lib/api";

const SLIDERS = [
  { key: "team", label: "Team size", min: 1, max: 50, step: 1, fmt: (v) => `${v} ${v === 1 ? "person" : "people"}` },
  { key: "rate", label: "Hourly cost per person", min: 20, max: 200, step: 1, fmt: (v) => `$${v}/h` },
  { key: "volume", label: "Repetitive tasks per person, per week", min: 10, max: 500, step: 5, fmt: (v) => `${v} tasks` },
  { key: "minutes", label: "Minutes per task", min: 1, max: 120, step: 1, fmt: (v) => `${v} min` },
  { key: "pct", label: "Share we can automate", min: 10, max: 90, step: 5, fmt: (v) => `${v}%` },
];

const Slider = ({ s, value, onChange }) => {
  const fill = ((value - s.min) / (s.max - s.min)) * 100;
  return (
    <div className="py-4 border-b border-rule">
      <div className="flex items-baseline justify-between gap-4">
        <label htmlFor={`roi-${s.key}`} className="text-sm sm:text-[15px] font-medium">{s.label}</label>
        <span className="figure text-base sm:text-lg" data-testid={`roi-value-${s.key}`}>{s.fmt(value)}</span>
      </div>
      <div className="range-wrap mt-2">
        <div className="range-track" />
        <div className="range-fill" style={{ width: `${fill}%` }} />
        <input id={`roi-${s.key}`} type="range" className="range" min={s.min} max={s.max} step={s.step} value={value}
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

export const RoiCalculator = ({ testid = "roi-calculator" }) => {
  const [v, setV] = useState({ team: 6, rate: 38, volume: 60, minutes: 8, pct: 50 });
  const r = useMemo(() => computeRoi(v), [v]);
  const set = (k, val) => setV((p) => ({ ...p, [k]: val }));

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 border border-ink" data-testid={testid}>
      <div className="lg:col-span-7 p-5 sm:p-8 bg-sheet">
        <p className="kicker-accent">Inputs: drag to change</p>
        <div className="mt-2">{SLIDERS.map((s) => <Slider key={s.key} s={s} value={v[s.key]} onChange={set} />)}</div>
        <p className="mt-5 font-mono text-[12px] leading-relaxed text-ink-2" data-testid="roi-formula">
          {v.team} × {v.volume} × {v.minutes} min × {v.pct}% ÷ 60 = {num(r.hoursWeek, 2)} h/wk · × 52 × ${v.rate} = {money(r.annual)}/yr
        </p>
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
