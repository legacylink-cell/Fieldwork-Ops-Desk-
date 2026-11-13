import { useEffect, useMemo, useState } from "react";
import { computeRoi, computePayback, roiSentence, roiQuery, parseRoiParams, parseRoiTools, RANGES, DEFAULTS } from "@/lib/roi";
import { preloaded } from "@/lib/preload";
import { http, money, num } from "@/lib/api";
import { RoiShare } from "@/components/site/RoiShare";

const SLIDERS = [
  { key: "team", label: "People on the team", ...RANGES.team, fmt: (v) => `${v} ${v === 1 ? "person" : "people"}` },
  { key: "rate", label: "Hourly cost of a team member ($)", ...RANGES.rate, fmt: (v) => `$${v}/h`, say: (v) => `${v} dollars an hour` },
  { key: "volume", label: "Repetitive tasks per person, per week", ...RANGES.volume, fmt: (v) => `${v} ${v === 1 ? "task" : "tasks"}` },
  { key: "minutes", label: "Minutes each task takes by hand", ...RANGES.minutes, fmt: (v) => `${v} min`, say: (v) => `${v} minute${v === 1 ? "" : "s"}` },
  { key: "pct", label: "How much automation takes over", hint: "A cautious starting point is 40 to 60%.", ...RANGES.pct, fmt: (v) => `${v}%`, say: (v) => `${v} percent` },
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

const Output = ({ label, value, testid, big, small }) => (
  <div className="py-5 border-b border-paper/20 last:border-0">
    <p className="kicker !text-paper/60">{label}</p>
    <p className={`mt-2 ${small ? "text-lg leading-snug" : `figure ${big ? "text-5xl sm:text-6xl" : "text-3xl sm:text-4xl"}`}`} data-testid={testid}>{value}</p>
  </div>
);

const ToolPicker = ({ catalog, picked, toggle }) => (
  <fieldset className="mt-6" data-testid="roi-tool-picker">
    <legend className="text-sm sm:text-[15px] font-medium">Tools you'd use</legend>
    {!catalog ? <p className="mt-2 text-[13px] text-ink-2">Loading tools…</p> : (
      <div className="mt-3 flex flex-wrap gap-2">{catalog.map((t) => {
        const on = picked.includes(t.slug);
        return (
          <button key={t.slug} type="button" aria-pressed={on} onClick={() => toggle(t.slug)} data-testid={`roi-tool-${t.slug}`}
            className={`text-[13px] px-3 py-1.5 border transition-colors ${on ? "bg-ink text-paper border-ink" : "border-ink/40 hover:border-ink"}`}>{t.name}</button>
        );
      })}</div>
    )}
  </fieldset>
);

const SetupToggle = ({ mode, setMode }) => (
  <div className="mt-4 flex border border-paper/40 text-[12px] font-mono" role="radiogroup" aria-label="Who sets it up?" data-testid="roi-setup-toggle">
    {[["self", "I set it up (free)"], ["dfy", "Fieldwork sets it up"]].map(([v, l]) => (
      <button key={v} type="button" role="radio" aria-checked={mode === v} onClick={() => setMode(v)}
        className={`flex-1 px-2 py-2 transition-colors ${mode === v ? "bg-paper text-ink" : "hover:bg-paper/10"}`} data-testid={`roi-setup-${v}`}>{l}</button>
    ))}
  </div>
);

const Payback = ({ p, setMode }) => {
  if (!p) return <Output label="Payback" value="Pick the tools you'd use to see payback" testid="roi-payback" small />;
  return (
    <>
      <SetupToggle mode={p.mode} setMode={setMode} />
      <div className="py-4 border-b border-paper/20 font-mono text-[13px] space-y-1" data-testid="roi-costs">
        <p className="flex justify-between gap-3"><span>{p.mode === "dfy" ? "Done-for-you setup" : "Setup"}</span><span data-testid="roi-total-setup">{p.mode === "dfy" ? money(p.setup) : "Free"}</span></p>
        <p className="flex justify-between gap-3"><span>Monthly fee</span>
          <span data-testid="roi-monthly-fee">{p.discounted && <s className="text-paper/50 mr-2">{money(p.fullMonthly)}</s>}${num(p.monthly, 2)}</span></p>
        {p.discounted && <p className="text-vermilion-bright" data-testid="roi-discount-line">{p.percent}% multi-tool discount applied</p>}
        <p className="flex justify-between gap-3"><span>Monthly savings</span><span data-testid="roi-monthly-savings">{money(p.savings)}</span></p>
      </div>
      {p.payback === null
        ? <Output label="Payback" value="At these numbers, the tools would cost more than they save." testid="roi-payback" small />
        : p.setup === 0 ? <Output label="Payback" value="From month 1" testid="roi-payback" />
        : <Output label="Payback" value={`${num(p.payback, 1)} mo`} testid="roi-payback" />}
    </>
  );
};

export const RoiCalculator = ({ testid = "roi-calculator", syncUrl = false }) => {
  // Start from the same values the pre-rendered HTML used, then apply any share-link values after hydration.
  const [v, setV] = useState(DEFAULTS);
  const [tools, setTools] = useState([]);
  const [origin, setOrigin] = useState("");
  const [catalog, setCatalog] = useState(() => preloaded("/tools/catalog") || null);
  const [rules, setRules] = useState(() => preloaded("/tools/pricing-rules") || null);
  const [mode, setMode] = useState("self");
  useEffect(() => {
    if (window.location.search) { setV(parseRoiParams(window.location.search)); setTools(parseRoiTools(window.location.search)); }
    setOrigin(window.location.origin);
  }, []);
  useEffect(() => {
    http.get("/tools/catalog").then((r) => setCatalog(r.data)).catch(() => setCatalog((x) => x || []));
    http.get("/tools/pricing-rules").then((r) => setRules(r.data)).catch(() => {});
  }, []);
  const known = catalog ? tools.filter((s) => catalog.some((t) => t.slug === s)) : tools;
  const picked = (catalog || []).filter((t) => known.includes(t.slug));
  const r = useMemo(() => computeRoi(v), [v]);
  const p = computePayback(r.annual, picked, rules, mode);
  const set = (k, val) => setV((x) => ({ ...x, [k]: val }));
  const toggle = (slug) => setTools((x) => (x.includes(slug) ? x.filter((s) => s !== slug) : [...x, slug]));
  const query = roiQuery(v, known);
  useEffect(() => {
    if (syncUrl) window.history.replaceState(window.history.state, "", `${window.location.pathname}?${query}`);
  }, [syncUrl, query]);
  const sentence = roiSentence(v, r);
  const link = `${origin}/roi-calculator?${query}`;
  const auditHref = `/audit?${new URLSearchParams({ from: "calculator", team_size: v.team, hourly_cost: v.rate, tasks: v.volume, ...(known.length ? { interest: known.join(",") } : {}) })}`;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 border border-ink" data-testid={testid}>
      <div className="lg:col-span-7 p-5 sm:p-8 bg-sheet">
        <p className="kicker-accent">Inputs: drag to change</p>
        <div className="mt-2">{SLIDERS.map((s) => <Slider key={s.key} s={s} value={v[s.key]} onChange={set} />)}</div>
        <ToolPicker catalog={catalog} picked={known} toggle={toggle} />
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
        <Payback p={p} setMode={setMode} />
        <p className="mt-auto pt-6 text-[13px] leading-relaxed text-paper/60" data-testid="roi-assumption">
          payback = setup ÷ (monthly savings − monthly fee), using the same prices as the Pricing page. Self-setup is free, so savings that beat the fee pay back from month 1.
        </p>
      </div>
    </div>
  );
};
