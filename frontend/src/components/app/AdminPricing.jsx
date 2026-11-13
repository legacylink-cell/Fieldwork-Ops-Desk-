import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { http, errText, money } from "@/lib/api";
import { Block } from "@/components/app/Ui";
import { Confirm } from "@/components/app/AdminDelete";

const when = (iso) => (iso ? new Date(iso).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" }) : "");
const KIND = { setup: "Done-for-you setup price", monthly: "Monthly", percent: "Discount %", min: "Threshold" };
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
const cents = (c) => `${c < 0 ? "-" : c > 0 ? "+" : ""}$${Math.abs(c / 100).toLocaleString("en-US", { minimumFractionDigits: 2 })}`;

const NumField = ({ value, onChange, testid, min, max, label }) => (
  <input type="number" inputMode="numeric" step="1" min={min} max={max} value={value} aria-label={label} onChange={(e) => onChange(e.target.value)}
    className="field !text-base !py-1.5 w-24" data-testid={testid} />
);

const Preview = ({ p, choice, setChoice, days, setDays }) => {
  const movable = p.rows.some((r) => ["monthly", "percent"].includes(r.kind));
  return (
    <div className="space-y-3 px-1" data-testid="pricing-preview">
      <div className="overflow-x-auto"><table className="w-full font-mono text-xs">
        <thead><tr className="text-left text-ink-2">{["Change", "Old", "New", "Paying now", "Stripe"].map((h) => <th key={h} className="py-1 pr-3 font-normal">{h}</th>)}</tr></thead>
        <tbody>{p.rows.map((r, i) => (
          <tr key={i} className="border-t border-rule align-top" data-testid={`pricing-preview-row-${i}`}>
            <td className="py-1.5 pr-3">{r.name}<br /><span className="text-ink-3">{KIND[r.kind]}</span></td>
            <td className="pr-3">{r.kind === "percent" ? `${r.old}%` : r.kind === "min" ? r.old : `$${r.old}`}</td>
            <td className="pr-3">{r.kind === "percent" ? `${r.new}%` : r.kind === "min" ? r.new : `$${r.new}`}</td>
            <td className="pr-3">{r.paying_clients}</td>
            <td className="pr-3 break-all min-w-[8rem]">{r.stripe_create.map((x) => <span key={x} className="block">new: {x}</span>)}{r.stripe_retire.map((x) => <span key={x} className="block text-ink-3">archive: {x}</span>)}
              {r.note && <span className="block text-ink-3 normal-case break-normal">{r.note}</span>}</td>
          </tr>))}</tbody>
      </table></div>
      {movable && (
        <fieldset className="space-y-2 text-sm" data-testid="pricing-choice">
          <label className="flex items-start gap-2"><input type="radio" checked={choice === "keep"} onChange={() => setChoice("keep")} data-testid="pricing-choice-keep" />
            <span>Keep current price for existing clients <span className="text-ink-3">(revenue change now: {cents(0)} a month)</span></span></label>
          <label className="flex items-start gap-2"><input type="radio" checked={choice === "move"} onChange={() => setChoice("move")} data-testid="pricing-choice-move" />
            <span>Move existing clients at their next renewal after notice <span className="text-ink-3">({plural(p.rows.reduce((n, r) => n + r.affected_if_moved, 0), "subscription")}, {cents(p.rows.reduce((n, r) => n + r.revenue_move_cents, 0))} a month once moved)</span></span></label>
          {choice === "move" && <label className="flex items-center gap-2 pl-6">Notice period <NumField value={days} onChange={setDays} min={30} max={90} label="Notice days" testid="pricing-notice-days" /> days</label>}
        </fieldset>
      )}
    </div>
  );
};

const ScheduledList = ({ onDone }) => {
  const [rows, setRows] = useState(null);
  const [sel, setSel] = useState([]);
  const [open, setOpen] = useState(false);
  const load = useCallback(() => http.get("/admin/pricing/scheduled").then((r) => setRows(r.data)).catch(() => setRows([])), []);
  useEffect(() => { load(); }, [load]);
  const cancel = async () => {
    try { const { data } = await http.post("/admin/pricing/scheduled/cancel", { ids: sel }); (data.ok ? toast : toast.error)(data.message); setSel([]); setOpen(false); load(); onDone(); }
    catch (e) { toast.error(errText(e)); }
  };
  if (!rows?.length) return null;
  return (
    <div className="mt-2 border border-ink p-3" data-testid="pricing-scheduled">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-semibold">Scheduled changes ({rows.length})</p>
        <button disabled={!sel.length} onClick={() => setOpen(true)} className="btn-line !py-1.5" data-testid="pricing-scheduled-cancel">Cancel selected ({sel.length})</button>
      </div>
      <ul className="mt-2 text-sm">{rows.map((r) => (
        <li key={r.id} className="flex gap-2 border-t border-rule py-1.5" data-testid={`pricing-scheduled-${r.id}`}>
          <input type="checkbox" checked={sel.includes(r.id)} onChange={(e) => setSel(e.target.checked ? [...sel, r.id] : sel.filter((x) => x !== r.id))} aria-label={`Select ${r.email}`} data-testid={`pricing-scheduled-select-${r.id}`} />
          <span className="break-all">{r.email}, {r.tool}: ${r.old.toFixed(2)} to ${r.new.toFixed(2)} on {when(r.effective_at)}</span>
        </li>))}</ul>
      <Confirm open={open} onClose={() => setOpen(false)} title={`Cancel ${plural(sel.length, "scheduled change")}?`} confirmLabel="Cancel changes" testid="pricing-scheduled-dialog" onConfirm={cancel}>
        <p>These clients stay on the price they pay now. Their Billing page stops showing the notice.</p>
      </Confirm>
    </div>
  );
};

export const AdminPricing = () => {
  const [d, setD] = useState(null);
  const [edit, setEdit] = useState({});
  const [p, setP] = useState(null);
  const [choice, setChoice] = useState("keep");
  const [days, setDays] = useState(30);
  const load = useCallback(() => http.get("/admin/pricing").then((r) => {
    setD(r.data);
    setEdit({ ...Object.fromEntries(r.data.tools.map((t) => [t.slug, { setup: t.setup, monthly: t.monthly }])), percent: r.data.bundle_percent, min: r.data.bundle_min });
  }).catch((e) => toast.error(errText(e))), []);
  useEffect(() => { load(); }, [load]);
  const body = (confirm = "") => ({
    tools: Object.fromEntries(d.tools.map((t) => [t.slug, { setup: Number(edit[t.slug].setup), monthly: Number(edit[t.slug].monthly) }])),
    bundle_percent: Number(edit.percent), bundle_min: Number(edit.min), choice, notice_days: Number(days), confirm,
  });
  const problem = () => {
    for (const t of d.tools) {
      const { setup, monthly } = edit[t.slug];
      if (!/^\d+$/.test(String(setup)) || Number(setup) > 1000000) return `${t.name} done-for-you setup price must be a whole dollar amount from 0 to 1,000,000.`;
      if (!/^\d+$/.test(String(monthly)) || Number(monthly) < 1 || Number(monthly) > 100000) return `${t.name} monthly price must be a whole dollar amount from 1 to 100,000.`;
    }
    if (!/^\d+$/.test(String(edit.percent)) || Number(edit.percent) > 50) return "The multi-tool discount must be a whole percent from 0 to 50.";
    if (!/^\d+$/.test(String(edit.min)) || Number(edit.min) < 2 || Number(edit.min) > 11) return "The discount threshold must be from 2 to 11 tools.";
    if (!/^\d+$/.test(String(days)) || Number(days) < 30 || Number(days) > 90) return "The notice period must be from 30 to 90 days.";
    return null;
  };
  const preview = async () => {
    const bad = problem();
    if (bad) { toast.error(bad); return; }
    try { const { data } = await http.post("/admin/pricing/preview", body()); setP(data); setChoice("keep"); } catch (e) { toast.error(errText(e)); }
  };
  const apply = async (confirm) => {
    const bad = problem();
    if (bad) { toast.error(bad); return; }
    try { const { data } = await http.post("/admin/pricing/apply", body(confirm)); toast(data.message); setP(null); load(); } catch (e) { toast.error(errText(e)); }
  };
  const set = (slug, k) => (v) => setEdit({ ...edit, [slug]: { ...edit[slug], [k]: v } });
  if (!d) return <p className="kicker mt-8">Loading…</p>;
  return (
    <Block n="·" title="Pricing" testid="admin-pricing" right={<span className="font-mono text-[11px] uppercase tracking-[0.14em] px-2 py-1 border border-ink" data-testid="pricing-mode">Stripe {d.mode} mode</span>}>
      <p className="text-sm text-ink-2">These are the prices every page, the FAQ, the portal and new checkouts use. Whole dollars. Done-for-you setup price changes only affect new purchases.</p>
      <div className="mt-4 overflow-x-auto"><table className="w-full text-sm" data-testid="pricing-table">
        <thead><tr className="text-left kicker"><th className="py-2 pr-3 font-normal">Tool</th><th className="pr-3 font-normal">Done-for-you setup price ($)</th><th className="pr-3 font-normal">Monthly ($)</th><th className="font-normal">Paying</th></tr></thead>
        <tbody>{d.tools.map((t) => (
          <tr key={t.slug} className="border-t border-rule" data-testid={`pricing-row-${t.slug}`}>
            <td className="py-2 pr-3 font-semibold">{t.name}<span className="block font-mono text-[11px] font-normal text-ink-3">now {money(t.setup)} + {money(t.monthly)}/mo</span></td>
            <td className="pr-3"><NumField value={edit[t.slug].setup} onChange={set(t.slug, "setup")} min={0} label={`${t.name} setup`} testid={`pricing-setup-${t.slug}`} /></td>
            <td className="pr-3"><NumField value={edit[t.slug].monthly} onChange={set(t.slug, "monthly")} min={1} label={`${t.name} monthly`} testid={`pricing-monthly-${t.slug}`} /></td>
            <td className="font-mono" data-testid={`pricing-paying-${t.slug}`}>{t.paying}</td>
          </tr>))}</tbody>
      </table></div>
      <div className="mt-4 flex flex-wrap items-center gap-x-6 gap-y-3 text-sm">
        <label className="flex items-center gap-2">Multi-tool discount <NumField value={edit.percent} onChange={(v) => setEdit({ ...edit, percent: v })} min={0} max={50} label="Discount percent" testid="pricing-percent" />% <span className="text-ink-3">now {d.bundle_percent}%</span></label>
        <label className="flex items-center gap-2">once a client pays for <NumField value={edit.min} onChange={(v) => setEdit({ ...edit, min: v })} min={2} max={11} label="Tool threshold" testid="pricing-min" /> tools <span className="text-ink-3">now {d.bundle_min}</span></label>
      </div>
      <button onClick={preview} className="btn-ink mt-5" data-testid="pricing-preview-button">Preview changes</button>
      <Confirm open={!!p} onClose={() => setP(null)} title="Review price changes" typed={p?.needs_typed_confirm ? "UPDATE PRICES" : null} danger={false}
        confirmLabel="Save prices" testid="pricing-confirm" onConfirm={() => apply(p?.needs_typed_confirm ? "UPDATE PRICES" : "")}>
        {p && <Preview p={p} choice={choice} setChoice={setChoice} days={days} setDays={setDays} />}
        <p className="text-xs text-ink-3">Stripe is updated first. If Stripe refuses anything, nothing changes and nobody is emailed.</p>
      </Confirm>
      <p className="kicker mt-10">History</p>
      {d.scheduled > 0 && <ScheduledList onDone={load} />}
      {!d.history.length ? <p className="text-sm text-ink-2 mt-2" data-testid="pricing-history-empty">No changes yet.</p> : (
        <ul className="mt-2 text-sm" data-testid="pricing-history">{d.history.map((h, i) => (
          <li key={i} className="border-b border-rule py-2" data-testid={`pricing-history-${i}`}>
            <span className="font-mono text-xs text-ink-3">{when(h.at)} by {h.by} · {h.mode} · {h.choice === "move" ? `move after ${h.notice_days} days, ${plural(h.affected, "subscription")}, ${h.emailed} emailed` : "existing keep their price"}</span>
            <span className="block">{h.changes.map((c) => `${c.slug ? `${c.name} ${KIND[c.kind].toLowerCase()}` : c.name}: ${c.old} to ${c.new}`).join("; ")}</span>
          </li>))}</ul>
      )}
    </Block>
  );
};
