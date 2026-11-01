import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { http, errText } from "@/lib/api";
import { Help, KpiGrid } from "@/components/app/KpiParts";

const PERIODS = [["7d", "Last 7 days"], ["30d", "Last 30 days"], ["90d", "Last 90 days"], ["month", "This month"], ["all", "All time"]];
const when = (iso) => new Date(iso).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" });

const Section = ({ n, title, help, testid, children }) => (
  <section className="mt-12" data-testid={testid} aria-labelledby={`${testid}-title`}>
    <div className="flex items-baseline gap-3 border-b border-ink pb-2">
      <span className="font-mono text-xs text-vermilion">{n}</span>
      <h2 id={`${testid}-title`} className="display text-2xl sm:text-3xl">{title}</h2>
    </div>
    {help && <p className="mt-2 text-sm text-ink-2 max-w-2xl">{help}</p>}
    {children}
  </section>
);

const Sources = ({ items }) => (
  <div className="mt-6" data-testid="kpi-lead-sources">
    <p className="kicker">Lead activity by source</p>
    <ul className="mt-2 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-x-8 font-mono text-xs">
      {items.map((m) => (
        <li key={m.key} className="flex justify-between gap-3 border-b border-rule py-2" data-testid={`kpi-${m.key}`}>
          <span className="text-ink-2">{m.label}</span><span className="text-right"><span className="text-ink">{m.display}</span>{m.change ? <span className="block text-ink-3">{m.change}</span> : null}</span>
        </li>
      ))}
    </ul>
  </div>
);

const Funnel = ({ steps }) => (
  <ol className="mt-4 grid grid-cols-1 sm:grid-cols-5 border-t border-l border-ink" data-testid="kpi-funnel-steps">
    {steps.map((s, i) => (
      <li key={s.label} className="p-5 border-b border-r border-ink bg-sheet min-w-0" data-testid={`kpi-funnel-${i}`}>
        <p className="kicker">{s.label}</p>
        <p className="figure text-4xl mt-2" data-testid={`kpi-funnel-${i}-value`}>{s.display}</p>
        {s.conversion && <p className="mt-2 font-mono text-xs text-vermilion" data-testid={`kpi-funnel-${i}-conversion`}>{s.conversion} of {steps[i - 1].label.toLowerCase()}</p>}
        {s.change && <p className="mt-1 font-mono text-[11px] text-ink-3">{s.change}</p>}
      </li>
    ))}
  </ol>
);

const ToolsTable = ({ rows }) => (
  <div className="mt-4" data-testid="kpi-tools-table">
    <div className="hidden md:grid grid-cols-12 gap-3 border-b border-ink pb-2 font-mono text-[11px] uppercase tracking-[0.12em] text-ink-2">
      <span className="col-span-3">Tool</span><span className="col-span-1 text-right">Trial</span><span className="col-span-1 text-right">Paying</span>
      <span className="col-span-1 text-right">Free</span><span className="col-span-4">Actions in period</span><span className="col-span-2 text-right">Trial cap hits</span>
    </div>
    {rows.map((t) => (
      <div key={t.slug} className="grid grid-cols-2 md:grid-cols-12 gap-x-3 gap-y-1 border-b border-rule py-3 text-sm" data-testid={`kpi-tool-${t.slug}`}>
        <span className="col-span-2 md:col-span-3 font-semibold">{t.name}</span>
        <span className="md:col-span-1 md:text-right font-mono"><span className="md:hidden text-ink-2">Trial </span><span data-testid={`kpi-tool-${t.slug}-trial`}>{t.trial}</span></span>
        <span className="md:col-span-1 md:text-right font-mono"><span className="md:hidden text-ink-2">Paying </span><span data-testid={`kpi-tool-${t.slug}-paying`}>{t.paying}</span></span>
        <span className="md:col-span-1 md:text-right font-mono"><span className="md:hidden text-ink-2">Free </span><span data-testid={`kpi-tool-${t.slug}-free`}>{t.free}</span></span>
        <span className="col-span-2 md:col-span-4 font-mono" data-testid={`kpi-tool-${t.slug}-actions`}>{t.actions.display} {t.unit}{t.actions.change ? <span className="block text-xs text-ink-3">{t.actions.change}</span> : null}</span>
        <span className="col-span-2 md:col-span-2 md:text-right font-mono"><span className="md:hidden text-ink-2">Trial cap hits </span><span className={t.cap_hits ? "text-vermilion" : ""} data-testid={`kpi-tool-${t.slug}-caps`}>{t.cap_hits}</span></span>
      </div>
    ))}
  </div>
);

const Toolbar = ({ period, setPeriod, d, busy, refresh, exportCsv }) => (
  <div className="mt-6 flex flex-col lg:flex-row lg:items-end gap-4 justify-between">
    <div role="radiogroup" aria-label="Period" className="flex flex-wrap gap-2" data-testid="kpi-period-picker">
      {PERIODS.map(([k, l]) => (
        <button key={k} role="radio" aria-checked={period === k} onClick={() => setPeriod(k)} data-testid={`kpi-period-${k}`}
          className={`px-3 py-1.5 border font-mono text-xs uppercase tracking-[0.1em] transition-colors ${period === k ? "bg-ink text-paper border-ink" : "border-ink hover:bg-paper"}`}>{l}</button>
      ))}
    </div>
    <div className="flex flex-wrap items-center gap-3">
      {d && <span className="font-mono text-xs text-ink-2" data-testid="kpi-updated">Updated {when(d.updated_at)}</span>}
      {d?.preview && <span className="font-mono text-[11px] uppercase tracking-[0.14em] px-2 py-1 border border-vermilion text-vermilion" data-testid="kpi-preview-badge">Preview data</span>}
      <button onClick={refresh} disabled={busy} className="btn-line !py-1.5" data-testid="kpi-refresh">{busy ? "Loading…" : "Refresh"}</button>
      <button onClick={exportCsv} disabled={!d} className="btn-ink !py-1.5" data-testid="kpi-export-csv">Export CSV</button>
    </div>
  </div>
);

export const AdminKpis = () => {
  const [period, setPeriod] = useState("30d");
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async (fresh = false) => {
    setBusy(true); setErr("");
    try { setD((await http.get("/admin/kpis", { params: { period, refresh: fresh } })).data); }
    catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  }, [period]);
  useEffect(() => { load(); }, [load]);
  const exportCsv = async () => {
    try {
      const r = await http.get("/admin/kpis.csv", { params: { period }, responseType: "blob" });
      const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(r.data), download: `fieldwork-kpis-${period}.csv` });
      a.click(); URL.revokeObjectURL(a.href);
    } catch (e) { toast(errText(e)); }
  };
  const s = d?.sections;
  return (
    <div data-testid="admin-kpis">
      <Toolbar period={period} setPeriod={setPeriod} d={d} busy={busy} refresh={() => load(true)} exportCsv={exportCsv} />
      {d && <p className="mt-3 text-sm text-ink-2" data-testid="kpi-scope">{d.label}{d.compare ? `, compared with the ${d.compare}` : ""}. {d.preview ? "Preview data, including test accounts." : "Live data only."} Admin, team and disabled accounts are left out.</p>}
      {err && <p className="err mt-4" data-testid="kpi-error">{err}</p>}
      {!d && !err && <p className="kicker mt-8" data-testid="kpi-loading">Loading KPIs…</p>}
      {s && (
        <div className={busy ? "opacity-60 transition-opacity" : "transition-opacity"}>
          {d.alerts > 0 && <p className="mt-6 bg-vermilion text-sheet px-4 py-3 text-sm" data-testid="kpi-alert-banner">{d.alerts} health {d.alerts === 1 ? "check needs" : "checks need"} attention. See Operations health below.</p>}
          <Section n="01" title="Growth" testid="kpi-growth"><KpiGrid items={s.growth} testid="kpi-growth-grid" /><Sources items={s.lead_sources} /></Section>
          <Section n="02" title="Funnel" testid="kpi-funnel" help="How many people moved to the next step in this period. The percentage compares each step with the one before."><Funnel steps={s.funnel} /></Section>
          <Section n="03" title="Sales" testid="kpi-sales" help="Uses the same rules as the Sales strip: live Stripe records only on the live site, refunds taken off."><KpiGrid items={s.sales} testid="kpi-sales-grid" money /></Section>
          <Section n="04" title="Tools" testid="kpi-tools" help="Who uses each tool right now, and how much work each tool did in this period."><ToolsTable rows={s.tools} /></Section>
          <Section n="05" title="Operations health" testid="kpi-health" help="Red cards need attention. Each one says what's wrong and links to where to fix it."><KpiGrid items={s.health} testid="kpi-health-grid" /></Section>
          <p className="mt-8 text-xs text-ink-3 flex items-start">Numbers are worked out on the server and kept for up to 5 minutes. Refresh recalculates now.<Help id="kpi-footnote" text="Site visits are counted without cookies: only the day, the page section and a number are stored." /></p>
        </div>
      )}
    </div>
  );
};
