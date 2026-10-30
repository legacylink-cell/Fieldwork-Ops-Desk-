import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Upload } from "lucide-react";
import { http, errText, fmtDate, SEND_FAIL } from "@/lib/api";
import { Block, Pill, Empty } from "@/components/app/Ui";
import { ToolGate } from "@/components/app/ToolGate";
import { TrialMeters, usageChanged } from "@/components/app/Trial";

const week = (r) => `${fmtDate(r.week_start)} to ${fmtDate(r.week_end)}`;
const chg = (n) => (n.change === null || n.change === undefined ? "" : n.change === 0 ? "no change" : `${n.change > 0 ? "+" : "-"}${Math.abs(n.change).toLocaleString()}${n.pct !== null ? ` (${Math.abs(n.pct)}%)` : ""}`);

const ReportView = ({ r }) => {
  const tools = [...new Set(r.metrics.map((m) => m.tool))];
  return (
    <article className="border border-ink p-5 sm:p-8 bg-sheet" data-testid="ops-report-view">
      <p className="kicker">{r.preview ? "Preview" : "Weekly report"} · {r.timezone}{r.status && r.status !== "Sent" ? ` · ${r.status}` : ""}</p>
      {r.error && <p className="err" data-testid="ops-report-error">{r.error}</p>}
      <h3 className="display text-3xl sm:text-4xl mt-2" data-testid="ops-report-week">{week(r)}</h3>
      <p className="mt-4"><span className="display text-5xl tabular-nums" data-testid="ops-report-hours">{r.hours_saved}</span> <span className="text-ink-2">hours saved (estimate) · last week {r.prev_hours_saved}</span></p>
      <p className="mt-5 max-w-2xl leading-relaxed" data-testid="ops-report-summary">{r.summary}</p>
      {r.notes?.length > 0 && <div className="mt-5" data-testid="ops-report-notes"><p className="kicker text-vermilion">Worth a look</p><ul className="mt-2 list-disc pl-5 space-y-1">{r.notes.map((n, i) => <li key={i}>{n}</li>)}</ul></div>}
      {!r.metrics.length && <p className="mt-6 text-ink-2">No tool activity this week.</p>}
      {tools.map((t) => (
        <div key={t} className="mt-6">
          <p className="kicker">{t}</p>
          <dl className="mt-2 border-t border-ink">
            {r.metrics.filter((m) => m.tool === t).map((m) => (
              <div key={m.key} className="grid grid-cols-12 gap-2 py-2 border-b border-rule" data-testid={`ops-metric-${m.key}`}>
                <dt className="col-span-6 sm:col-span-7">{m.label}</dt>
                <dd className="col-span-3 sm:col-span-2 figure text-right" data-testid={`ops-metric-${m.key}-value`}>{m.display}</dd>
                <dd className="col-span-3 font-mono text-xs text-ink-2 text-right self-center" data-testid={`ops-metric-${m.key}-change`}>{m.change_display}</dd>
              </div>
            ))}
          </dl>
        </div>
      ))}
      {r.your_numbers?.length > 0 && (
        <div className="mt-6" data-testid="ops-your-numbers"><p className="kicker">Your numbers</p>
          <dl className="mt-2 border-t border-ink">{r.your_numbers.map((n) => (
            <div key={n.metric} className="grid grid-cols-12 gap-2 py-2 border-b border-rule"><dt className="col-span-6 sm:col-span-7">{n.metric}</dt>
              <dd className="col-span-3 sm:col-span-2 figure text-right">{n.value.toLocaleString()}</dd><dd className="col-span-3 font-mono text-xs text-ink-2 text-right self-center">{chg(n)}</dd></div>))}</dl></div>
      )}
      {r.csv_note && <p className="mt-4 err" data-testid="ops-csv-note">{r.csv_note}</p>}
      <p className="mt-6 text-xs text-ink-2">Hours saved is an estimate: {Object.entries(r.minutes_per_action || {}).map(([k, v]) => `${k.replace(/_/g, " ")} ${v} min`).join(", ")}.</p>
    </article>
  );
};

const Settings = ({ s, setS }) => {
  const [rec, setRec] = useState([...s.recipients, "", "", ""].slice(0, 3));
  const [link, setLink] = useState(s.csv_link);
  const [err, setErr] = useState("");
  const ref = useRef(null);
  const save = async () => {
    setErr("");
    try { const { data } = await http.put("/portal/ops-report/settings", { recipients: rec.filter((x) => x.trim()), csv_link: link }); setS(data); toast("Report settings saved."); }
    catch (e) { setErr(errText(e)); }
  };
  const upload = async (file) => {
    if (!file) return;
    try { const { data } = await http.post("/portal/ops-report/numbers", { csv: await file.text() }); setS(data); toast("Your numbers are saved for the next report."); }
    catch (e) { setErr(errText(e)); } finally { ref.current.value = ""; }
  };
  return (
    <div className="space-y-5" data-testid="ops-settings">
      <p className="text-sm text-ink-2">Sent every Monday at 8:00 a.m. {s.timezone} for the previous Monday to Sunday, to you and up to 3 more people.</p>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {rec.map((r, i) => <div key={i}><label className="label" htmlFor={`ops-rec-${i}`}>Extra recipient {i + 1}</label>
          <input id={`ops-rec-${i}`} type="text" className="field !text-base" value={r} onChange={(e) => setRec(rec.map((x, j) => (j === i ? e.target.value : x)))} data-testid={`ops-recipient-${i}`} /></div>)}
      </div>
      <div><label className="label" htmlFor="ops-link">Published CSV link (optional, e.g. a Google Sheet published as CSV with metric,value rows)</label>
        <input id="ops-link" className="field !text-base" value={link} onChange={(e) => setLink(e.target.value)} placeholder="https://docs.google.com/…/pub?output=csv" data-testid="ops-csv-link" /></div>
      <div className="flex flex-wrap gap-3 items-center">
        <button onClick={save} className="btn-ink" data-testid="ops-save-settings">Save settings</button>
        <input ref={ref} type="file" accept=".csv,text/csv" className="hidden" onChange={(e) => upload(e.target.files[0])} data-testid="ops-numbers-input" />
        <button onClick={() => ref.current.click()} className="btn-line" data-testid="ops-numbers-upload"><Upload size={14} /> Upload your numbers (CSV)</button>
        {s.upload?.uploaded_at && <span className="font-mono text-xs text-ink-2" data-testid="ops-numbers-saved">{Object.keys(s.upload.numbers).length} numbers uploaded {fmtDate(s.upload.uploaded_at)}</span>}
      </div>
      {err && <p className="err" data-testid="ops-settings-error">{err}</p>}
    </div>
  );
};

function OpsInner() {
  const [params] = useSearchParams();
  const [s, setS] = useState(null);
  const [list, setList] = useState(null);
  const [view, setView] = useState(null);
  const [busy, setBusy] = useState(false);
  const open = (id) => http.get(`/portal/ops-report/reports/${id}`).then(({ data }) => setView(data));
  const load = () => http.get("/portal/ops-report/reports").then(({ data }) => setList(data));
  useEffect(() => { http.get("/portal/ops-report/settings").then(({ data }) => setS(data)); load(); if (params.get("open")) open(params.get("open")); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const preview = async () => {
    setBusy(true);
    try { const { data } = await http.post("/portal/ops-report/preview", {}); setView(data); load(); usageChanged(); toast(data.sent_to?.length ? `Preview sent to ${data.sent_to.join(", ")}.` : `Report built, but the email didn't go out: ${data.error}`); }
    catch (e) { toast(errText(e, SEND_FAIL)); } finally { setBusy(false); }
  };
  return (
    <div data-testid="ops-page">
      <TrialMeters only={["weekly-ops-report"]} testid="ops-trial-meters" />
      <Block n="01" title="This week's report" testid="ops-current" right={null}>
        <div className="flex flex-wrap gap-3 items-center mb-6">
          <button onClick={preview} disabled={busy} className="btn-accent" data-testid="ops-preview-button">{busy ? "Building…" : "Send preview now"}</button>
          {s && <span className="text-sm text-ink-2">Covers {fmtDate(s.next_week_start)} to Sunday. The preview goes to you only.</span>}
        </div>
        {view ? <ReportView r={view} /> : <Empty testid="ops-no-view">Send a preview or open a report from the archive.</Empty>}
      </Block>
      <Block n="02" title="Archive" testid="ops-archive">
        {!list ? <p className="kicker">Loading…</p> : !list.length ? <Empty testid="ops-archive-empty">No reports yet.</Empty> : (
          <ul className="border-t border-ink">{list.map((r) => (
            <li key={r.id} className="border-b border-rule">
              <button onClick={() => open(r.id)} className="w-full py-3 grid grid-cols-12 gap-3 items-center text-left hover:bg-sheet" data-testid={`ops-archive-${r.id}`}>
                <span className="col-span-7 sm:col-span-5">{week(r)}</span>
                <span className="hidden sm:block sm:col-span-3 font-mono text-xs text-ink-2">{r.hours_saved ?? "-"} h saved</span>
                <span className="col-span-5 sm:col-span-4 text-right flex gap-2 justify-end">{r.preview && <Pill status="Preview" />}<Pill status={r.status} /></span>
              </button>
            </li>))}</ul>
        )}
      </Block>
      <Block n="03" title="Recipients and your numbers" testid="ops-config">{s ? <Settings s={s} setS={setS} /> : <p className="kicker">Loading…</p>}</Block>
    </div>
  );
}

export function PortalOpsReport() {
  return <ToolGate slug="weekly-ops-report"><OpsInner /></ToolGate>;
}
