import { useEffect } from "react";
import { Link, useLocation } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { SERVICES, IMG } from "@/lib/content";
import { PageHero, PullQuote } from "@/components/site/Bits";

const ServiceRow = ({ s, i }) => (
  <article id={s.slug} className="scroll-mt-24 grid grid-cols-1 md:grid-cols-12 gap-6 md:gap-8 py-12 sm:py-16 border-t border-ink" data-testid={`service-${s.slug}`}>
    <div className="md:col-span-1 figure text-sm text-vermilion">{String(i + 1).padStart(2, "0")}</div>
    <div className="md:col-span-5">
      <h2 className="display text-5xl sm:text-6xl font-medium" data-testid={`service-${s.slug}-name`}>{s.name}</h2>
      <p className="mt-4 display italic text-2xl text-ink-2 font-light leading-snug">{s.line}</p>
    </div>
    <div className="md:col-span-6">
      <p className="text-base sm:text-lg leading-relaxed" data-testid={`service-${s.slug}-description`}>{s.body}</p>
      <p className="kicker mt-8 mb-3">What you get</p>
      <ul className="border-t border-rule">
        {s.gets.map((g) => (
          <li key={g} className="py-3 border-b border-rule flex gap-3 text-[15px]"><span className="text-vermilion font-mono">·</span>{g}</li>
        ))}
      </ul>
      <p className="mt-5 font-mono text-xs uppercase tracking-[0.14em] text-ink-2">Typical: <span className="text-ink">{s.result}</span></p>
    </div>
  </article>
);

export default function Services() {
  const { hash } = useLocation();
  useEffect(() => {
    if (hash) setTimeout(() => document.querySelector(hash)?.scrollIntoView({ behavior: "smooth" }), 50);
  }, [hash]);

  return (
    <div data-testid="services-page">
      <PageHero n="02" label="Services" testid="services-hero"
        title={<>Four service lines. One goal: fewer hours on <em className="font-normal">busywork.</em></>}
        intro="Pick one, or let the audit pick for you. Every engagement starts with a number: how many hours a week this will give back, and what that's worth." />
      <section className="wrap">
        {SERVICES.map((s, i) => <ServiceRow key={s.slug} s={s} i={i} />)}
      </section>
      <section className="wrap mt-16 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center" data-testid="services-quote">
        <div className="lg:col-span-7">
          <PullQuote cite="Our rule of thumb">If it can't be explained on one page and measured in hours, we don't build it.</PullQuote>
          <Link to="/audit" className="btn-accent mt-10" data-testid="services-audit-cta">Find out which one you need <ArrowRight size={16} /></Link>
        </div>
        <div className="lg:col-span-5 border border-ink overflow-hidden aspect-[4/3]">
          <img src={IMG.desk} width={1264} height={848} loading="lazy" decoding="async" alt="A desk with a delivery schedule, a calculator and an invoices binder" className="photo w-full h-full object-cover" />
        </div>
      </section>
    </div>
  );
}
