import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { http, errText, money, num } from "@/lib/api";

const usd = (v) => (v < 0 ? `-${money(-v)}` : money(v));
const cents = (v) => `$${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

const field = "field !text-base";

export const numError = (v, min, max, int) => {
  const s = String(v ?? "").trim(), n = Number(s);
  if (s === "" || !Number.isFinite(n) || n < min) return `Enter ${min} or more`;
  if (n > max) return `Enter ${max.toLocaleString("en-US")} or less`;
  if (int && !Number.isInteger(n)) return "Enter a whole number";
  return null;
};

const Num = ({ label, value, onChange, testid, min = 0, max = 5000, int = false, step = 1, suffix }) => {
  const err = numError(value, min, max, int);
  return (
    <label className="block min-w-0">
      <span className="label">{label}</span>
      <span className="flex items-center gap-1">
        <input type="number" inputMode="decimal" min={min} max={max} step={step} value={value} onChange={(e) => onChange(e.target.value)} className={`${field} ${err ? "field-error" : ""}`} aria-invalid={!!err} data-testid={testid} />
        {suffix && <span className="font-mono text-xs text-ink-2">{suffix}</span>}
      </span>
      {err && <span className="err block" data-testid={`${testid}-error`}>{err}</span>}
    </label>
  );
};

const ToolRow = ({ t, row, toggle, set }) => (
  <li className="py-3 border-b border-rule" data-testid={`deck-tool-${t.slug}`}>
    <label className="flex items-start gap-3 cursor-pointer">
      <input type="checkbox" checked={!!row} onChange={() => toggle(t.slug)} className="mt-1.5 accent-[hsl(var(--accent))]" data-testid={`deck-tool-${t.slug}-pick`} />
      <span className="flex-1"><span className="font-semibold">{t.name}</span>
        <span className="ml-2 font-mono text-xs text-ink-2">{money(t.monthly)}/mo, done-for-you setup {money(t.setup)}</span></span>
    </label>
    {row && (
      <div className="mt-3 ml-7 grid grid-cols-3 gap-3">
        <Num label={`${t.task} a week`} value={row.tasks} max={5000} int onChange={(v) => set(t.slug, "tasks", v)} testid={`deck-tool-${t.slug}-tasks`} />
        <Num label="Minutes each" value={row.minutes} min={0.5} max={480} step={0.5} onChange={(v) => set(t.slug, "minutes", v)} testid={`deck-tool-${t.slug}-minutes`} />
        <Num label="Automated" value={row.share} max={100} int step={5} suffix="%" onChange={(v) => set(t.slug, "share", v)} testid={`deck-tool-${t.slug}-share`} />
      </div>
    )}
  </li>
);

const Stat = ({ label, value, testid, accent }) => (
  <div className="py-3 border-b border-rule flex items-baseline justify-between gap-3">
    <span className="kicker !text-[10px]">{label}</span>
    <span className={`figure text-lg text-right ${accent ? "text-vermilion" : ""}`} data-testid={testid}>{value}</span>
  </div>
);

export const DeckPreview = ({ p }) => !p ? <p className="kicker" data-testid="deck-preview-empty">Pick at least one tool to see the numbers.</p>
  : p.invalid ? <p className="border border-vermilion p-3 text-sm" data-testid="deck-preview-invalid">Some inputs are out of range. Fix the fields marked in red to see the numbers.</p> : (
  <div data-testid="deck-preview">
    {p.warning && <p className="mb-4 border border-vermilion p-3 text-sm" data-testid="deck-preview-warning">{p.warning}</p>}
    <Stat label="Hours saved a week" value={num(p.hours_week, 1)} testid="deck-preview-hours" />
    <Stat label="Saved a month" value={money(p.savings_month)} testid="deck-preview-month" />
    <Stat label="Saved a year" value={money(p.savings_year)} testid="deck-preview-year" />
    <Stat label={p.setup_mode === "fieldwork" ? "Done-for-you setup" : "Setup"} value={p.setup ? money(p.setup) : "Free"} testid="deck-preview-setup" />
    <Stat label={p.discounted ? `Monthly fee (${p.percent}% off)` : "Monthly fee"} value={cents(p.monthly)} testid="deck-preview-fee" />
    <Stat label="Paid for itself" value={p.breakeven_month ? `Month ${p.breakeven_month}` : "No payback"} testid="deck-preview-breakeven" accent />
    <Stat label="Net at 12 months" value={usd(p.net_12)} testid="deck-preview-net12" />
    <Stat label="Net at 36 months" value={usd(p.net_36)} testid="deck-preview-net36" />
    <Stat label="ROI multiple (36 months)" value={`${num(p.roi_multiple, 2)}x`} testid="deck-preview-roi" />
    {p.alt && <Stat label="If Fieldwork sets it up: paid for itself" value={p.alt.breakeven_month ? `Month ${p.alt.breakeven_month}` : "No payback"} testid="deck-preview-alt-breakeven" />}
    {p.alt && <Stat label="If Fieldwork sets it up: net at 12 months" value={usd(p.alt.net_12)} testid="deck-preview-alt-net12" />}
    <Stat label="Cost of waiting a month" value={p.ok ? money(p.waiting_month) : "None claimed"} testid="deck-preview-waiting" />
    <p className="mt-3 text-xs text-ink-2">Estimates from these inputs and the stored prices. Self-setup is free; done-for-you setup is added to month 1.</p>
  </div>
);

const blank = { contact_name: "", company: "", industry: "Home services", team_size: 6, hourly_cost: 38, setup_mode: "client" };

export const DeckBuilder = ({ meta, start, onMade }) => {
  const [f, setF] = useState(blank);
  const [rows, setRows] = useState({});
  const [p, setP] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!start) return;
    const { tools, ...rest } = start;
    setF({ ...blank, ...rest });
    setRows(Object.fromEntries(tools.map((t) => [t.slug, t])));
  }, [start]);
  const body = useMemo(() => ({ ...f, team_size: +f.team_size, hourly_cost: +f.hourly_cost,
    tools: meta.tools.filter((t) => rows[t.slug]).map((t) => ({ slug: t.slug, tasks: +rows[t.slug].tasks, minutes: +rows[t.slug].minutes, share: +rows[t.slug].share })) }), [f, rows, meta]);
  useEffect(() => {
    if (!body.tools.length) { setP(null); return undefined; }
    const id = setTimeout(() => http.post("/admin/decks/preview", { ...body, company: body.company || "Preview" }).then((r) => setP(r.data)).catch(() => setP({ invalid: true })), 250);
    return () => clearTimeout(id);
  }, [body]);
  const toggle = (slug) => setRows((r) => { const n = { ...r }; if (n[slug]) delete n[slug]; else n[slug] = { slug, ...meta.presets[f.industry][slug] }; return n; });
  const set = (slug, k, v) => setRows((r) => ({ ...r, [slug]: { ...r[slug], [k]: v } }));
  const industry = (v) => { setF({ ...f, industry: v }); setRows((r) => Object.fromEntries(Object.keys(r).map((s) => [s, { slug: s, ...meta.presets[v][s] }]))); };
  const generate = async () => {
    setBusy(true);
    try { const { data } = await http.post("/admin/decks", body); toast(`Deck ready for ${data.company}.`); onMade(data); } catch (e) { toast(errText(e)); } finally { setBusy(false); }
  };
  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-10" data-testid="deck-builder">
      <div className="lg:col-span-7 min-w-0">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <label className="block"><span className="label">Contact name</span><input className={field} value={f.contact_name} onChange={(e) => setF({ ...f, contact_name: e.target.value })} data-testid="deck-contact" /></label>
          <label className="block"><span className="label">Company</span><input className={field} value={f.company} onChange={(e) => setF({ ...f, company: e.target.value })} data-testid="deck-company" /></label>
          <label className="block"><span className="label">Industry</span>
            <select className={field} value={f.industry} onChange={(e) => industry(e.target.value)} data-testid="deck-industry">{meta.industries.map((i) => <option key={i}>{i}</option>)}</select></label>
          <label className="block"><span className="label">Who sets it up?</span>
            <select className={field} value={f.setup_mode} onChange={(e) => setF({ ...f, setup_mode: e.target.value })} data-testid="deck-setup-mode">
              <option value="client">Client (free self-setup)</option><option value="fieldwork">Fieldwork (done-for-you setup)</option><option value="both">Show both</option>
            </select></label>
          <div className="grid grid-cols-2 gap-4">
            <Num label="Team size" value={f.team_size} min={1} max={1000} int onChange={(v) => setF({ ...f, team_size: v })} testid="deck-team" />
            <Num label="Hourly cost $" value={f.hourly_cost} min={5} max={1000} onChange={(v) => setF({ ...f, hourly_cost: v })} testid="deck-rate" />
          </div>
        </div>
        <p className="mt-8 kicker">Tools. Numbers start from the {f.industry.toLowerCase()} preset and are estimates you can edit. Tasks are for the whole team.</p>
        <ul className="mt-2 border-t border-ink" data-testid="deck-tools">{meta.tools.map((t) => <ToolRow key={t.slug} t={t} row={rows[t.slug]} toggle={toggle} set={set} />)}</ul>
      </div>
      <aside className="lg:col-span-5 lg:sticky lg:top-24 self-start border border-ink bg-sheet p-5 sm:p-6">
        <p className="kicker mb-2">Live numbers</p>
        <DeckPreview p={p} />
        <button onClick={generate} disabled={busy || !body.tools.length || !f.company.trim() || p?.invalid} className="btn-accent mt-6 w-full" data-testid="deck-generate">
          {busy ? "Building the deck…" : "Generate deck"}</button>
        {!f.company.trim() && <p className="mt-2 text-xs text-ink-2" data-testid="deck-company-hint">Add the company name to generate.</p>}
      </aside>
    </div>
  );
};
