import { Link } from "react-router-dom";
import { IMG } from "@/lib/content";
import { PageHero, PullQuote, SectionHead } from "@/components/site/Bits";

const FACTS = [
  ["17 years in operations", "Our founder worked in operations across financial services, private firms, and asset and wealth management."],
  ["Built for small teams", "We focus on the repetitive work that slows a small team down: reminders, follow-ups, re-keying and the weekly numbers."],
  ["Works with what you have", "CSV imports from most accounting software, calendar links from Google, Outlook or Apple, and one-way sending to HubSpot or Pipedrive."],
];

export default function About() {
  return (
    <div data-testid="about-page">
      <PageHero n="04" label="About" testid="about-hero"
        title={<>Built by someone who knows <em className="font-normal">the retyping.</em></>}
        intro="Our founder spent 17 years working in operations in financial services, private firms, and asset and wealth management. Fieldwork is the result of all those years watching good people lose their week to the same repeat tasks." />

      <section className="wrap grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14">
        <figure className="lg:col-span-7">
          <div className="border border-ink overflow-hidden aspect-[3/2]">
            <img src={IMG.ledgers} width={1264} height={848} fetchPriority="high" decoding="async" alt="Two worn ledgers with a pen and reading glasses on a desk, binders on a shelf behind" className="photo w-full h-full object-cover" />
          </div>
          <figcaption className="mt-3 font-mono text-[11px] uppercase tracking-[0.14em] text-ink-2">Fig. 3: The kind of work we take off your desk.</figcaption>
        </figure>
        <div className="lg:col-span-5 space-y-6 text-base sm:text-lg leading-relaxed text-ink-2">
          <p><span className="display text-6xl float-left mr-3 mt-1 leading-[0.8] text-ink">M</span>ost small businesses don't have an automation problem. They have a Tuesday problem: the same invoices to chase, the same reminder emails, the same details typed into three places.</p>
          <p>Years in operations teach you where that time goes. That's why Fieldwork sticks to the plain, repetitive work that slows small teams down, and leaves the judgment calls to you.</p>
          <p>So we built the audit we always wanted: your answers in, a ranked list out, with the arithmetic printed underneath so you can check it.</p>
        </div>
      </section>

      <section className="wrap mt-24" data-testid="about-facts">
        <SectionHead n="05" label="What that means for you" title="Experience first, then tools." />
        <div className="mt-12 grid grid-cols-1 md:grid-cols-3 border-t border-ink">
          {FACTS.map(([t, b], i) => (
            <div key={t} className={`py-8 ${i ? "md:pl-8 md:border-l border-rule" : "md:pr-8"} border-b md:border-b-0 border-rule`} data-testid={`about-fact-${i + 1}`}>
              <p className="figure text-sm text-vermilion">{String(i + 1).padStart(2, "0")}</p>
              <p className="display text-3xl mt-3 font-medium">{t}</p>
              <p className="mt-3 text-ink-2 leading-relaxed">{b}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="wrap mt-24 grid grid-cols-1 lg:grid-cols-12 gap-10 items-end">
        <div className="lg:col-span-8">
          <PullQuote cite="Something we say a lot">Automation is only interesting when it gives someone their afternoon back.</PullQuote>
        </div>
        <div className="lg:col-span-4 flex flex-col gap-3">
          <Link to="/contact" className="btn-accent" data-testid="about-contact-cta">Come and say hello</Link>
          <Link to="/audit" className="btn-line" data-testid="about-audit-cta">Or run the audit</Link>
        </div>
      </section>
    </div>
  );
}
