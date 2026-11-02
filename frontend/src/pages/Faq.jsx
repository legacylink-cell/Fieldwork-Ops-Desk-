import { useEffect, useMemo, useState } from "react";
import { useLocation } from "react-router-dom";
import { Search } from "lucide-react";
import { http } from "@/lib/api";
import { PageHero } from "@/components/site/Bits";
import { BookCall } from "@/components/site/BookCall";
import { FaqItem } from "@/components/site/FaqItem";
import { buildFaq } from "@/lib/faq";
import { preloaded } from "@/lib/preload";

const useLive = () => {
  const [live, setLive] = useState(() => ({ tools: preloaded("/tools/catalog") || null, rules: preloaded("/tools/pricing-rules") || null }));
  useEffect(() => {
    Promise.all([http.get("/tools/catalog"), http.get("/tools/pricing-rules")])
      .then(([c, r]) => setLive({ tools: c.data, rules: r.data })).catch(() => {});
  }, []);
  return live;
};

const SearchBox = ({ q, setQ }) => (
  <label className="flex items-center gap-3 border-b-2 border-ink pb-3 focus-within:border-vermilion transition-colors duration-200">
    <Search size={18} className="shrink-0 text-ink-2" aria-hidden="true" />
    <span className="sr-only">Search the questions</span>
    <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search: trial, invoice, forwarding"
      className="w-full min-w-0 bg-transparent outline-none text-base sm:text-lg placeholder:text-ink-3" data-testid="faq-search-input" />
  </label>
);

const SectionIndex = ({ sections }) => (
  <nav aria-label="FAQ sections" className="lg:sticky lg:top-28" data-testid="faq-section-index">
    <p className="kicker mb-4">Sections</p>
    <ol className="space-y-2 text-sm">
      {sections.map((s, i) => (
        <li key={s.id}><a href={`#${s.id}`} className="link-u text-ink-2 hover:text-ink" data-testid={`faq-index-${s.id}`}>
          <span className="figure text-vermilion mr-2">{String(i + 1).padStart(2, "0")}</span>{s.title}</a></li>
      ))}
    </ol>
  </nav>
);

export default function Faq() {
  const live = useLive();
  const sections = useMemo(() => buildFaq(live), [live]);
  const { hash } = useLocation();
  const [open, setOpen] = useState(() => new Set());
  const [q, setQ] = useState("");

  useEffect(() => {
    const slug = decodeURIComponent(hash.slice(1));
    if (!slug) return;
    const isItem = sections.some((s) => s.items.some((i) => i.slug === slug));
    if (isItem) setOpen((o) => new Set(o).add(slug));
    requestAnimationFrame(() => document.getElementById(slug)?.scrollIntoView({ block: "start" }));
  }, [hash, sections.length]); // eslint-disable-line react-hooks/exhaustive-deps

  const toggle = (slug) => setOpen((o) => {
    const n = new Set(o);
    if (n.has(slug)) n.delete(slug); else { n.add(slug); window.history.replaceState(null, "", `#${slug}`); }
    return n;
  });

  const term = q.trim().toLowerCase();
  const shown = sections.map((s) => ({ ...s, items: term ? s.items.filter((i) => i.search.includes(term)) : s.items })).filter((s) => s.items.length);

  return (
    <div data-testid="faq-page">
      <PageHero n="08" label="FAQ" testid="faq-hero"
        title={<>Questions, <em className="font-normal">answered.</em></>}
        intro="Straight answers about what Fieldwork does, what it costs, how each tool connects to the way you already work, and what it doesn't do." />

      <section className="wrap pb-20 sm:pb-28 grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14">
        <aside className="lg:col-span-3 hidden lg:block"><SectionIndex sections={sections} /></aside>
        <div className="lg:col-span-9 min-w-0">
          <SearchBox q={q} setQ={setQ} />
          {term && <p className="mt-3 font-mono text-xs uppercase tracking-[0.14em] text-ink-3" aria-live="polite" data-testid="faq-search-count">
            {shown.reduce((n, s) => n + s.items.length, 0)} matching</p>}
          {shown.length === 0 && <p className="mt-10 border-l-4 border-vermilion pl-5 text-lg" role="status" data-testid="faq-search-empty">
            No questions match that. Ask us at <a href="mailto:hello@fieldworkopsdesk.com" className="link-u">hello@fieldworkopsdesk.com</a>.</p>}
          {shown.map((s) => (
            <section key={s.id} id={s.id} className="mt-14 first-of-type:mt-10 scroll-mt-28" aria-labelledby={`${s.id}-title`} data-testid={`faq-section-${s.id}`}>
              <div className="flex items-baseline gap-4 border-b border-ink pb-3">
                <span className="figure text-sm text-vermilion">{String(sections.findIndex((x) => x.id === s.id) + 1).padStart(2, "0")}</span>
                <h2 id={`${s.id}-title`} className="display text-3xl sm:text-4xl">{s.title}</h2>
              </div>
              <ul>{s.items.map((it) => <FaqItem key={it.slug} item={it} open={term ? !open.has(it.slug) : open.has(it.slug)} onToggle={() => toggle(it.slug)} />)}</ul>
            </section>
          ))}

          <div className="mt-20 border-t-2 border-ink pt-10 flex flex-col sm:flex-row sm:items-end justify-between gap-6" data-testid="faq-closing">
            <div>
              <h2 className="display text-4xl sm:text-5xl">Still have a question?</h2>
              <p className="mt-3 text-ink-2 max-w-md">Book a 20-minute discovery call and ask us directly, or email hello@fieldworkopsdesk.com.</p>
            </div>
            <BookCall className="btn-accent shrink-0" testid="faq-book-call" faq={false}>Book a 20-minute discovery call</BookCall>
          </div>
        </div>
      </section>
    </div>
  );
}
