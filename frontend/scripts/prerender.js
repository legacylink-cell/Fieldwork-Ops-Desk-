// Post-build prerender: write each public route's index.html with its own head tags, plus robots.txt and sitemap.xml.
const fs = require("fs");
const path = require("path");
require("dotenv").config({ path: path.join(__dirname, "..", ".env") });
const { buildHead, inject, robots, sitemap, routes } = require("../plugins/seo/head");

async function base() {
  if (process.env.PUBLIC_BASE_URL) return process.env.PUBLIC_BASE_URL.replace(/\/$/, "");
  const backend = (process.env.REACT_APP_BACKEND_URL || "").replace(/\/$/, "");
  try {
    const r = await fetch(`${backend}/api/seo/config`);
    return (await r.json()).public_base_url.replace(/\/$/, "");
  } catch {
    return backend;
  }
}

(async () => {
  const build = path.join(__dirname, "..", "build");
  const tplPath = path.join(build, "_shell.html");
  if (!fs.existsSync(tplPath)) fs.copyFileSync(path.join(build, "index.html"), tplPath);
  const html = fs.readFileSync(tplPath, "utf8");
  const b = await base();
  for (const r of routes) {
    const page = inject(html, buildHead(r, b));
    if (r === "/") { fs.writeFileSync(path.join(build, "index.html"), page); continue; }
    fs.mkdirSync(path.join(build, r), { recursive: true });
    fs.writeFileSync(path.join(build, r, "index.html"), page);
    fs.writeFileSync(path.join(build, `${r.slice(1)}.html`), page);
  }
  fs.writeFileSync(path.join(build, "200.html"), inject(html, buildHead("/__app", b)));
  fs.writeFileSync(path.join(build, "robots.txt"), robots(b));
  fs.writeFileSync(path.join(build, "sitemap.xml"), sitemap(b));
  console.log(`prerendered ${routes.length} routes for ${b}`);
})();
