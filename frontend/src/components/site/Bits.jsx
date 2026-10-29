import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { http } from "@/lib/api";

export const SectionHead = ({ n, label, title, children, testid }) => (
  <div className="grid grid-cols-1 md:grid-cols-12 gap-6 md:gap-8 pt-6 rule-ink" data-testid={testid}>
    <div className="md:col-span-3">
      <p className="kicker-accent">§ {n}</p>
      <p className="kicker mt-1">{label}</p>
    </div>
    <div className="md:col-span-9">
      <h2 className="display text-4xl sm:text-5xl lg:text-[64px] font-medium">{title}</h2>
      {children && <div className="mt-5 max-w-2xl text-base sm:text-lg leading-relaxed text-ink-2">{children}</div>}
    </div>
  </div>
);

export const PageHero = ({ n, label, title, intro, aside, testid }) => (
  <section className="wrap pt-12 sm:pt-16 pb-14 sm:pb-20" data-testid={testid}>
    <div className="flex items-center justify-between kicker pb-4 border-b border-rule rise">
      <span><span className="text-vermilion">No. {n}</span> &nbsp;/&nbsp; {label}</span>
      <span className="hidden sm:inline">Fieldwork</span>
    </div>
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-12 mt-10">
      <h1 className="lg:col-span-8 display text-5xl sm:text-6xl lg:text-[88px] font-medium rise d1">{title}</h1>
      <div className="lg:col-span-4 lg:pt-4 rise d2">
        <p className="text-base sm:text-lg leading-relaxed text-ink-2">{intro}</p>
        {aside}
      </div>
    </div>
  </section>
);

export const PullQuote = ({ children, cite, testid }) => (
  <figure className="border-l-2 border-vermilion pl-6 sm:pl-8" data-testid={testid}>
    <blockquote className="display italic text-3xl sm:text-4xl lg:text-5xl font-light leading-[1.1]">“{children}”</blockquote>
    {cite && <figcaption className="kicker mt-5">— {cite}</figcaption>}
  </figure>
);

export const SampleReportButton = ({ className = "btn-line", testid = "sample-report-link", children = "See a sample report" }) => {
  const nav = useNavigate();
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    try {
      const { data } = await http.get("/reports/sample");
      nav(data.url_path);
    } catch {
      toast("The sample report is being printed. Give it a minute and try again.");
    } finally {
      setBusy(false);
    }
  };
  return <button onClick={go} disabled={busy} className={className} data-testid={testid}>{busy ? "Opening…" : children}</button>;
};
