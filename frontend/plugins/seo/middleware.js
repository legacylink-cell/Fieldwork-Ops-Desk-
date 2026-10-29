// Dev/preview server: serve index.html with per-route head tags, plus robots.txt and sitemap.xml.
const path = require("path");
const { buildHead, inject, robots, sitemap } = require("./head");

const BACKEND = (process.env.REACT_APP_BACKEND_URL || "").replace(/\/$/, "");
let cached = { base: null, at: 0 };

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

const SKIP = /^\/(api|static|sockjs-node|ws|fonts|images|og|__)(\/|$)/;

function seoMiddleware(devServer) {
  return async (req, res, next) => {
    if (req.method !== "GET") return next();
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
      res.type("text/html").send(inject(html, buildHead(p, await publicBase(), extra)));
    } catch {
      next();
    }
  };
}

module.exports = { seoMiddleware };
