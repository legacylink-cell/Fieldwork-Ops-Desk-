import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Download, Copy, Link2, X } from "lucide-react";
import { API, http, errText } from "@/lib/api";
import { Block } from "@/components/app/Ui";

const GROUP_ORDER = ["Logos", "Icons", "Social", "Colours", "Guidelines", "Email signature"];
const fileUrl = (p, dl) => `${API}/admin/brand/file/${p}${dl ? "?download=true" : ""}`;
const kb = (b) => (b > 1024 * 1024 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`);
const slug = (p) => p.replace(/[^a-z0-9]/gi, "-");
const DARK = /-paper(@|\.)/;

const Card = ({ f }) => (
  <li className="border-b border-r border-ink bg-sheet flex flex-col" data-testid={`brand-file-${slug(f.path)}`}>
    <div className={`h-36 flex items-center justify-center p-4 border-b border-rule ${DARK.test(f.path) ? "bg-ink" : "bg-paper"}`}>
      {f.preview ? <img src={fileUrl(f.preview)} alt={f.label} loading="lazy" className="max-h-full max-w-full object-contain" data-testid={`brand-preview-${slug(f.path)}`} />
        : <span className="font-mono text-xs uppercase tracking-[0.14em] text-ink-3">{f.path.split(".").pop()}</span>}
    </div>
    <div className="p-4 flex-1 flex flex-col gap-1">
      <p className="text-sm font-semibold leading-snug break-words">{f.label}</p>
      {f.note && <p className="text-xs text-ink-2">{f.note}</p>}
      <p className="font-mono text-[11px] text-ink-3 mt-auto pt-2">{f.size ? `${f.size[0]} x ${f.size[1]} · ` : ""}{kb(f.bytes)}</p>
      <a href={fileUrl(f.path, true)} className="btn-line !py-1.5 !text-xs inline-flex items-center justify-center gap-2 mt-2" data-testid={`brand-download-${slug(f.path)}`}>
        <Download size={13} />Download</a>
    </div>
  </li>
);

const Signature = ({ html }) => {
  const copy = async () => {
    try {
      const tmp = document.createElement("div");
      tmp.innerHTML = html;
      await navigator.clipboard.write([new ClipboardItem({ "text/html": new Blob([html], { type: "text/html" }), "text/plain": new Blob([tmp.innerText], { type: "text/plain" }) })]);
      toast("Signature copied. Paste it into Gmail.");
    } catch { toast("Your browser blocked copying. Select the signature preview and copy it by hand."); }
  };
  return (
    <div className="mt-6 grid grid-cols-1 lg:grid-cols-2 gap-6" data-testid="brand-signature">
      <div>
        <div className="border border-ink bg-white p-5 overflow-x-auto" data-testid="brand-signature-preview"
          dangerouslySetInnerHTML={{ __html: html.replaceAll("https://fieldworkopsdesk.com/email/", `${window.location.origin}/email/`) }} />
        <button onClick={copy} className="btn-accent mt-3 inline-flex items-center gap-2" data-testid="brand-signature-copy"><Copy size={14} />Copy signature</button>
      </div>
      <ol className="list-decimal pl-5 space-y-1.5 text-sm text-ink-2" data-testid="brand-signature-steps">
        <li>Press Copy signature.</li>
        <li>In Gmail, open Settings (the gear), then See all settings.</li>
        <li>On the General tab, scroll to Signature and press Create new. Name it Fieldwork.</li>
        <li>Click in the signature box and paste. Don't paste as plain text.</li>
        <li>Under Signature defaults, pick Fieldwork for new emails and replies for hello@fieldworkopsdesk.com.</li>
        <li>Press Save Changes at the bottom, then send yourself a test email.</li>
      </ol>
    </div>
  );
};

const Shares = ({ shares, reload }) => {
  const base = window.location.origin;
  const create = async () => { try { await http.post("/admin/brand/shares"); toast("Share link created. It works for 7 days."); reload(); } catch (e) { toast(errText(e)); } };
  const revoke = async (t) => { try { await http.delete(`/admin/brand/shares/${t}`); toast("Link turned off."); reload(); } catch (e) { toast(errText(e)); } };
  return (
    <div className="mt-6 border-t border-rule pt-4" data-testid="brand-shares">
      <div className="flex flex-wrap items-center gap-3">
        <button onClick={create} className="btn-line inline-flex items-center gap-2" data-testid="brand-share-create"><Link2 size={14} />Create a 7-day share link</button>
        <span className="text-xs text-ink-3">Anyone with the link can download the ZIP until it expires or you turn it off.</span>
      </div>
      {shares.length > 0 && (
        <ul className="mt-3 space-y-2">
          {shares.map((s) => (
            <li key={s.token} className="flex flex-wrap items-center gap-2 text-sm" data-testid={`brand-share-${s.token}`}>
              <code className="font-mono text-xs bg-paper border border-rule px-2 py-1 break-all min-w-0">{`${base}/api/brand-kit/share/${s.token}.zip`}</code>
              <span className="text-xs text-ink-3">until {new Date(s.expires_at).toLocaleDateString("en-US", { dateStyle: "medium" })}</span>
              <button onClick={() => navigator.clipboard.writeText(`${base}/api/brand-kit/share/${s.token}.zip`).then(() => toast("Copied."))} className="btn-line !py-1 !px-2" aria-label="Copy link" data-testid={`brand-share-copy-${s.token}`}><Copy size={13} /></button>
              <button onClick={() => revoke(s.token)} className="btn-line !py-1 !px-2 inline-flex items-center gap-1 !text-xs" data-testid={`brand-share-revoke-${s.token}`}><X size={13} />Turn off</button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
};

export const AdminBrandKit = () => {
  const [d, setD] = useState(null);
  const load = useCallback(() => http.get("/admin/brand").then((r) => setD(r.data)).catch((e) => toast(errText(e))), []);
  useEffect(() => { load(); }, [load]);
  if (!d) return <p className="kicker mt-8">Loading…</p>;
  const groups = GROUP_ORDER.map((g) => [g, d.files.filter((f) => f.group === g)]).filter(([, fs]) => fs.length);
  return (
    <Block n="·" title="Brand kit" testid="admin-brand-kit" right={
      <a href={`${API}/admin/brand/kit.zip`} className="btn-accent inline-flex items-center gap-2" data-testid="brand-download-zip"><Download size={14} />Download everything (ZIP, {kb(d.zip_bytes)})</a>}>
      <p className="text-ink-2 max-w-2xl text-sm">Every file is built from the site's own fonts and colours. Logos are outlined SVG plus PNG at 1x, 2x and 4x. Fonts aren't included; the type sheet links to the official free downloads.</p>
      <Shares shares={d.shares} reload={load} />
      {groups.map(([g, fs]) => (
        <section key={g} className="mt-10" data-testid={`brand-group-${slug(g)}`}>
          <h2 className="display text-3xl border-b border-ink pb-2">{g} <span className="font-mono text-xs text-ink-3 align-middle">{fs.length} files</span></h2>
          {g === "Email signature" && <Signature html={d.signature_html} />}
          <ul className="mt-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 border-t border-l border-ink">{fs.map((f) => <Card key={f.path} f={f} />)}</ul>
        </section>
      ))}
    </Block>
  );
};
