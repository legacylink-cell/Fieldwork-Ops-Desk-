// Loads each pre-rendered page from build/ in jsdom with the real production bundle and reports hydration errors.
const fs = require("fs");
const path = require("path");
const { JSDOM, VirtualConsole } = require("jsdom");

const BUILD = path.join(__dirname, "..", "build");
const routes = process.argv.slice(2);

const fileFor = (r) => (r === "/" ? path.join(BUILD, "index.html") : path.join(BUILD, r, "index.html"));

async function check(route) {
  const html = fs.readFileSync(fileFor(route), "utf8");
  const errors = [];
  const vc = new VirtualConsole();
  vc.on("error", (...a) => errors.push(a.map(String).join(" ").slice(0, 300)));
  vc.on("jsdomError", (e) => { if (!/Could not load|Not implemented|css/i.test(e.message)) errors.push(`jsdom: ${e.message.slice(0, 200)}`); });
  const dom = new JSDOM(html.replace(/<script defer="defer" src="\/static[^"]+"><\/script>/, ""), {
    url: `https://fieldworkopsdesk.com${route}`, runScripts: "dangerously", pretendToBeVisual: true, virtualConsole: vc,
  });
  const w = dom.window;
  w.matchMedia = w.matchMedia || (() => ({ matches: false, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} }));
  w.scrollTo = () => {};
  w.fetch = () => Promise.resolve({ ok: true, json: async () => ({}) });
  w.HTMLElement.prototype.scrollIntoView = () => {};
  w.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} };
  w.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
  const before = w.document.getElementById("root").innerHTML.length;
  const js = html.match(/src="(\/static\/js\/main\.[^"]+\.js)"/)[1];
  const s = w.document.createElement("script");
  s.textContent = fs.readFileSync(path.join(BUILD, js), "utf8");
  w.document.body.appendChild(s);
  await new Promise((r) => setTimeout(r, 2500));
  const hyd = errors.filter((e) => /hydrat|did not match|didn't match|Minified React error #4(18|19|21|22|23|25)/i.test(e));
  console.log(`${route} root ${before} -> ${w.document.getElementById("root").innerHTML.length} chars | hydration errors: ${hyd.length} | other errors: ${errors.length - hyd.length}`);
  hyd.concat(errors.filter((e) => !hyd.includes(e) && !/preflight/.test(e))).slice(0, 3).forEach((e) => console.log("   ", e));
  w.close();
}

(async () => { for (const r of routes) await check(r); process.exit(0); })();
