// Build-time renderer: turns one public route into full body HTML (no browser involved).
import { StaticRouter } from "react-router";
import { prerenderToNodeStream } from "react-dom/static";
import { AppShell } from "@/App";

const collect = (stream) => new Promise((resolve, reject) => {
  let out = "";
  stream.on("data", (c) => { out += c; });
  stream.on("end", () => resolve(out));
  stream.on("error", reject);
});

export async function render(url, data) {
  globalThis.__FW_DATA__ = data;
  // Warm-up pass resolves React.lazy pages (Privacy, Terms) so the real pass has nothing suspended.
  await once(url);
  const html = await once(url);
  // Out-of-order content (body streamed after the footer, then swapped in by a script) shifts the layout on first paint.
  if (/<template id="B:|\$RC\(/.test(html)) throw new Error(`${url}: content was streamed out of order`);
  return html;
}

async function once(url) {
  const errors = [];
  const { prelude } = await prerenderToNodeStream(
    <StaticRouter location={url}><AppShell /></StaticRouter>,
    // Large finished sections must stay inline; by default React outlines anything over ~12 KB.
    { onError: (e) => { errors.push(e); }, progressiveChunkSize: Number.MAX_SAFE_INTEGER },
  );
  const html = await collect(prelude);
  if (errors.length) throw errors[0];
  return html;
}
