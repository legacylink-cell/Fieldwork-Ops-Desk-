import { useState } from "react";
import { toast } from "sonner";
import { Download, Upload } from "lucide-react";
import { http, errText } from "@/lib/api";
import { usageChanged } from "@/components/app/Trial";

const TONE = { Ready: "", Imported: "", Updated: "", "Already exists": "text-ink-2", Skipped: "text-ink-2", Invalid: "text-vermilion", "Over trial limit": "text-vermilion" };

const Steps = () => (
  <ol className="mt-3 list-decimal pl-5 text-sm space-y-1 text-ink-2" data-testid="crm-import-steps">
    <li>Download the template and open it in Excel, Google Sheets or Numbers.</li>
    <li>Fill in one contact per row. Keep the header row and delete the example row.</li>
    <li>Save as CSV. Excel: File, Save As, CSV UTF-8. Google Sheets: File, Download, CSV. Numbers: File, Export To, CSV.</li>
    <li>Upload it here, check the columns, then import. Each row needs an email or a phone number.</li>
  </ol>
);

const Mapping = ({ pv, remap }) => (
  <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
    {pv.columns.map((c) => (
      <div key={c} className="min-w-0"><label htmlFor={`crm-map-${c}`} className="label break-all">{c}</label>
        <select id={`crm-map-${c}`} value={pv.mapping[c] || ""} onChange={(e) => remap(c, e.target.value)} className="field !text-base" data-testid={`crm-import-map-${c}`}>
          <option value="">Skip this column</option>{Object.entries(pv.fields).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>
    ))}
  </div>
);

const Rows = ({ rows, testid }) => (
  <ul className="mt-3 max-h-80 overflow-y-auto border-t border-rule text-sm" data-testid={testid}>
    {rows.map((r) => (
      <li key={r.line} className="flex flex-wrap gap-x-3 gap-y-0.5 border-b border-rule py-2" data-testid={`${testid}-${r.line}`}>
        <span className="font-mono text-xs text-ink-3 w-12">Row {r.line}</span>
        <span className="min-w-0 break-all grow">{r.name || "(no name)"}{r.email ? ` · ${r.email}` : ""}</span>
        <span className={`font-mono text-xs uppercase tracking-[0.1em] ${TONE[r.status] || ""}`}>{r.status}</span>
        {r.reason && <span className="basis-full text-xs text-ink-2 pl-[3.75rem]">{r.reason}</span>}
      </li>
    ))}
  </ul>
);

const Summary = ({ s }) => (
  <p className="mt-4 text-sm" data-testid="crm-import-summary">
    Imported <b data-testid="crm-import-imported">{s.imported}</b>, updated <b data-testid="crm-import-updated">{s.updated}</b>, skipped <b data-testid="crm-import-skipped">{s.skipped}</b>, invalid <b data-testid="crm-import-invalid">{s.invalid}</b>
    {s.over_limit ? <>, over trial limit <b data-testid="crm-import-over">{s.over_limit}</b></> : null}.
    {s.sending_to_crm ? ` Sending ${s.sending_to_crm} to your CRM now; each contact below shows Sent to CRM or Not sent to CRM when done.` : ""}
  </p>
);

export const CrmImport = ({ onDone }) => {
  const [csv, setCsv] = useState("");
  const [pv, setPv] = useState(null);
  const [opts, setOpts] = useState({ update_existing: false, send_to_crm: false });
  const [done, setDone] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const preview = async (text, mapping, o = opts) => {
    setErr("");
    try { setPv((await http.post("/portal/crm/import/preview", { csv: text, mapping, ...o })).data); } catch (e) { setPv(null); setErr(errText(e)); }
  };
  const template = async () => {
    try {
      const { data } = await http.get("/portal/crm/import/template.csv", { responseType: "blob" });
      const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(data), download: "fieldwork-crm-import-template.csv" });
      a.click(); URL.revokeObjectURL(a.href);
    } catch { toast.error("We couldn't download the template. Try again in a minute."); }
  };
  const file = (e) => {
    const f = e.target.files?.[0]; e.target.value = ""; setDone(null);
    if (!f) return;
    if (!/\.csv$/i.test(f.name)) { setPv(null); setErr("That file isn't a CSV. In Excel use File, Save As, CSV UTF-8. In Google Sheets use File, Download, CSV."); return; }
    if (f.size > 2 * 1024 * 1024) { setPv(null); setErr("That file is over 2 MB. Split it into smaller files and import them one at a time."); return; }
    f.text().then((t) => { setCsv(t); preview(t); });
  };
  const setOpt = (k, v) => { const o = { ...opts, [k]: v }; setOpts(o); preview(csv, pv.mapping, o); };
  const run = async () => {
    setBusy(true);
    try {
      const { data } = await http.post("/portal/crm/import", { csv, mapping: pv.mapping, ...opts });
      setDone(data); setPv(null); setCsv(""); usageChanged(); onDone();
      const { imported: i, updated: u } = data.summary;
      toast(`Imported ${i} contact${i === 1 ? "" : "s"}${u ? `, updated ${u}` : ""}.`);
    } catch (e) { toast.error(errText(e)); } finally { setBusy(false); }
  };
  const s = pv?.summary;
  return (
    <div data-testid="crm-import">
      <div className="flex flex-wrap gap-3">
        <button type="button" onClick={template} className="btn-line !py-2" data-testid="crm-import-template"><Download size={14} aria-hidden="true" /> Download template</button>
        <label className="btn-ink !py-2 inline-flex items-center gap-2 cursor-pointer"><Upload size={14} aria-hidden="true" /> Upload CSV
          <input type="file" accept=".csv,text/csv" onChange={file} className="sr-only" data-testid="crm-import-file" /></label>
      </div>
      <Steps />
      <p className="mt-2 text-xs text-ink-3">Up to 1,000 rows and 2 MB per file. Contacts already in your records are skipped unless you choose to fill in their empty fields.</p>
      {err && <p className="err mt-3" data-testid="crm-import-error">{err}</p>}
      {pv && (
        <div className="mt-6 border-t border-ink pt-4" data-testid="crm-import-preview">
          <p className="text-sm">{pv.rows.length} rows. Check which column goes where. Nothing is saved until you import.</p>
          <Mapping pv={pv} remap={(c, v) => preview(csv, { ...pv.mapping, [c]: v })} />
          <p className="mt-4 font-mono text-xs" data-testid="crm-import-counts">{s.ready} ready · {s.existing} already exist · {s.invalid} invalid · {s.skipped} skipped{s.over_limit ? ` · ${s.over_limit} over trial limit` : ""}</p>
          <Rows rows={pv.rows} testid="crm-import-rows" />
          <label className="mt-4 flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={opts.update_existing} onChange={(e) => setOpt("update_existing", e.target.checked)} data-testid="crm-import-update-existing" /> Update existing records with new details (only fills empty fields, never replaces what's there)</label>
          {pv.crm_connected && <label className="mt-2 flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={opts.send_to_crm} onChange={(e) => setOpt("send_to_crm", e.target.checked)} data-testid="crm-import-send" /> Also send these to my CRM</label>}
          <button onClick={run} disabled={busy || !(s.ready || (opts.update_existing && s.existing))} className="btn-accent mt-4" data-testid="crm-import-run">{busy ? "Importing…" : `Import ${s.ready} contact${s.ready === 1 ? "" : "s"}${opts.update_existing && s.existing ? `, update ${s.existing}` : ""}`}</button>
        </div>
      )}
      {done && <div className="mt-6 border-t border-ink pt-4" data-testid="crm-import-result"><Summary s={done.summary} /><Rows rows={done.rows} testid="crm-import-result-rows" /></div>}
    </div>
  );
};
