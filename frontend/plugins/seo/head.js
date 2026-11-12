// Builds per-route <head> tags. Shared by the dev-server middleware and the post-build prerender.
const SEO = require("../../src/seo/routes.json");
const FAQ = require("../../src/content/faq.json");

// Static FAQPage data: live-only numbers fall back to plain wording so no price is baked into the build.
function faqLd() {
  const fb = FAQ.fallbacks;
  const plain = (s) => s.replace(/\{(\w+)(?::[\w-]+)?\}/g, (_, k) => fb[k] ?? "").replace(/\[([^\]]+)\]\([^)]+\)/g, "$1");
  const items = FAQ.sections.flatMap((s) => (s.items === "{tools}" ? Object.values(FAQ.tools) : s.items));
  return { "@context": "https://schema.org", "@type": "FAQPage", mainEntity: items.map((it) => ({
    "@type": "Question", name: it.q, acceptedAnswer: { "@type": "Answer", text: it.a.map(plain).join(" ") },
  })) };
}

const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const clean = (p) => (p.length > 1 ? p.replace(/\/+$/, "") : p) || "/";

// Client-rendered app routes (private or tokenized): 200 with the plain app shell and noindex. Keep in sync with src/App.js.
const APP = /^\/(portal|admin|login|signup|forgot-password|reset-password|verify-email|type|unsubscribe\/[^/]+|report\/[^/]+|q\/[^/]+|invoice-paid\/[^/]+|stop-reminders\/[^/]+|onboard\/[^/]+|appt\/[^/]+(\/[^/]+)?|decks\/s\/[^/]+|automations\/[^/]+\/request)(\/.*)?$/;

function privateTitle(path) {
  const key = Object.keys(SEO.private).find((k) => path === k || path.startsWith(k + "/"));
  return key ? SEO.private[key] : null;
}

function jsonLd(base, path, meta) {
  const org = {
    "@context": "https://schema.org", "@type": ["Organization", "ProfessionalService"], "@id": `${base}/#org`,
    name: SEO.site.name, url: `${base}/`, logo: `${base}/logo-512.png`, image: `${base}${SEO.site.og_default}`,
    description: SEO.routes["/"].description, sameAs: [],
    telephone: "+1-908-300-7491", email: "hello@fieldworkopsdesk.com",
    contactPoint: { "@type": "ContactPoint", contactType: "customer service", telephone: "+1-908-300-7491", email: "hello@fieldworkopsdesk.com", areaServed: "US", availableLanguage: "English" },
  };
  const site = { "@context": "https://schema.org", "@type": "WebSite", "@id": `${base}/#website`, name: SEO.site.name, url: `${base}/`, publisher: { "@id": `${base}/#org` } };
  const out = [org, site];
  if (path !== "/") {
    out.push({ "@context": "https://schema.org", "@type": "BreadcrumbList", itemListElement: [
      { "@type": "ListItem", position: 1, name: "Home", item: `${base}/` },
      { "@type": "ListItem", position: 2, name: meta.crumb, item: `${base}${path}` },
    ] });
  }
  if (path === "/services") {
    out.push({ "@context": "https://schema.org", "@type": "ItemList", name: "Fieldwork services", itemListElement: SEO.services.map(([name, d], i) => ({
      "@type": "ListItem", position: i + 1,
      item: { "@type": "Service", name, description: d, provider: { "@id": `${base}/#org` }, url: `${base}/services` },
    })) });
  }
  if (path === "/faq") out.push(faqLd());
  return out.map((o) => `<script type="application/ld+json">${JSON.stringify(o).replace(/</g, "\\u003c")}</script>`).join("\n    ");
}

function buildHead(rawPath, base, extra = {}) {
  const path = clean(rawPath);
  const meta = SEO.routes[path];
  if (!meta) {
    const title = extra.title || privateTitle(path) || "Page not found | Fieldwork";
    return `<title>${esc(title)}</title>
    <meta name="description" content="${esc(SEO.routes["/"].description)}" />
    <meta name="robots" content="noindex, nofollow" />`;
  }
  const url = `${base}${path === "/" ? "/" : path}`;
  const img = `${base}${meta.og || SEO.site.og_default}`;
  const alt = meta.og_alt || "Fieldwork: operations automation for owner-run businesses";
  return `<title>${esc(meta.title)}</title>
    <meta name="description" content="${esc(meta.description)}" />
    <meta name="robots" content="index, follow" />
    <link rel="canonical" href="${esc(url)}" />
    <meta property="og:type" content="website" />
    <meta property="og:site_name" content="${SEO.site.name}" />
    <meta property="og:title" content="${esc(meta.title)}" />
    <meta property="og:description" content="${esc(meta.description)}" />
    <meta property="og:url" content="${esc(url)}" />
    <meta property="og:image" content="${esc(img)}" />
    <meta property="og:image:width" content="1200" />
    <meta property="og:image:height" content="630" />
    <meta property="og:image:alt" content="${esc(alt)}" />
    <meta property="og:locale" content="en_US" />
    <meta name="twitter:card" content="summary_large_image" />
    <meta name="twitter:title" content="${esc(meta.title)}" />
    <meta name="twitter:description" content="${esc(meta.description)}" />
    <meta name="twitter:image" content="${esc(img)}" />
    <meta name="twitter:image:alt" content="${esc(alt)}" />
    ${jsonLd(base, path, meta)}`;
}

const inject = (html, head) => {
  if (html.includes("<!--seo:start-->")) return html.replace(/<!--seo:start-->[\s\S]*?<!--seo:end-->/, `<!--seo:start-->\n    ${head}\n    <!--seo:end-->`);
  // Minified build: comments are stripped, so swap the default title + description instead.
  return html.replace(/<meta name="?description"?[^>]*>/, "").replace(/<title>[\s\S]*?<\/title>/, head);
};

const robots = (base) => `User-agent: *
Allow: /
Disallow: /portal
Disallow: /admin
Disallow: /api
Disallow: /type
Disallow: /report

Sitemap: ${base}/sitemap.xml
`;

const sitemap = (base) => `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${Object.keys(SEO.routes).map((p) => `  <url><loc>${base}${p === "/" ? "/" : p}</loc><changefreq>${p === "/" ? "weekly" : "monthly"}</changefreq><priority>${p === "/" ? "1.0" : "0.8"}</priority></url>`).join("\n")}
</urlset>
`;

module.exports = { buildHead, inject, robots, sitemap, routes: Object.keys(SEO.routes), APP };
