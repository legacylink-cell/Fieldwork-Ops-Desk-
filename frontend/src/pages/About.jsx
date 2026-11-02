import { Link } from "react-router-dom";
import { IMG } from "@/lib/content";
import { PageHero, PullQuote, SectionHead } from "@/components/site/Bits";

const FACTS = [
  ["Ex-operators", "Dispatchers, bookkeepers, office managers and a former warehouse lead."],
  ["Small on purpose", "We take on a handful of builds a month so the person you meet is the person doing the work."],
  ["Works with what you have", "CSV imports from most accounting software, calendar links from Google, Outlook or Apple, and one-way sending to HubSpot or Pipedrive."],
];

export default function About() {
  return (
    <div data-testid="about-page">
      <PageHero n="05" label="About" testid="about-hero"
        title={<>We used to be the people <em className="font-normal">doing the retyping.</em></>}
        intro="Fieldwork was started by people who ran operations at trade businesses, distributors and clinics, and got tired of watching good staff spend Friday afternoons on spreadsheets." />

      <section className="wrap grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14">
        <figure className="lg:col-span-7">
          <div className="border border-ink overflow-hidden aspect-[3/2]">
            <img src={IMG.team} width={1264} height={848} fetchPriority="high" decoding="async" alt="The team around a workshop table" className="photo w-full h-full object-cover" />
          </div>
          <figcaption className="mt-3 font-mono text-[11px] uppercase tracking-[0.14em] text-ink-2">Fig. 3: Most of our work starts at a table like this one.</figcaption>
        </figure>
        <div className="lg:col-span-5 space-y-6 text-base sm:text-lg leading-relaxed text-ink-2">
          <p><span className="display text-6xl float-left mr-3 mt-1 leading-[0.8] text-ink">M</span>ost small businesses don't have an automation problem. They have a Tuesday problem: the same forty invoices, the same reminder emails, the same order typed into three systems.</p>
          <p>Consultancies will happily bill you by the hour to study that. We'd rather show you the number on day one, agree on the fix, and get on with it.</p>
          <p>So we built the audit we always wanted to hand a client: your answers in, a ranked list out, with the arithmetic printed underneath so you can check it.</p>
        </div>
      </section>

      <section className="wrap mt-24" data-testid="about-facts">
        <SectionHead n="06" label="Who you'll work with" title="A small team that's sat in your chair." />
        <div className="mt-12 grid grid-cols-1 md:grid-cols-3 border-t border-ink">
          {FACTS.map(([t, b], i) => (
            <div key={t} className={`py-8 ${i ? "md:pl-8 md:border-l border-rule" : "md:pr-8"} border-b md:border-b-0 border-rule`}>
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
