import { Link } from "react-router-dom";
import { BookCall } from "@/components/site/BookCall";
import { Check } from "lucide-react";
import { PLANS } from "@/lib/content";
import { PageHero, SectionHead } from "@/components/site/Bits";

const Plan = ({ p }) => (
  <div className={`flex flex-col p-6 sm:p-8 border-ink ${p.featured ? "bg-ink text-paper" : "bg-sheet"}`} data-testid={`plan-${p.key}`}>
    <div className="flex items-baseline justify-between">
      <h2 className="display text-4xl font-medium">{p.name}</h2>
      {p.featured && <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-vermilion">Most picked</span>}
    </div>
    <p className={`mt-3 text-sm leading-relaxed ${p.featured ? "text-paper/70" : "text-ink-2"}`}>{p.blurb}</p>
    <p className="mt-8 flex items-baseline gap-2">
      <span className="figure text-6xl" data-testid={`plan-${p.key}-price`}>${p.price}</span>
      <span className={`font-mono text-sm ${p.featured ? "text-paper/60" : "text-ink-2"}`}>/ month</span>
    </p>
    <ul className={`mt-8 border-t ${p.featured ? "border-paper/20" : "border-rule"}`}>
      {p.features.map((f) => (
        <li key={f} className={`py-3 border-b flex gap-3 text-[15px] ${p.featured ? "border-paper/20" : "border-rule"}`}>
          <Check size={16} className="mt-1 shrink-0 text-vermilion" />{f}
        </li>
      ))}
    </ul>
    <div className="mt-auto pt-8 flex flex-col gap-2">
      <Link to="/portal/billing" className={p.featured ? "btn-accent" : "btn-ink"} data-testid={`plan-${p.key}-subscribe-cta`}>Subscribe to {p.name}</Link>
      <Link to="/audit" className={`text-center text-sm py-2 link-u ${p.featured ? "text-paper/80" : "text-ink-2"}`} data-testid={`plan-${p.key}-audit-cta`}>Or start with the free audit</Link>
    </div>
  </div>
);

export default function Pricing() {
  return (
    <div data-testid="pricing-page">
      <PageHero n="04" label="Pricing" testid="pricing-hero"
        title={<>Plain prices. <em className="font-normal">No seats</em>, no surprises.</>}
        intro="Self-serve tools on a monthly plan, plus done-for-you work quoted as a fixed price after the audit. Cancel the plans whenever you like." />

      <section className="wrap">
        <div className="grid grid-cols-1 md:grid-cols-3 border border-ink divide-y md:divide-y-0 md:divide-x divide-ink">
          {PLANS.map((p) => <Plan key={p.key} p={p} />)}
        </div>
        <p className="mt-4 font-mono text-xs text-ink-2" data-testid="pricing-note">Subscribe from your client portal. Payments run through Stripe, monthly, cancel any time. Want to see it first? <Link to="/try" className="underline underline-offset-4" data-testid="pricing-try-link">Try the chatbot on your own site</Link>.</p>
      </section>

      <section className="wrap mt-24" data-testid="pricing-dfy">
        <SectionHead n="05" label="Done for you" title="Custom work, priced as a fixed project.">
          For the jobs a plan can't cover: invoice chasing wired into your accounts, CRM rescues, order hand-offs, weekly reporting. We quote after the audit, in writing, with the hours each piece should save.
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
