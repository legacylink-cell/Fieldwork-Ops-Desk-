import { Link } from "react-router-dom";
import { BookCall } from "@/components/site/BookCall";
import { PHASES, IMG } from "@/lib/content";
import { PageHero, SectionHead } from "@/components/site/Bits";

const PRINCIPLES = [
  ["We price the outcome up front.", "Fixed quotes after the audit. If the scope changes, we tell you before the invoice does."],
  ["If it won't save time, we won't build it.", "Every item on the plan has an hours-per-week figure next to it. No figure, no build."],
  ["Custom builds are yours.", "On a done-for-you project, we build in your accounts and document it. If we part ways, it keeps running. Fieldwork tools stop when you cancel them."],
  ["A person answers your email.", "We read every email ourselves and aim to reply within two business days, not through a ticket queue."],
];

export default function HowWeWork() {
  return (
    <div data-testid="how-we-work-page">
      <PageHero n="03" label="How we work" testid="how-hero"
        title={<>Measure it. Fix it. <em className="font-normal">Prove it.</em></>}
        intro="We've run dispatch desks and chased invoices ourselves. The method is boring on purpose: find where the hours go, fix the worst first, report what changed." />

      <section className="wrap" data-testid="how-phases">
        {PHASES.map((p) => (
          <div key={p.n} className="grid grid-cols-1 md:grid-cols-12 gap-4 md:gap-8 py-10 sm:py-14 border-t border-ink" data-testid={`phase-${p.n}`}>
            <p className="md:col-span-2 figure text-6xl sm:text-7xl text-vermilion leading-none">{p.n}</p>
            <div className="md:col-span-4">
              <h2 className="display text-4xl sm:text-5xl font-medium">{p.name}</h2>
              <p className="kicker mt-2">{p.when}</p>
            </div>
            <p className="md:col-span-6 text-base sm:text-lg leading-relaxed text-ink-2">{p.body}</p>
          </div>
        ))}
      </section>

      <section className="wrap mt-16 sm:mt-24">
        <div className="border border-ink overflow-hidden aspect-[16/9] sm:aspect-[21/9]">
          <img src={IMG.workspace} width={1264} height={848} loading="lazy" decoding="async" alt="A notebook, coffee mug and folders on a wooden table, with a hand holding a pen" className="photo w-full h-full object-cover" />
        </div>
        <p className="mt-3 font-mono text-[11px] uppercase tracking-[0.14em] text-ink-2">Fig. 2: Week one. We start from how the work gets done today.</p>
      </section>

      <section className="wrap mt-24" data-testid="how-principles">
        <SectionHead n="04" label="House rules" title="What you can hold us to." />
        <div className="mt-12 grid grid-cols-1 md:grid-cols-2 border-t border-rule">
          {PRINCIPLES.map(([t, b], i) => (
            <div key={t} className={`py-8 border-b border-rule ${i % 2 ? "md:pl-8 md:border-l" : "md:pr-8"}`}>
              <p className="display text-2xl sm:text-3xl font-medium">{t}</p>
              <p className="mt-3 text-ink-2 leading-relaxed">{b}</p>
            </div>
          ))}
        </div>
        <div className="mt-12 flex flex-col sm:flex-row gap-3">
          <Link to="/audit" className="btn-accent" data-testid="how-audit-cta">Start with the free audit</Link>
          <BookCall className="btn-line" testid="how-contact-cta">Book a 20-minute discovery call</BookCall>
        </div>
      </section>
    </div>
  );
}
