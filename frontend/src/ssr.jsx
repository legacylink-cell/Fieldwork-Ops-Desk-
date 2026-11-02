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
  const errors = [];
  const { prelude } = await prerenderToNodeStream(
    <StaticRouter location={url}><AppShell /></StaticRouter>,
    { onError: (e) => { errors.push(e); } },
  );
  const html = await collect(prelude);
  if (errors.length) throw errors[0];
  return html;
}
