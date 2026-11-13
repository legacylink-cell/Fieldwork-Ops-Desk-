import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import { http, errText, money, num } from "@/lib/api";
import { PageHero } from "@/components/site/Bits";
import { TrialCta } from "@/components/site/TrialCta";
import { CatalogGrid } from "@/components/app/Catalog";
import { usePricingRules, bundleShort } from "@/lib/pricing";
import { preloaded } from "@/lib/preload";
import { ProblemTable } from "@/components/site/ProblemTable";

export const useCatalog = () => {
  const [items, setItems] = useState(() => preloaded("/catalog") || null);
  useEffect(() => { http.get("/catalog", { params: { _: Date.now() } }).then(({ data }) => setItems(data)).catch(() => setItems((x) => x || [])); }, []);
  return items;
};

export default function Automations() {
  const items = useCatalog();
  const rules = usePricingRules();
  return (
    <div data-testid="automations-page">
      <PageHero n="08" label="Done-for-you automations" testid="automations-hero"
        title={<>The menu. <em className="font-normal">Pick only</em> what you need.</>}
        intro={`Every tool here is built and running today. Monthly per tool, setup free if you do it yourself, with a rough estimate of the hours it could give back. ${bundleShort(rules)}`}
        aside={<TrialCta testid="automations-trial" className="mt-6" btn="btn-accent" />} />
      <section className="wrap mb-20 sm:mb-28" data-testid="automations-problems-section">
        <h2 className="display text-4xl sm:text-5xl font-medium pt-6 rule-ink">Sound familiar?</h2>
        <p className="mt-4 max-w-2xl text-base sm:text-lg leading-relaxed text-ink-2">Find the sentence you've said this week. That's the tool that fixes it.</p>
        <ProblemTable prefix="automations" />
      </section>
      <section className="wrap">
        {items === null ? <p className="kicker min-h-[150vh]">Loading the menu…</p> : <CatalogGrid items={items} />}
      </section>
    </div>
  );
}

export function RequestAutomation() {
  const { slug } = useParams();
  const nav = useNavigate();
  const [item, setItem] = useState(null);
  const [missing, setMissing] = useState(false);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => { http.get(`/catalog/${slug}`).then(({ data }) => setItem(data)).catch(() => setMissing(true)); }, [slug]);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      await http.post("/portal/requests", { catalog_id: item.id, note });
      toast(`Request sent for ${item.name}. We aim to reply within two business days.`);
      nav("/portal/requests");
    } catch (ex) { setErr(errText(ex)); } finally { setBusy(false); }
  };

  if (missing) return <div className="wrap py-24" data-testid="request-not-found"><h1 className="display text-4xl">That automation isn't on the menu any more.</h1><Link to="/automations" className="btn-ink mt-6">Back to the menu</Link></div>;
  if (!item) return <div className="wrap py-24 kicker">Loading…</div>;
  return (
    <section className="wrap pt-12 sm:pt-16 grid grid-cols-1 lg:grid-cols-12 gap-10" data-testid="request-page">
      <div className="lg:col-span-5">
        <p className="kicker"><span className="text-vermilion">Request</span> &nbsp;/&nbsp; {item.category}</p>
        <h1 className="display text-5xl sm:text-6xl mt-6 font-medium" data-testid="request-item-name">{item.name}</h1>
        <p className="mt-5 text-ink-2 leading-relaxed">{item.description}</p>
        <dl className="mt-8 grid grid-cols-3 border-y border-ink py-4">
          <div><dt className="kicker">Done-for-you setup</dt><dd className="figure text-2xl mt-1">{money(item.setup_price)}<span className="block font-mono text-[11px] text-ink-2 mt-1">optional, self-setup is free</span></dd></div>
          <div><dt className="kicker">Monthly</dt><dd className="figure text-2xl mt-1">{money(item.monthly_price)}</dd></div>
          <div><dt className="kicker">Est. saving</dt><dd className="figure text-2xl mt-1">{num(item.hours_per_week)} h/wk</dd></div>
        </dl>
      </div>
      <form onSubmit={submit} className="lg:col-span-6 lg:col-start-7 border border-ink bg-sheet p-6 sm:p-10" data-testid="request-form">
        <label htmlFor="request-note" className="label">Anything we should know? (optional)</label>
        <textarea id="request-note" rows={5} value={note} onChange={(e) => setNote(e.target.value)} className="field !text-base resize-y"
          placeholder="We use QuickBooks Online. About 60 invoices a month, mostly 30-day terms." data-testid="request-note-input" />
        {err && <p className="err" data-testid="request-error">{err}</p>}
        <button type="submit" disabled={busy} className="btn-accent mt-8 w-full sm:w-auto" data-testid="request-submit-button">{busy ? "Sending…" : `Request ${item.name}`}</button>
        <p className="mt-4 text-sm text-ink-2">No charge until you approve a written quote.</p>
      </form>
    </section>
  );
}
