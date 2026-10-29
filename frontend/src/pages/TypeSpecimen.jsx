import { useEffect } from "react";
import { SERVICES } from "@/lib/content";

const FONTS = [
  { slug: "zodiak", name: "Zodiak", family: "'Zodiak', Georgia, serif", weight: 500,
    note: "Sharp, high-contrast serif with a confident editorial voice. Full range of weights and true italics.",
    href: "https://api.fontshare.com/v2/css?f[]=zodiak@1,2&display=swap" },
  { slug: "boska", name: "Boska", family: "'Boska', Georgia, serif", weight: 500,
    note: "Calligraphic serif with lively italics. Warmer and more literary; reads like a magazine feature.",
    href: "https://api.fontshare.com/v2/css?f[]=boska@300,400,500,700,300i,400i,500i,700i&display=swap" },
  { slug: "gambarino", name: "Gambarino", family: "'Gambarino', Georgia, serif", weight: 400, live: true, single: true,
    note: "Soft, rounded display serif in a single weight. Quiet and distinctive. This is what the site uses now, at one weight with no faked bold or italic." },
  { slug: "clash", name: "Clash Display", family: "'Clash Display', 'Schibsted Grotesk', sans-serif", weight: 600,
    note: "Tight grotesk display face. The biggest change: more poster than magazine, with no true italic.",
    href: "https://api.fontshare.com/v2/css?f[]=clash-display@300,400,500,600,700&display=swap" },
  { slug: "fraunces", name: "Fraunces", family: "'Fraunces', Georgia, serif", weight: 500, previous: true,
    note: "The previous headline font, shown for reference. Soft, old-style serif with wide italics.",
    href: "https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,300..800;1,9..144,300..800&display=swap" },
];

const useHead = () => {
  useEffect(() => {
    const links = FONTS.filter((f) => f.href).map((f) => Object.assign(document.createElement("link"), { rel: "stylesheet", href: f.href }));
    document.head.append(...links);
    return () => links.forEach((l) => l.remove());
  }, []);
};

const MiniHero = ({ f }) => {
  const h = { fontFamily: f.family, fontWeight: f.weight, ...(f.single ? { fontSynthesis: "none" } : {}) };
  const em = f.single ? { fontStyle: "normal", color: "#BF3A1D" } : { fontWeight: 400 };
  const quote = f.single ? { ...h } : { ...h, fontStyle: "italic", fontWeight: 400 };
  const svc = SERVICES[1];
  return (
    <div className="type-sample border border-ink bg-paper overflow-hidden" data-testid={`type-hero-${f.slug}`}>
      <div className="flex items-center justify-between gap-4 border-b border-ink px-4 sm:px-8 h-14">
        <span className="flex items-center gap-2 text-2xl" style={{ ...h, fontWeight: f.single ? 400 : 600 }}><i className="inline-block w-2.5 h-2.5 bg-vermilion" />Fieldwork</span>
        <span className="hidden md:flex gap-6 text-sm text-ink-2"><span>Services</span><span>How we work</span><span>Pricing</span><span>About</span></span>
        <span className="text-xs sm:text-sm border border-ink px-3 py-1.5">Free audit</span>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 px-4 sm:px-8 py-10 sm:py-14">
        <div className="lg:col-span-7 min-w-0">
          <p className="kicker"><span className="text-vermilion">Operations automation</span> · Owner-run businesses</p>
          <h3 className="mt-4 text-[42px] leading-[1.07] sm:text-6xl xl:text-7xl break-words" style={h}>
            Your best people are <em style={em}>retyping</em> invoices<span className="text-vermilion">.</span>
          </h3>
          <p className="mt-6 max-w-xl text-base sm:text-lg leading-relaxed text-ink-2">Fieldwork finds the hours your team loses to copy-paste, chasing and re-keying, puts a dollar figure on each one, then builds the fixes inside the tools you already use.</p>
          <span className="btn-accent mt-7 inline-flex">Run the free audit</span>
        </div>
        <div className="lg:col-span-5 min-w-0 flex flex-col gap-8">
          <div className="border-y border-ink py-5">
            <p className="text-5xl sm:text-6xl leading-none whitespace-nowrap" style={h}>$48,200</p>
            <p className="mt-3 font-mono text-[11px] uppercase tracking-[0.14em] text-ink-2">a year back, from 612 hours of retyping</p>
          </div>
          <blockquote className="border-l-4 border-vermilion pl-5">
            <p className="text-2xl sm:text-3xl leading-tight" style={quote}>
              “I didn't need a robot. I needed the order sheet to stop being retyped three times before lunch.”
            </p>
            <cite className="block mt-3 font-mono text-xs not-italic text-ink-2">Warehouse manager, after his first month</cite>
          </blockquote>
          <article className="border border-ink bg-sheet p-5">
            <p className="font-mono text-xs text-vermilion">02 · Service</p>
            <h4 className="mt-2 text-3xl" style={h}>{svc.name}</h4>
            <p className="mt-2 text-sm text-ink-2">{svc.line}</p>
            <p className="mt-3 font-mono text-xs">{svc.result}</p>
          </article>
        </div>
      </div>
    </div>
  );
};

const Option = ({ f, i }) => (
  <section id={f.slug} className="scroll-mt-32 pt-12 pb-16 border-t-2 border-ink" data-testid={`type-specimen-${f.slug}`}>
    <div className="grid grid-cols-1 md:grid-cols-12 gap-6 items-end mb-8">
      <div className="md:col-span-7 flex items-end gap-5">
        <span className="figure text-7xl sm:text-8xl leading-none text-vermilion">{i + 1}</span>
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-ink-2">
            {f.live ? <b className="text-ink">Live now</b> : f.previous ? "Previous, for reference" : "Option"}
          </p>
          <h2 className="type-sample text-4xl sm:text-5xl leading-[1.1] mt-1" style={{ fontFamily: f.family, fontWeight: f.weight }} data-testid={`type-label-${f.slug}`}>{f.name}</h2>
        </div>
      </div>
      <div className="md:col-span-5">
        <p className="text-ink-2">{f.note}</p>
        <a href={`/?font=${f.slug}`} className="link-u inline-block mt-3 font-semibold" data-testid={`type-site-link-${f.slug}`}>See the whole site in this font</a>
      </div>
    </div>
    <MiniHero f={f} />
  </section>
);

export default function TypeSpecimen() {
  useHead();
  return (
    <div data-testid="type-specimen-page">
      <nav className="sticky top-16 z-40 bg-ink text-paper" aria-label="Font options" data-testid="type-mini-nav">
        <div className="wrap flex gap-x-5 gap-y-1 overflow-x-auto py-3 font-mono text-xs uppercase tracking-[0.12em] whitespace-nowrap">
          {FONTS.map((f, i) => (
            <a key={f.slug} href={`#${f.slug}`} className="min-h-[32px] inline-flex items-center gap-1.5 hover:text-vermilion-bright" data-testid={`type-jump-${f.slug}`}>
              <span className="text-vermilion-bright">{i + 1}</span> {f.name}{i < FONTS.length - 1 && <span className="text-paper/40 ml-3">·</span>}
            </a>
          ))}
        </div>
      </nav>
      <div className="wrap py-12 sm:py-16">
        <p className="kicker"><span className="text-vermilion">Internal</span> · Headline font comparison</p>
        <h1 className="display text-4xl sm:text-5xl lg:text-6xl mt-4 font-medium max-w-4xl">Five headline fonts, on the same homepage.</h1>
        <p className="mt-5 max-w-2xl text-ink-2">Everything else stays the same: body text, figures, colours and layout. Only the headline font changes. Pick a number, then use its link to try it across every page.</p>
        <div className="mt-12">{FONTS.map((f, i) => <Option key={f.slug} f={f} i={i} />)}</div>
      </div>
    </div>
  );
}
