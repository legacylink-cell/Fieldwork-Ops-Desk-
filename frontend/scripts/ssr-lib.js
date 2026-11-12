// Bundles src/ssr.jsx for Node with esbuild and renders public routes to full HTML. Shared by the build and the preview server.
const path = require("path");
const esbuild = require("esbuild");

const ROOT = path.join(__dirname, "..");
const OUT = path.join(ROOT, "node_modules", ".cache", "fw-ssr", "ssr.cjs");
const KEYS = ["/tools/catalog", "/tools/pricing-rules", "/catalog"];
const PROD = () => process.env.NODE_ENV === "production";

// Preview only: the dev client is compiled with the visual-edits babel plugin, so the server render must be too or hydration won't match.
const devBabel = {
  name: "fw-dev-babel",
  setup(build) {
    const babel = require("@babel/core");
    const visual = require("@emergentbase/visual-edits/babel-plugin").default;
    const fs = require("fs");
    build.onLoad({ filter: /[\\/]src[\\/].*\.(js|jsx)$/ }, async (args) => {
      const code = await fs.promises.readFile(args.path, "utf8");
      const out = await babel.transformAsync(code, { filename: args.path, babelrc: false, configFile: false, plugins: [visual], parserOpts: { plugins: ["jsx"] } });
      return { contents: out.code, loader: "jsx" };
    });
  },
};

const options = () => ({
  entryPoints: [path.join(ROOT, "src", "ssr.jsx")],
  outfile: OUT,
  bundle: true,
  platform: "node",
  format: "cjs",
  target: "node18",
  jsx: "automatic",
  loader: { ".js": "jsx", ".css": "empty", ".png": "file", ".jpg": "file", ".webp": "file", ".svg": "file" },
  alias: { "@": path.join(ROOT, "src") },
  define: {
    "process.env.NODE_ENV": JSON.stringify(PROD() ? "production" : "development"),
    "process.env.REACT_APP_BACKEND_URL": JSON.stringify(process.env.REACT_APP_BACKEND_URL || ""),
  },
  plugins: PROD() || process.env.DISABLE_VISUAL_EDITS_SSR === "true" ? [] : [devBabel],
  logLevel: "silent",
});

let ctx = null;
let built = { stamp: -1, mod: null };
const newest = (dir) => {
  const fs = require("fs");
  let m = 0;
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    m = Math.max(m, e.isDirectory() ? newest(p) : fs.statSync(p).mtimeMs);
  }
  return m;
};
// Rebuilds only when a source file changed since the last bundle.
async function bundle() {
  const stamp = newest(path.join(ROOT, "src"));
  if (built.mod && stamp === built.stamp) return built.mod;
  if (!ctx) ctx = await esbuild.context(options());
  await ctx.rebuild();
  delete require.cache[require.resolve(OUT)];
  built = { stamp, mod: require(OUT) };
  return built.mod;
}

// Live public data (prices, discount, catalog) so the HTML shows the stored numbers.
async function fetchData(backend) {
  const data = {};
  for (const k of KEYS) {
    const r = await fetch(`${backend}/api${k}`, { signal: AbortSignal.timeout(15000) });
    if (!r.ok) throw new Error(`GET ${k} returned ${r.status}`);
    data[k] = await r.json();
  }
  return data;
}

const dataScript = (data) => `<script>window.__FW_DATA__=${JSON.stringify(data).replace(/</g, "\\u003c")}</script>`;

// Put the rendered body into the shell: root gets the markup and the route it was rendered for.
// The home file doubles as the host's fallback for every other path, so it hides the home markup when the path isn't "/".
const FALLBACK_GUARD = `<style>.fw-other #root{visibility:hidden}</style><script>if(location.pathname.replace(/\\/+$/,"")!==""){document.documentElement.classList.add("fw-other");var r=document.querySelector('meta[name="robots"]');if(r)r.content="noindex, nofollow";var c=document.querySelector('link[rel="canonical"]');if(c)c.remove()}</script>`;
function fill(shell, route, body, data) {
  return shell
    .replace(/<div id="root"><\/div>/, `<div id="root" data-route="${route}">${body}</div>`)
    .replace("</head>", `${route === "/" ? FALLBACK_GUARD : ""}${dataScript(data)}</head>`);
}

const text = (html) => html.replace(/<script[\s\S]*?<\/script>/g, " ").replace(/<style[\s\S]*?<\/style>/g, " ").replace(/<[^>]+>/g, " ").replace(/&[a-z#0-9]+;/g, " ");
const words = (html) => text(html).split(/\s+/).filter(Boolean).length;
const h1s = (html) => (html.match(/<h1[\s>]/g) || []).length;

async function close() { if (ctx) await ctx.dispose(); ctx = null; }

module.exports = { bundle, fetchData, fill, words, h1s, close, KEYS };
