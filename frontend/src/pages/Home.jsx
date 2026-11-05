import { Link } from "react-router-dom";
import { BookCall } from "@/components/site/BookCall";
import { TrialCta } from "@/components/site/TrialCta";
import { ArrowRight } from "lucide-react";
import { IMG, SERVICES, PHASES } from "@/lib/content";
import { SectionHead, PullQuote, SampleReportButton } from "@/components/site/Bits";
import { RoiCalculator } from "@/components/site/RoiCalculator";
import { ContactForm } from "@/components/site/ContactForm";
import { PhoneLink, EmailLink } from "@/components/site/ContactLinks";
import { ProblemTable } from "@/components/site/ProblemTable";

const BENCH = [
  ["80%", "of data entry and re-keying"],
  ["75%", "of scheduling back-and-forth"],
  ["70%", "of invoicing and payment chasing"],
  ["60%", "of first replies to new leads"],
];

const Hero = () => (
  <section className="wrap pt-10 sm:pt-14 pb-16" data-testid="home-hero">
    <div className="flex items-center justify-between kicker pb-4 border-b border-rule rise">
      <span><span className="text-vermilion">Issue 01</span> &nbsp;/&nbsp; Operations, honestly costed</span>
      <span className="hidden md:inline">For businesses of 3 to 300 people</span>
    </div>
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-12 mt-10 lg:mt-14">
      <div className="lg:col-span-7 flex flex-col">
        <h1 className="display text-[52px] sm:text-7xl lg:text-[104px] font-medium rise d1" data-testid="home-hero-title">
          Your best people are <em className="font-normal">retyping</em> invoices<span className="text-vermilion">.</span>
        </h1>
        <p className="mt-8 max-w-xl text-lg sm:text-xl leading-relaxed text-ink-2 rise d2">
          Fieldwork finds the hours your team loses to copy-paste, chasing and re-keying, puts a dollar figure on each one, then fixes them with ready-made tools you switch on, or a custom project we build for you.
        </p>
        <div className="mt-10 flex flex-col sm:flex-row gap-3 rise d3">
          <Link to="/audit" className="btn-accent" data-testid="home-hero-audit-cta">Run the free audit <ArrowRight size={16} /></Link>
          <SampleReportButton testid="home-hero-sample-report" />
        </div>
        <p className="mt-4 font-mono text-xs text-ink-3 rise d4">About ten minutes. You see the math before you talk to anyone.</p>
        <p className="mt-3 text-sm text-ink-2 rise d4" data-testid="home-hero-phone">Rather talk? Call <PhoneLink testid="home-hero-phone-link" icon={false} className="link-u font-semibold text-ink" /></p>
        <TrialCta testid="home-trial" className="mt-8 pt-6 border-t border-rule rise d4" />
      </div>
      <figure className="lg:col-span-5 rise d2">
        <div className="group overflow-hidden border border-ink aspect-[4/5]">
          <img src={IMG.workshop} width={848} height={1264} fetchPriority="high" decoding="async" alt="Workshop owner doing paperwork at her bench" className="photo img-zoom w-full h-full object-cover" />
        </div>
        <figcaption className="mt-3 flex justify-between gap-4 font-mono text-[11px] uppercase tracking-[0.14em] text-ink-2">
          <span>Fig. 1: Friday, 4:40 p.m. The invoices still aren't out.</span><span className="text-vermilion shrink-0">p. 01</span>
        </figcaption>
      </figure>
    </div>
  </section>
);

const Benchmarks = () => (
  <section className="border-y border-ink bg-sheet" data-testid="home-benchmarks">
    <div className="wrap grid grid-cols-2 lg:grid-cols-4">
      {BENCH.map(([fig, txt], i) => (
        <div key={fig} className={`py-8 sm:py-10 pr-4 ${i % 2 ? "pl-4 sm:pl-6 border-l border-rule" : ""} ${i === 2 ? "lg:pl-6 lg:border-l border-t lg:border-t-0 border-rule" : ""} ${i === 3 ? "border-t lg:border-t-0 border-rule" : ""}`}>
          <p className="figure text-4xl sm:text-5xl lg:text-6xl" data-testid={`benchmark-${i}`}>{fig}</p>
          <p className="mt-2 text-sm text-ink-2">{txt}</p>
        </div>
      ))}
    </div>
    <p className="wrap pb-5 -mt-1 font-mono text-[11px] text-ink-3">Planning estimates, not results: the share of each task we assume can be automated. The audit uses the same figures, and your results will vary.</p>
  </section>
);

const Problems = () => (
  <section className="wrap mt-24 sm:mt-32" data-testid="home-problems-section">
    <SectionHead n="01" label="Problems we solve" title="Sound familiar?">
      Find the sentence you've said this week. That's the tool that fixes it.
    </SectionHead>
    <ProblemTable prefix="home" />
  </section>
);

const ServiceIndex = () => (
  <section className="wrap mt-24 sm:mt-32" data-testid="home-services">
    <SectionHead n="02" label="What we do" title={<>Four ways we give a team its week back.</>} />
    <ol className="mt-12 border-t border-rule">
      {SERVICES.map((s, i) => (
        <li key={s.slug}>
          <Link to={`/services#${s.slug}`} className="group grid grid-cols-12 gap-4 py-6 sm:py-7 border-b border-rule items-baseline" data-testid={`home-service-${s.slug}`}>
            <span className="col-span-2 sm:col-span-1 figure text-sm text-vermilion">{String(i + 1).padStart(2, "0")}</span>
            <span className="col-span-10 sm:col-span-4 display text-3xl sm:text-4xl font-medium transition-colors duration-200 group-hover:text-vermilion">{s.name}</span>
            <span className="col-span-12 sm:col-span-6 sm:col-start-6 text-ink-2 text-base">{s.line}</span>
            <ArrowRight className="hidden sm:block col-span-1 justify-self-end transition-transform duration-200 group-hover:translate-x-1" size={20} />
          </Link>
        </li>
      ))}
    </ol>
  </section>
);

const Quote = () => (
  <section className="wrap mt-24 sm:mt-32 grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-12 items-end" data-testid="home-quote">
    <figure className="lg:col-span-4 group overflow-hidden border border-ink aspect-[3/4] max-w-sm">
      <img src={IMG.dock} width={848} height={1264} loading="lazy" decoding="async" alt="Operations manager on a loading dock" className="photo img-zoom w-full h-full object-cover" />
    </figure>
    <div className="lg:col-span-8 lg:pb-6">
      <PullQuote cite="Our view">
        Nobody needs a robot. They need the order sheet to stop being retyped three times before lunch.
      </PullQuote>
      <p className="mt-8 max-w-xl text-ink-2 leading-relaxed">
        Most of what we do is unglamorous: an invoice reminder that goes out 7 days after the due date, a website form that drops new leads into your follow-up list, a report that's in your inbox on Monday at 8. It's also where the hours are.
      </p>
    </div>
  </section>
);

const CalcTeaser = () => (
  <section className="wrap mt-24 sm:mt-32" data-testid="home-roi">
    <SectionHead n="03" label="Back-of-envelope" title="Run your own numbers.">
      Five sliders. No email, no button. Move them and watch the hours and dollars change.
    </SectionHead>
    <div className="mt-12"><RoiCalculator testid="home-roi-calculator" /></div>
    <Link to="/roi-calculator" className="inline-flex items-center gap-2 mt-5 font-medium link-u" data-testid="home-roi-link">Open the full calculator <ArrowRight size={16} /></Link>
  </section>
);

const Method = () => (
  <section className="wrap mt-24 sm:mt-32" data-testid="home-method">
    <SectionHead n="04" label="How we work" title="Four steps. No mystery." />
    <div className="mt-12 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 border-t border-ink">
      {PHASES.map((p, i) => (
        <div key={p.n} className={`pt-6 pb-8 sm:pr-6 ${i ? "lg:pl-6 lg:border-l border-rule" : ""} ${i % 2 ? "sm:pl-6 sm:border-l border-rule" : ""} border-b sm:border-b-0 border-rule`}>
          <p className="figure text-5xl text-vermilion">{p.n}</p>
          <p className="display text-3xl mt-4 font-medium">{p.name}</p>
          <p className="kicker mt-1">{p.when}</p>
          <p className="mt-4 text-sm leading-relaxed text-ink-2">{p.body}</p>
        </div>
      ))}
    </div>
    <Link to="/how-we-work" className="inline-flex items-center gap-2 mt-6 font-medium link-u" data-testid="home-method-link">The longer version <ArrowRight size={16} /></Link>
  </section>
);

const Closing = () => (
  <section className="wrap mt-24 sm:mt-32" data-testid="home-closing">
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 border border-ink bg-sheet">
      <div className="lg:col-span-7 p-6 sm:p-10 lg:p-14">
        <p className="kicker-accent">The free audit</p>
        <h2 className="display text-4xl sm:text-5xl lg:text-6xl mt-4 font-medium">Ten questions. A report with real numbers and a 90-day plan.</h2>
        <p className="mt-6 text-ink-2 max-w-lg leading-relaxed">Tell us how your week actually goes. We'll show you which jobs are worth automating, what each one is worth, and the order we'd do them in.</p>
        <div className="mt-8 flex flex-col sm:flex-row gap-3">
          <Link to="/audit" className="btn-accent" data-testid="home-closing-audit-cta">Start the audit</Link>
          <BookCall className="btn-line" testid="home-closing-contact-cta">Book a 20-minute discovery call</BookCall>
        </div>
      </div>
      <div className="lg:col-span-5 group overflow-hidden border-t lg:border-t-0 lg:border-l border-ink min-h-[260px]">
        <img src={IMG.filing} width={1264} height={848} loading="lazy" decoding="async" alt="A hand lifting a folder out of a full filing cabinet drawer" className="photo img-zoom w-full h-full object-cover" />
      </div>
    </div>
  </section>
);

const HomeContact = () => (
  <section className="wrap mt-24 sm:mt-32" data-testid="home-contact">
    <SectionHead n="05" label="Contact" title="Tell us what's eating your week.">
      We read every message ourselves and aim to reply within two business days.
    </SectionHead>
    <div className="mt-12 grid grid-cols-1 lg:grid-cols-12 gap-12">
      <div className="lg:col-span-7"><ContactForm prefix="home-contact" short /></div>
      <aside className="lg:col-span-4 lg:col-start-9 border-t border-ink pt-6" data-testid="home-contact-aside">
        <p className="kicker-accent">Call or email</p>
        <div className="mt-4 flex flex-col gap-3 text-lg font-medium">
          <PhoneLink testid="home-contact-phone-link" className="link-u w-fit" />
          <EmailLink testid="home-contact-email-link" className="link-u w-fit" />
        </div>
        <div className="mt-8"><BookCall className="btn-ink" testid="home-contact-book-call">Book a 20-minute discovery call</BookCall></div>
      </aside>
    </div>
  </section>
);

export default function Home() {
  return (
    <div data-testid="home-page">
      <Hero />
      <Benchmarks />
      <Problems />
      <ServiceIndex />
      <Quote />
      <CalcTeaser />
      <Method />
      <Closing />
      <HomeContact />
    </div>
  );
}
