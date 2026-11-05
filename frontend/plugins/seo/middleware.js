// Dev/preview server: serve index.html with per-route head tags and, for public routes, the full server-rendered body.
const path = require("path");
const { buildHead, inject, robots, sitemap, routes } = require("./head");

const BACKEND = (process.env.REACT_APP_BACKEND_URL || "").replace(/\/$/, "");
const PUBLIC = new Set(routes);
let cached = { base: null, at: 0 };
let data = { value: null, at: 0 };
let ssr = null;

async function publicBase() {
  if (cached.base && Date.now() - cached.at < 60000) return cached.base;
  try {
    const r = await fetch(`${BACKEND}/api/seo/config`, { signal: AbortSignal.timeout(2000) });
    cached = { base: (await r.json()).public_base_url.replace(/\/$/, ""), at: Date.now() };
  } catch {
    cached = { base: process.env.PUBLIC_BASE_URL || BACKEND, at: Date.now() - 50000 };
  }
  return cached.base;
}

async function reportTitle(id) {
  try {
    const r = await fetch(`${BACKEND}/api/reports/${encodeURIComponent(id)}`, { signal: AbortSignal.timeout(2000) });
    if (!r.ok) return null;
    const d = await r.json();
    return `${(d.company_name || "Your").slice(0, 30)} automation audit | Fieldwork`;
  } catch {
    return null;
  }
}

// Same renderer as the production build, rebuilt from current source so hydration matches the dev bundle.
const pages = new Map();
async function renderBody(p) {
  ssr = ssr || require("../../scripts/ssr-lib");
  if (!data.value || Date.now() - data.at > 60000) { data = { value: await ssr.fetchData(BACKEND), at: Date.now() }; pages.clear(); }
  const mod = await ssr.bundle();
  const hit = pages.get(p);
  if (hit && hit.mod === mod) return { body: hit.body, data: data.value };
  const body = await mod.render(p, data.value);
  pages.set(p, { mod, body });
  return { body, data: data.value };
}

const SKIP = /^\/(api|static|sockjs-node|ws|fonts|images|og|__)(\/|$)/;
const DEV_HIDE = `<style id="fw-dev-hide">#root{visibility:hidden;animation:fw-reveal 0s 4s forwards}@keyframes fw-reveal{to{visibility:visible}}</style>`;
// Client-rendered app routes (private or tokenized). Anything else that is not a public route is a real 404.
const APP = /^\/(portal|admin|login|signup|forgot-password|reset-password|verify-email|type|unsubscribe\/[^/]+|report\/[^/]+|q\/[^/]+|invoice-paid\/[^/]+|stop-reminders\/[^/]+|onboard\/[^/]+|appt\/[^/]+(\/[^/]+)?|automations\/[^/]+\/request)(\/.*)?$/;
const clean = (p) => (p.length > 1 ? p.replace(/\/+$/, "") : p) || "/";

function seoMiddleware(devServer) {
  return async (req, res, next) => {
    if (req.method !== "GET" && req.method !== "HEAD") return next();
    const p = req.path;
    try {
      if (p === "/robots.txt") return res.type("text/plain").send(robots(await publicBase()));
      if (p === "/sitemap.xml") return res.type("application/xml").send(sitemap(await publicBase()));
      const accept = req.headers.accept || "";
      if (SKIP.test(p) || path.extname(p) || (accept && !accept.includes("text/html") && !accept.includes("*/*"))) return next();
      const fs = devServer.middleware?.context?.outputFileSystem;
      const out = devServer.middleware?.context?.compiler?.outputPath;
      if (!fs || !out) return next();
      const html = fs.readFileSync(path.join(out, "index.html"), "utf8");
      const m = p.match(/^\/report\/([^/]+)$/);
      const extra = m && m[1] !== "sample" ? { title: await reportTitle(m[1]) } : {};
      const robotsHeader = /^\/(portal|admin|login|signup|type|unsubscribe|report)(\/|$)/.test(p);
      if (robotsHeader) res.set("X-Robots-Tag", "noindex, nofollow");
      let page = inject(html, buildHead(p, await publicBase(), extra));
      const route = clean(p);
      const known = PUBLIC.has(route) || APP.test(route);
      if (!known) {
        try {
          const r = await renderBody("/__not-found");
          page = ssr.fill(inject(html, buildHead("/__not-found", await publicBase())), "/__not-found", r.body, r.data);
        } catch { /* plain shell still renders the 404 page in the browser */ }
        return res.status(404).type("text/html").send(page);
      }
      if (PUBLIC.has(route)) {
        try {
          const r = await renderBody(route);
          // Dev only: CSS arrives inside the JS bundle here, so keep the pre-rendered markup hidden until index.js has run.
          page = ssr.fill(page, route, r.body, r.data).replace("</head>", `${DEV_HIDE}</head>`);
        } catch (e) {
          console.warn("[seo] server render failed, serving the plain shell:", e && e.message);
        }
      }
      res.type("text/html").send(page);
    } catch {
      next();
    }
  };
}

module.exports = { seoMiddleware };
