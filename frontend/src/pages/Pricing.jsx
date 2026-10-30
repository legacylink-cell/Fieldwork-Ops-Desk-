import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { BookCall } from "@/components/site/BookCall";
import { Check } from "lucide-react";
import { http } from "@/lib/api";
import { PageHero, SectionHead } from "@/components/site/Bits";
import { TrialCta } from "@/components/site/TrialCta";
import { usePricingRules, bundleShort, bundleRule } from "@/lib/pricing";

const ToolPrice = ({ t, i }) => (
  <article className="flex flex-col p-6 sm:p-8 border-b border-r border-ink bg-sheet" data-testid={`pricing-tool-${t.slug}`}>
    <span className="figure text-sm text-vermilion">{String(i + 1).padStart(2, "0")}</span>
    <h2 className="display text-3xl sm:text-4xl mt-3">{t.name}</h2>
    <p className="mt-3 text-sm leading-relaxed text-ink-2">{t.summary}</p>
    <p className="mt-6 flex flex-wrap items-baseline gap-x-3 gap-y-1">
      <span className="figure text-4xl" data-testid={`pricing-tool-${t.slug}-monthly`}>${t.monthly}</span>
      <span className="font-mono text-sm text-ink-2">/ month</span>
      <span className="font-mono text-sm text-ink-2" data-testid={`pricing-tool-${t.slug}-setup`}>+ ${t.setup.toLocaleString("en-US")} one-time setup</span>
    </p>
    <ul className="mt-6 border-t border-rule flex-1">
      {t.points.map((f) => <li key={f} className="py-2.5 border-b border-rule flex gap-3 text-[15px]"><Check size={16} className="mt-1 shrink-0 text-vermilion" />{f}</li>)}
    </ul>
    <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3">
      <Link to={`/portal/billing?tool=${t.slug}`} className="btn-accent" data-testid={`pricing-get-started-${t.slug}`}>Get started</Link>
      <Link to={`/faq#tool-${t.slug}`} className="link-u text-sm text-ink-2" data-testid={`pricing-faq-${t.slug}`}>How it connects</Link>
    </div>
  </article>
);

const rulesFor = (r) => [
  "The setup fee is charged once, with your first month.",
  bundleRule(r),
  "Cancel any tool on its own. It keeps working until the end of the month you've paid for.",
];

export default function Pricing() {
  const [tools, setTools] = useState(null);
  const rules = usePricingRules();
  useEffect(() => { http.get("/tools/catalog").then(({ data }) => setTools(data)).catch(() => setTools([])); }, []);
  return (
    <div data-testid="pricing-page">
      <PageHero n="04" label="Pricing" testid="pricing-hero"
        title={<>One setup fee, <em className="font-normal">then monthly.</em></>}
        intro={`Pick only the tools you need. One setup fee, then monthly. ${bundleShort(rules)}`}
        aside={<TrialCta testid="pricing-trial" className="mt-6" btn="btn-accent" />} />

      <section className="wrap">
        <div className="grid grid-cols-1 md:grid-cols-2 border-t border-l border-ink" data-testid="pricing-tools">
          {(tools || []).map((t, i) => <ToolPrice key={t.slug} t={t} i={i} />)}
        </div>
        {!tools && <p className="kicker mt-6">Loading prices…</p>}
        <div className="mt-6 grid grid-cols-1 sm:grid-cols-3 gap-4 font-mono text-xs text-ink-2" data-testid="pricing-rules">
          {rulesFor(rules).map((r, i) => <p key={r}><span className="text-vermilion">{String(i + 1).padStart(2, "0")}</span> &nbsp;{r}</p>)}
        </div>
        <p className="mt-6 font-mono text-xs text-ink-2" data-testid="pricing-note">Start from your client portal. Payments run through Stripe. Want to see it first? <Link to="/try" className="underline underline-offset-4" data-testid="pricing-try-link">Try the chatbot on your own site</Link>. Billing, trial or setup questions? <Link to="/faq#pricing" className="underline underline-offset-4" data-testid="pricing-faq-link">Read the FAQ</Link>.</p>
      </section>

      <section className="wrap mt-24" data-testid="pricing-dfy">
        <SectionHead n="05" label="Done for you" title="Custom work, priced as a fixed project.">
          For the jobs a self-serve tool can't cover: work that lives inside your own accounting, booking or job software. We quote after the audit, in writing, with the hours each piece should save.
        </SectionHead>
        <div className="mt-12 grid grid-cols-1 md:grid-cols-12 gap-8 border-t border-rule pt-10">
          <div className="md:col-span-4">
            <p className="kicker">Typical builds</p>
            <p className="figure text-4xl sm:text-5xl mt-3" data-testid="dfy-range">$2,500 to $12,000</p>
            <p className="text-sm text-ink-2 mt-2">one-time, depending on scope</p>
          </div>
          <ul className="md:col-span-8 grid grid-cols-1 sm:grid-cols-2 gap-x-8">
            {["Fixed quote before any work starts", "Built in your accounts and tools", "Documented and handed over", "Monthly savings report included", "30 days of fixes after launch", "Pause or stop any time"].map((t) => (
              <li key={t} className="py-3 border-b border-rule flex gap-3"><span className="text-vermilion font-mono">·</span>{t}</li>
            ))}
          </ul>
        </div>
        <div className="mt-12 flex flex-col sm:flex-row gap-3">
          <Link to="/audit" className="btn-accent" data-testid="pricing-dfy-audit-cta">Get the free audit first</Link>
          <BookCall className="btn-line" testid="pricing-dfy-contact-cta">Book a 20-minute discovery call</BookCall>
        </div>
      </section>
    </div>
  );
}
