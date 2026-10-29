import { Fragment } from "react";
import { Link } from "react-router-dom";
import { LEGAL } from "@/lib/config";
import { PRIVACY, TERMS } from "@/lib/legalText";

const Fill = ({ k }) => {
  const v = LEGAL[k];
  if (!v.startsWith("[")) return v;
  return <mark className="bg-vermilion/10 text-vermilion-dark px-1 font-mono text-[0.9em]" data-testid={`legal-placeholder-${k}`}>{v}</mark>;
};

const Text = ({ s }) => s.split(/(\{\w+\})/).map((part, i) => {
  const m = part.match(/^\{(\w+)\}$/);
  return <Fragment key={i}>{m ? <Fill k={m[1]} /> : part}</Fragment>;
});

const Doc = ({ n, label, title, intro, sections, testid, other }) => (
  <article className="wrap pt-12 sm:pt-16" data-testid={testid}>
    <div className="flex items-center justify-between kicker pb-4 border-b border-rule">
      <span><span className="text-vermilion">No. {n}</span> &nbsp;/&nbsp; {label}</span>
      <span data-testid="legal-updated">Last updated: <Fill k="date" /></span>
    </div>
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-12 mt-10">
      <header className="lg:col-span-4">
        <h1 className="display text-5xl sm:text-6xl">{title}</h1>
        <p className="mt-6 text-ink-2 leading-relaxed"><Text s={intro} /></p>
        <nav className="mt-8 hidden lg:block lg:sticky lg:top-24" aria-label="Sections">
          <ol className="space-y-2 font-mono text-[12px] text-ink-2">
            {sections.map(([h], i) => <li key={h}><a href={`#s${i + 1}`} className="link-u">{String(i + 1).padStart(2, "0")} {h}</a></li>)}
          </ol>
          <Link to={other[0]} className="btn-line mt-8" data-testid="legal-other-link">{other[1]}</Link>
        </nav>
      </header>
      <div className="lg:col-span-7 lg:col-start-6 max-w-[68ch]">
        {sections.map(([h, paras], i) => (
          <section key={h} id={`s${i + 1}`} className="py-8 border-t border-rule first:border-ink scroll-mt-24">
            <h2 className="display text-2xl sm:text-3xl"><span className="figure text-vermilion text-base mr-3">{String(i + 1).padStart(2, "0")}</span>{h}</h2>
            {paras.map((p) => Array.isArray(p)
              ? <ul key={p[0]} className="mt-4 space-y-2 list-disc pl-5 text-ink-2 leading-relaxed">{p.map((li) => <li key={li}><Text s={li} /></li>)}</ul>
              : <p key={p} className="mt-4 text-ink-2 leading-relaxed"><Text s={p} /></p>)}
          </section>
        ))}
      </div>
    </div>
  </article>
);

export function Privacy() {
  return <Doc n="11" label="Privacy" title="Privacy Policy" testid="privacy-page" other={["/terms", "Read the Terms"]} {...PRIVACY} />;
}

export function Terms() {
  return <Doc n="12" label="Terms" title="Terms of Service" testid="terms-page" other={["/privacy", "Read the Privacy Policy"]} {...TERMS} />;
}
