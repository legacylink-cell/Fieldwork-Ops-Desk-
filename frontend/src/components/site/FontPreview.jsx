import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";

const KEY = "fw_font_preview";
const LIVE = "gambarino";
const FONTS = {
  zodiak: { name: "Zodiak", stack: "'Zodiak', Georgia, serif", css: "zodiak@1,2" },
  boska: { name: "Boska", stack: "'Boska', Georgia, serif", css: "boska@300,400,500,700,300i,400i,500i,700i" },
  gambarino: { name: "Gambarino", stack: "'Gambarino', Georgia, serif", css: "gambarino@400,400i" },
  clash: { name: "Clash Display", stack: "'Clash Display', 'Schibsted Grotesk', sans-serif", css: "clash-display@300,400,500,600,700" },
  fraunces: { name: "Fraunces", stack: "'Fraunces', Georgia, serif",
    href: "https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,300..800;1,9..144,300..800&display=swap" },
};

const apply = (slug) => {
  const root = document.documentElement;
  document.getElementById("fw-font-preview-css")?.remove();
  if (!FONTS[slug] || slug === LIVE) {
    root.classList.remove("font-preview");
    root.classList.toggle("font-preview-live", slug === LIVE);
    root.style.removeProperty("--font-headline");
    return;
  }
  const link = Object.assign(document.createElement("link"), {
    id: "fw-font-preview-css", rel: "stylesheet", href: FONTS[slug].href || `https://api.fontshare.com/v2/css?f[]=${FONTS[slug].css}&display=swap`,
  });
  document.head.appendChild(link);
  root.style.setProperty("--font-headline", FONTS[slug].stack);
  root.classList.remove("font-preview-live");
  root.classList.add("font-preview");
};

export const FontPreview = () => {
  const { search } = useLocation();
  const [font, setFont] = useState(null);
  useEffect(() => {
    const p0 = sessionStorage.getItem(KEY);
    if (p0) setFont(p0);
  }, []);
  useEffect(() => {
    const p = new URLSearchParams(search).get("font");
    if (p === "off") { sessionStorage.removeItem(KEY); setFont(null); }
    else if (p && FONTS[p]) { sessionStorage.setItem(KEY, p); setFont(p); }
  }, [search]);
  useEffect(() => { if (font || document.documentElement.classList.contains("font-preview")) apply(font); }, [font]);
  const pick = (slug) => {
    if (slug) sessionStorage.setItem(KEY, slug); else sessionStorage.removeItem(KEY);
    setFont(slug);
  };
  if (!FONTS[font]) return null;
  return (
    <div className="fixed bottom-0 inset-x-0 z-[60] bg-ink text-paper border-t-2 border-vermilion-bright print:hidden" data-testid="font-preview-bar">
      <div className="wrap py-3 flex flex-wrap items-center gap-x-6 gap-y-2 font-mono text-[11px] uppercase tracking-[0.14em]">
        <span data-testid="font-preview-current">Previewing: <b className="text-vermilion-bright">{FONTS[font].name}</b></span>
        <span className="flex flex-wrap gap-x-1 gap-y-1">
          {Object.entries(FONTS).map(([slug, f], i) => (
            <span key={slug}>
              {i > 0 && <span className="text-paper/40 mx-1">/</span>}
              <button type="button" onClick={() => pick(slug)} aria-pressed={font === slug}
                className={`min-h-[32px] px-1 underline-offset-4 ${font === slug ? "text-vermilion-bright underline" : "hover:underline"}`} data-testid={`font-preview-${slug}`}>{f.name}</button>
            </span>
          ))}
        </span>
        <button type="button" onClick={() => pick(null)} className="sm:ml-auto min-h-[32px] border border-paper/40 px-3 hover:border-paper" data-testid="font-preview-exit">Exit preview</button>
      </div>
    </div>
  );
};
