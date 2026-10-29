import { Suspense, useEffect } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { Header } from "@/components/site/Header";
import { Footer } from "@/components/site/Footer";
import { FontPreview } from "@/components/site/FontPreview";
import SEO from "@/seo/routes.json";

const setMeta = (attr, key, value) => {
  let el = document.head.querySelector(`meta[${attr}="${key}"]`);
  if (!el) { el = document.createElement("meta"); el.setAttribute(attr, key); document.head.appendChild(el); }
  el.setAttribute("content", value);
};

const privateTitle = (path) => {
  const key = Object.keys(SEO.private).find((k) => path === k || path.startsWith(`${k}/`));
  return key ? SEO.private[key] : "Page not found | Fieldwork";
};

export const Layout = () => {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
    const path = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
    const meta = SEO.routes[path];
    document.title = meta ? meta.title : privateTitle(path);
    setMeta("name", "robots", meta ? "index, follow" : "noindex, nofollow");
    setMeta("name", "description", (meta || SEO.routes["/"]).description);
    let canonical = document.head.querySelector('link[rel="canonical"]');
    if (meta) {
      if (!canonical) { canonical = document.createElement("link"); canonical.rel = "canonical"; document.head.appendChild(canonical); }
      const origin = canonical.href ? new URL(canonical.href).origin : window.location.origin;
      canonical.href = `${origin}${path === "/" ? "/" : path}`;
    } else if (canonical) {
      canonical.remove();
    }
  }, [pathname]);
  return (
    <div className="app-root">
      <Header />
      <main className="flex-1" data-testid="page-main">
        <Suspense fallback={<div className="wrap min-h-[60vh] pt-16"><p className="kicker">Loading…</p></div>}><Outlet /></Suspense>
      </main>
      <Footer />
      <FontPreview />
    </div>
  );
};
