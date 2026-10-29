// Local production-like server for Lighthouse: static build + gzip + same-origin /api proxy.
// usage: node scripts/lighthouse/server.js <build_dir> <port>
const http = require("http");
const fs = require("fs");
const path = require("path");
const zlib = require("zlib");
const ROOT = process.argv[2];
const PORT = Number(process.argv[3] || 5056);
const MIME = { ".html": "text/html; charset=utf-8", ".js": "application/javascript", ".css": "text/css", ".woff2": "font/woff2", ".webp": "image/webp",
  ".png": "image/png", ".svg": "image/svg+xml", ".ico": "image/x-icon", ".json": "application/json", ".webmanifest": "application/manifest+json",
  ".xml": "application/xml", ".txt": "text/plain" };
http.createServer((req, res) => {
  if (req.url.startsWith("/api")) {
    const p = http.request({ host: "127.0.0.1", port: 8001, path: req.url, method: req.method, headers: req.headers }, (r) => { res.writeHead(r.statusCode, r.headers); r.pipe(res); });
    req.pipe(p); p.on("error", () => { res.writeHead(502); res.end(); });
    return;
  }
  const u = decodeURIComponent(req.url.split("?")[0]).replace(/\/+$/, "") || "/";
  const cands = u === "/" ? ["index.html"] : [u.slice(1), `${u.slice(1)}.html`, `${u.slice(1)}/index.html`];
  const file = cands.map((c) => path.join(ROOT, c)).find((f) => fs.existsSync(f) && fs.statSync(f).isFile()) || path.join(ROOT, "200.html");
  const ext = path.extname(file);
  const headers = { "Content-Type": MIME[ext] || "application/octet-stream" };
  if (/\/static\/|\/fonts\/|\/images\//.test(file)) headers["Cache-Control"] = "public, max-age=31536000, immutable";
  if ([".html", ".js", ".css", ".json", ".svg", ".xml", ".txt"].includes(ext) && /gzip/.test(req.headers["accept-encoding"] || "")) {
    headers["Content-Encoding"] = "gzip";
    res.writeHead(200, headers);
    fs.createReadStream(file).pipe(zlib.createGzip()).pipe(res);
    return;
  }
  res.writeHead(200, headers);
  fs.createReadStream(file).pipe(res);
}).listen(PORT, () => console.log("listening", PORT));
