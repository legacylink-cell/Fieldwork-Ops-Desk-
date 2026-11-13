import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import { Link2, Printer } from "lucide-react";
import { http, money, num } from "@/lib/api";
import { BookCall } from "@/components/site/BookCall";
import { PullQuote, SectionHead } from "@/components/site/Bits";
import { BigFigures, OpportunityList, MathTable, Roadmap, CostSection } from "@/components/report/ReportParts";

const fmtDate = (iso) => new Date(iso).toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" });

const Masthead = ({ r }) => (
  <header className="pt-10 sm:pt-14">
    <div className="flex flex-wrap items-center justify-between gap-3 kicker pb-4 border-b border-rule">
      <span><span className="text-vermilion">Automation audit</span> &nbsp;/&nbsp; Ref. <span className="text-ink normal-case tracking-normal" data-testid="report-id">{r.id}</span></span>
      <span>{fmtDate(r.created_at)}</span>
    </div>
    <p className="kicker mt-10">Prepared for <span className="text-ink" data-testid="report-company">{r.company_name || "your business"}</span>{r.sample && <span className="text-vermilion"> · Sample report</span>}</p>
    <h1 className="display text-4xl sm:text-6xl lg:text-[80px] mt-4 font-medium max-w-5xl" data-testid="report-headline">{r.headline}</h1>
    <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3">
      <span className="inline-flex items-center gap-2 border border-ink px-3 py-1.5 font-mono text-[11px] uppercase tracking-[0.14em]" data-testid="report-model-used">
        Model used: <span className="text-vermilion">{r.model_label}</span>
      </span>
      {r.website?.read && <span className="font-mono text-[11px] uppercase tracking-[0.14em] text-ink-2" data-testid="report-website-read">Website read: {r.website.url}</span>}
    </div>
    {r.website?.note && (
      <p className="mt-6 border-l-2 border-vermilion pl-4 py-1 text-ink" data-testid="report-website-note">{r.website.note}</p>
    )}
  </header>
);

const Actions = () => {
  const copy = async () => {
    try { await navigator.clipboard.writeText(window.location.href); toast("Link copied. Anyone with it can read this report."); }
    catch { toast("Copy the address from your browser bar to share this report."); }
  };
  return (
    <div className="flex flex-col sm:flex-row gap-3 no-print">
      <button onClick={copy} className="btn-line" data-testid="report-copy-link-button"><Link2 size={16} /> Copy link</button>
      <button onClick={() => window.print()} className="btn-line" data-testid="report-print-button"><Printer size={16} /> Print / save PDF</button>
    </div>
  );
};

const NotPrioritised = ({ items }) => !items?.length ? null : (
  <div className="mt-8 font-mono text-[12px] text-ink-2" data-testid="report-not-prioritised">
    Left off the plan for now (not counted in the totals): {items.map((i) => `${i.label} (${num(i.hours_week, 2)} h/wk, ${money(i.annual_usd)}/yr)`).join("; ")}.
  </div>
);

const ReportBody = ({ r }) => (
  <article className="wrap pb-10" data-testid="report-page">
    <Masthead r={r} />
    <div className="mt-12"><BigFigures r={r} /></div>
    <section className="mt-14 grid grid-cols-1 lg:grid-cols-12 gap-10" data-testid="report-summary">
      <div className="lg:col-span-7 space-y-5 text-base sm:text-lg leading-relaxed">
        {r.summary.split(/\n\n+/).map((p, i) => <p key={i}>{p}</p>)}
      </div>
      {r.pull_quote && <div className="lg:col-span-5"><PullQuote testid="report-pull-quote">{r.pull_quote}</PullQuote></div>}
    </section>

    <section className="mt-20">
      <SectionHead n="01" label="Opportunities, ranked" title="What we'd automate, in order." />
      <div className="mt-10"><OpportunityList opps={r.opportunities} /></div>
    </section>

    <section className="mt-20">
      <SectionHead n="02" label="The math" title="Every figure, worked out.">
        {r.totals.formula} Automation rates are our planning estimates for each kind of task, not measured results. All figures are estimates.
      </SectionHead>
      <div className="mt-10"><MathTable r={r} /></div>
      <NotPrioritised items={r.not_prioritised} />
    </section>

    {r.costs && (
      <section className="mt-20">
        <SectionHead n="03" label="What it would cost" title="The price, next to the savings.">
          Today's prices for the tool behind each task above. Setup is free if you do it yourself; done-for-you setup is optional and charged once with the first month. All figures are estimates.
        </SectionHead>
        <div className="mt-10"><CostSection c={r.costs} /></div>
      </section>
    )}

    <section className="mt-20">
      <SectionHead n={r.costs ? "04" : "03"} label="The plan" title="Your 30 / 60 / 90 days." />
      <div className="mt-10"><Roadmap rm={r.roadmap} /></div>
    </section>

    <section className="mt-20 border border-ink bg-ink text-paper p-6 sm:p-10 lg:p-14 grid grid-cols-1 lg:grid-cols-12 gap-8 items-end no-print">
      <div className="lg:col-span-8">
        <p className="kicker !text-vermilion-bright">Next step</p>
        <p className="display text-3xl sm:text-5xl mt-3 font-medium">Want us to tighten these numbers and quote the build?</p>
      </div>
      <div className="lg:col-span-4 flex flex-col gap-3">
        <BookCall fromAudit className="btn-accent" testid="report-book-discovery-call">Book a 20-minute discovery call</BookCall>
        <Link to="/audit" className="btn-line !border-paper !text-paper hover:!bg-paper hover:!text-ink" data-testid="report-new-audit">Run another audit</Link>
      </div>
    </section>
    <div className="mt-10"><Actions /></div>
  </article>
);

export default function Report() {
  const { id } = useParams();
  const nav = useNavigate();
  const [r, setR] = useState(null);
  const [state, setState] = useState("loading");
  useEffect(() => {
    setState("loading");
    if (id === "sample") {
      http.get("/reports/sample").then(({ data }) => nav(data.url_path, { replace: true })).catch(() => setState("missing"));
      return;
    }
    http.get(`/reports/${encodeURIComponent(id)}`)
      .then(({ data }) => {
        if (data?.summary && data?.totals) {
          setR(data); setState("ok");
          document.title = `${(data.company_name || "Your").slice(0, 30)} automation audit | Fieldwork`;
        } else setState("missing");
      })
      .catch(() => setState("missing"));
  }, [id, nav]);

  if (state === "loading") return <div className="wrap py-24 kicker" data-testid="report-loading">Opening report…</div>;
  if (state === "missing") return (
    <div className="wrap py-24" data-testid="report-not-found">
      <p className="kicker-accent">Not found</p>
      <h1 className="display text-5xl mt-4 font-medium">We can't find a report at this address.</h1>
      <Link to="/audit" className="btn-ink mt-8" data-testid="report-not-found-audit">Run a new audit</Link>
    </div>
  );
  return <ReportBody r={r} />;
}
