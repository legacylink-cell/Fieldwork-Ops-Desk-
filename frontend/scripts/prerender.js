// Post-build prerender: every public route gets its own head tags AND its full rendered body, plus 404.html, robots.txt and sitemap.xml.
// Any failure exits non-zero so the build (and a Republish) fails loudly instead of shipping empty pages.
const fs = require("fs");
const path = require("path");
process.env.NODE_ENV = "production";
require("dotenv").config({ path: path.join(__dirname, "..", ".env") });
const { buildHead, inject, robots, sitemap, routes } = require("../plugins/seo/head");
const ssr = require("./ssr-lib");

const BACKEND = (process.env.REACT_APP_BACKEND_URL || "").replace(/\/$/, "");
const MIN_WORDS = 100;

async function base() {
  if (process.env.PUBLIC_BASE_URL) return process.env.PUBLIC_BASE_URL.replace(/\/$/, "");
  try {
    const r = await fetch(`${BACKEND}/api/seo/config`);
    return (await r.json()).public_base_url.replace(/\/$/, "");
  } catch {
    return BACKEND;
  }
}

(async () => {
  const build = path.join(__dirname, "..", "build");
  const tplPath = path.join(build, "_shell.html");
  if (!fs.existsSync(tplPath)) fs.copyFileSync(path.join(build, "index.html"), tplPath);
  const html = fs.readFileSync(tplPath, "utf8");
  if (!html.includes('<div id="root"></div>')) throw new Error("build/index.html has no empty #root to fill");
  const b = await base();
  const { render } = await ssr.bundle();
  const data = await ssr.fetchData(BACKEND);
  const report = [];
  for (const r of routes) {
    const body = await render(r, data);
    const words = ssr.words(body), h1 = ssr.h1s(body);
    if (h1 !== 1 || words < MIN_WORDS) throw new Error(`${r}: ${h1} h1 and ${words} words; refusing to ship it`);
    report.push(`${r} ${words}w`);
    const page = ssr.fill(inject(html, buildHead(r, b)), r, body, data);
    if (r === "/") { fs.writeFileSync(path.join(build, "index.html"), page); continue; }
    fs.mkdirSync(path.join(build, r), { recursive: true });
    fs.writeFileSync(path.join(build, r, "index.html"), page);
    fs.writeFileSync(path.join(build, `${r.slice(1)}.html`), page);
  }
  const nf = await render("/__not-found", data);
  fs.writeFileSync(path.join(build, "404.html"), ssr.fill(inject(html, buildHead("/__not-found", b)), "/__not-found", nf, data));
  fs.writeFileSync(path.join(build, "200.html"), inject(html, buildHead("/__app", b)));
  fs.writeFileSync(path.join(build, "robots.txt"), robots(b));
  fs.writeFileSync(path.join(build, "sitemap.xml"), sitemap(b));
  await ssr.close();
  console.log(`prerendered ${routes.length} routes with full HTML for ${b}: ${report.join(", ")}`);
})().catch((e) => {
  console.error("\nPRERENDER FAILED: the build is stopped so empty pages are never shipped.\n", e);
  process.exit(1);
});
