import { Fragment } from "react";
import { Link } from "react-router-dom";
import { Plus } from "lucide-react";

const LINK = /\[([^\]]+)\]\(([^)]+)\)/g;

const Rich = ({ text }) => {
  const out = [];
  let last = 0;
  for (const m of text.matchAll(LINK)) {
    out.push(text.slice(last, m.index));
    out.push(<Link key={m.index} to={m[2]} className="link-u text-ink">{m[1]}</Link>);
    last = m.index + m[0].length;
  }
  out.push(text.slice(last));
  return out.map((p, i) => <Fragment key={i}>{p}</Fragment>);
};

const Para = ({ p }) => (Array.isArray(p)
  ? <ul className="border-t border-rule">{p.map((row) => <li key={row} className="py-2 border-b border-rule font-mono text-[13px] sm:text-sm">{row}</li>)}</ul>
  : <p><Rich text={p} /></p>);

export const FaqItem = ({ item, open, onToggle }) => (
  <li id={item.slug} className="border-b border-rule scroll-mt-28" data-testid={`faq-item-${item.slug}`}>
    <h3>
      <button type="button" onClick={onToggle} aria-expanded={!!open} aria-controls={`${item.slug}-panel`} id={`${item.slug}-q`}
        className="group w-full flex items-start justify-between gap-4 py-5 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-vermilion"
        data-testid={`faq-toggle-${item.slug}`}>
        <span className="text-lg sm:text-xl font-semibold leading-snug group-hover:text-vermilion transition-colors duration-200">{item.q}</span>
        <Plus size={20} aria-hidden="true" className={`mt-1 shrink-0 transition-transform duration-300 ${open ? "rotate-45 text-vermilion" : ""}`} />
      </button>
    </h3>
    <div id={`${item.slug}-panel`} role="region" aria-labelledby={`${item.slug}-q`} hidden={!open}
      className="pb-6 pr-2 sm:pr-10 space-y-3 text-[15px] sm:text-base leading-relaxed text-ink-2 max-w-3xl break-words" data-testid={`faq-answer-${item.slug}`}>
      {item.a.map((p, i) => <Para key={i} p={p} />)}
      <a href={`#${item.slug}`} className="inline-block font-mono text-[11px] uppercase tracking-[0.14em] text-ink-3 hover:text-vermilion" data-testid={`faq-permalink-${item.slug}`}>Link to this answer</a>
    </div>
  </li>
);
