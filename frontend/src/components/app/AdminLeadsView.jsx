import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Copy, Download, ChevronDown, Trash2 } from "lucide-react";
import { http, errText, fmtDate } from "@/lib/api";
import { Block } from "@/components/app/Ui";
import { Confirm } from "@/components/app/AdminDelete";

const when = (iso) => (iso ? new Date(iso).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" }) : "");
const enc = encodeURIComponent;

const Select = ({ value, onChange, options, label, testid }) => (
  <label className="block min-w-0">
    <span className="label">{label}</span>
    <select value={value} onChange={(e) => onChange(e.target.value)} className="field !text-base w-full" data-testid={testid}>
      {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
    </select>
  </label>
);

const Touch = ({ t, i, onDelete }) => (
  <li className="py-2 border-b border-rule text-sm break-words" data-testid={`lead-touch-${i}`}>
    {onDelete && <button onClick={() => onDelete(t)} className="float-right ml-2 text-ink-3 hover:text-vermilion" aria-label="Delete this entry" data-testid={`lead-touch-delete-${t.id}`}><Trash2 size={14} /></button>}
    <span className="font-mono text-xs text-ink-3">{when(t.at)}</span>{" "}
    <strong>{t.source_label}</strong>
    {t.url && <span className="text-ink-2"> · {t.url}</span>}
    {t.detail?.report_id && <> · <Link to={`/report/${t.detail.report_id}`} className="link-u text-vermilion">View report</Link></>}
    {t.detail?.title && <span className="text-ink-2"> · {t.detail.title}{t.detail.start ? `, ${when(t.detail.start)}` : ""}</span>}
    {t.detail?.message && <p className="text-ink-2 mt-1 line-clamp-3">{t.detail.message}</p>}
    {t.detail?.method && <span className="text-ink-3"> · {t.detail.method}</span>}
    {t.detail?.step && t.source === "audit_started" && <span className="text-ink-3"> · reached {t.detail.step}</span>}
  </li>
);

const Person = ({ p, statuses, onSaved, picked, onPick }) => {
  const [open, setOpen] = useState(false);
  const [tl, setTl] = useState(null);
  const [f, setF] = useState({ status: p.status, notes: p.notes });
  const [del, setDel] = useState(false);
  const [entry, setEntry] = useState(null);
  const id = p.email.replace(/[^a-z0-9]/gi, "-");
  const loadTl = useCallback(() => http.get(`/admin/leads/person/${enc(p.email)}`).then((r) => setTl(r.data)).catch(() => setTl([])), [p.email]);
  useEffect(() => { if (open && !tl) loadTl(); }, [open, tl, loadTl]);
  const save = async () => {
    try { await http.put(`/admin/leads/person/${enc(p.email)}`, f); toast("Lead saved."); onSaved(); } catch (e) { toast(errText(e)); }
  };
  const remove = async () => {
    try { const { data } = await http.post("/admin/leads/delete", { emails: [p.email], confirm: p.email }); toast(data.message); setDel(false); onSaved(); }
    catch (e) { toast.error(errText(e)); }
  };
  const removeEntry = async () => {
    try { const { data } = await http.post(`/admin/leads/touchpoints/${entry.id}/delete`); toast(data.message); setEntry(null); loadTl(); onSaved(); }
    catch (e) { toast.error(errText(e)); }
  };
  return (
    <li className="border-b border-ink flex gap-3" data-testid={`lead-row-${id}`}>
      <input type="checkbox" checked={picked} onChange={(e) => onPick(e.target.checked)} className="mt-5 shrink-0" aria-label={`Select ${p.email}`} data-testid={`lead-select-${id}`} />
      <div className="flex-1 min-w-0">
      <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="w-full text-left py-4 grid grid-cols-1 sm:grid-cols-12 gap-2 sm:gap-4 items-start" data-testid={`lead-toggle-${id}`}>
        <span className="sm:col-span-4 min-w-0">
          <span className="block font-semibold">{p.name || p.email}</span>
          <span className="block text-sm text-ink-2 break-all" data-testid={`lead-email-${id}`}>{p.email}</span>
          {(p.company || p.website) && <span className="block text-xs text-ink-3 break-all">{[p.company, p.website].filter(Boolean).join(" · ")}</span>}
        </span>
        <span className="sm:col-span-4 flex flex-wrap gap-1.5" data-testid={`lead-sources-${id}`}>
          {p.source_labels.map((s) => <span key={s} className="font-mono text-[10px] uppercase tracking-[0.1em] border border-ink/40 px-1.5 py-0.5">{s}</span>)}
        </span>
        <span className="sm:col-span-3 text-sm">
          <span className="block" data-testid={`lead-account-${id}`}>{p.account}</span>
          <span className="block font-mono text-xs text-ink-3">Last {fmtDate(p.last_activity)} · first {fmtDate(p.first_seen)}</span>
        </span>
        <span className="sm:col-span-1 flex items-center justify-between sm:justify-end gap-2">
          <span className="font-mono text-[11px] uppercase text-vermilion" data-testid={`lead-status-${id}`}>{p.status}</span>
          <ChevronDown size={16} className={`transition-transform duration-200 ${open ? "rotate-180" : ""}`} aria-hidden="true" />
        </span>
      </button>
      {open && (
        <div className="pb-5 grid grid-cols-1 lg:grid-cols-2 gap-6" data-testid={`lead-detail-${id}`}>
          <div>
            <p className="kicker mb-2">Timeline</p>
            {!tl ? <p className="text-sm text-ink-3">Loading…</p> : <ul>{tl.map((t, i) => <Touch key={t.id} t={t} i={i} onDelete={setEntry} />)}</ul>}
          </div>
          <div className="space-y-3">
            <Select label="Status" value={f.status} onChange={(v) => setF({ ...f, status: v })} options={statuses.map((s) => [s, s])} testid={`lead-status-select-${id}`} />
            <label className="block"><span className="label">Notes</span>
              <textarea value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} rows={4} maxLength={5000} className="field !text-base w-full" data-testid={`lead-notes-${id}`} /></label>
            <div className="flex flex-wrap gap-2">
              <button onClick={save} className="btn-accent" data-testid={`lead-save-${id}`}>Save</button>
              <button onClick={() => setDel(true)} className="btn-line inline-flex items-center gap-2" data-testid={`lead-delete-${id}`}><Trash2 size={14} />Delete lead</button>
            </div>
            {p.account !== "No account" && <p className="text-xs text-ink-3">Deleting the lead never deletes their client account.</p>}
          </div>
        </div>
      )}
      </div>
      <Confirm open={del} onClose={() => setDel(false)} title={`Delete the lead ${p.email}?`} typed={p.email} confirmLabel="Move to trash" testid={`lead-delete-dialog-${id}`} onConfirm={remove}>
        <p>Removes {p.touchpoints} timeline entr{p.touchpoints === 1 ? "y" : "ies"}, the status and notes, and any audit or contact submissions for this email. It goes to the 30-day trash.</p>
      </Confirm>
      <Confirm open={!!entry} onClose={() => setEntry(null)} title="Delete this entry?" confirmLabel="Delete" testid={`lead-touch-delete-dialog-${id}`} onConfirm={removeEntry}>
        <p>{entry?.source_label}, {when(entry?.at)}. Only this entry goes to the 30-day trash; the rest of the lead stays.</p>
      </Confirm>
    </li>
  );
};

const Anonymous = () => {
  const [rows, setRows] = useState(null);
  const [sel, setSel] = useState([]);
  const [del, setDel] = useState(false);
  const load = useCallback(() => http.get("/admin/leads/anonymous").then((r) => setRows(r.data)).catch(() => setRows([])), []);
  useEffect(() => { load(); }, [load]);
  const remove = async () => {
    try { const { data } = await http.post("/admin/leads/delete", { anonymous_ids: sel, confirm: "DELETE" }); toast(data.message); setSel([]); setDel(false); load(); }
    catch (e) { toast.error(errText(e)); }
  };
  if (!rows) return <p className="kicker">Loading…</p>;
  if (!rows.length) return <p className="text-ink-2" data-testid="anon-empty">No anonymous attempts yet.</p>;
  return (
    <>
      <div className="flex flex-wrap items-center gap-3 mb-2">
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={sel.length === rows.length} onChange={(e) => setSel(e.target.checked ? rows.map((r) => r.id) : [])} data-testid="anon-select-all" />Select all</label>
        <button disabled={!sel.length} onClick={() => setDel(true)} className="btn-line !py-1.5 inline-flex items-center gap-2" data-testid="anon-delete-selected"><Trash2 size={14} />Delete selected ({sel.length})</button>
      </div>
      <ul data-testid="anon-list">
        {rows.map((t, i) => (
          <li key={t.id} className="py-3 border-b border-rule text-sm break-words flex gap-3" data-testid={`anon-row-${i}`}>
            <input type="checkbox" checked={sel.includes(t.id)} onChange={(e) => setSel(e.target.checked ? [...sel, t.id] : sel.filter((x) => x !== t.id))} className="mt-1 shrink-0" aria-label="Select attempt" data-testid={`anon-select-${i}`} />
            <div className="min-w-0"><span className="font-mono text-xs text-ink-3">{when(t.at)}</span> <strong>{t.source_label}</strong>
              <span className="block text-ink-2" data-testid={`anon-url-${i}`}>{t.url || t.company || "No website given"}</span>
              {t.detail?.step && <span className="text-ink-3 text-xs">Reached {t.detail.step}</span>}</div>
          </li>
        ))}
      </ul>
      <Confirm open={del} onClose={() => setDel(false)} title={`Delete ${sel.length} anonymous attempt${sel.length === 1 ? "" : "s"}?`} typed="DELETE" confirmLabel="Move to trash" testid="anon-delete-dialog" onConfirm={remove}>
        <p>They go to the 30-day trash and can be restored from Overview, Trash.</p>
      </Confirm>
    </>
  );
};

const Webhook = ({ url, secret }) => (
  <details className="mt-8 border-t border-rule pt-4 text-sm" data-testid="leads-webhook">
    <summary className="cursor-pointer font-semibold">Record booked calls from Cal.com</summary>
    <p className="mt-2 text-ink-2">In Cal.com, open Settings, Developer, Webhooks, add a webhook with this address and the Booking created and Booking rescheduled events.</p>
    <div className="mt-2 flex items-center gap-2 min-w-0">
      <code className="font-mono text-xs bg-paper border border-rule px-2 py-1 break-all" data-testid="leads-webhook-url">{url}</code>
      <button onClick={() => navigator.clipboard.writeText(url).then(() => toast("Copied."))} className="btn-line !py-1 !px-2" aria-label="Copy webhook address" data-testid="leads-webhook-copy"><Copy size={14} /></button>
    </div>
    <p className="mt-2 text-ink-3" data-testid="leads-webhook-secret">{secret ? "Signature check is on." : "Tip: set a secret in Cal.com and add the same value as CALCOM_WEBHOOK_SECRET so only Cal.com can post bookings."}</p>
  </details>
);

export const AdminLeadsView = () => {
  const [tab, setTab] = useState("people");
  const [q, setQ] = useState("");
  const [source, setSource] = useState("");
  const [status, setStatus] = useState("");
  const [d, setD] = useState(null);
  const [sel, setSel] = useState([]);
  const [bulk, setBulk] = useState(false);
  const qs = `q=${enc(q.trim())}&source=${source}&status=${status}`;
  const load = useCallback(() => http.get(`/admin/leads?${qs}`).then((r) => setD(r.data)).catch((e) => toast(errText(e))), [qs]);
  useEffect(() => { setSel([]); }, [qs]);
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [load]);
  const bulkDelete = async () => {
    try { const { data } = await http.post("/admin/leads/delete", { emails: sel, confirm: "DELETE" }); toast(data.message); setSel([]); setBulk(false); load(); }
    catch (e) { toast.error(errText(e)); }
  };
  const exportCsv = async () => {
    try {
      const { data } = await http.get(`/admin/leads/export.csv?${qs}`, { responseType: "blob" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(data); a.download = "fieldwork-leads.csv"; a.click(); URL.revokeObjectURL(a.href);
    } catch (e) { toast(errText(e)); }
  };
  const tabBtn = (v, l) => (
    <button onClick={() => setTab(v)} className={`btn !py-1.5 !px-3 !text-xs border ${tab === v ? "bg-ink text-paper border-ink" : "border-ink/40"}`} data-testid={`leads-tab-${v}`}>{l}</button>
  );
  return (
    <Block n="·" title="Leads" testid="admin-leads" right={<div className="flex gap-2">{tabBtn("people", "People")}{tabBtn("anonymous", "Anonymous attempts")}</div>}>
      {tab === "anonymous" ? <Anonymous /> : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-end">
            <label className="block sm:col-span-2 lg:col-span-1"><span className="label">Search</span>
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Email, name, company, website" className="field !text-base w-full" data-testid="leads-search" /></label>
            <Select label="Source" value={source} onChange={setSource} testid="leads-filter-source"
              options={[["", "All sources"], ...Object.entries(d?.sources || {})]} />
            <Select label="Status" value={status} onChange={setStatus} testid="leads-filter-status"
              options={[["", "All statuses"], ...(d?.statuses || []).map((s) => [s, s])]} />
            <button onClick={exportCsv} className="btn-line inline-flex items-center justify-center gap-2" data-testid="leads-export"><Download size={14} />Export CSV</button>
          </div>
          <p className="mt-4 font-mono text-xs uppercase tracking-[0.12em] text-ink-3" data-testid="leads-count">{d ? `${d.people.length} ${d.people.length === 1 ? "person" : "people"}` : "Loading…"}</p>
          {d && d.people.length > 0 && (
            <div className="mt-2 flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={sel.length > 0 && sel.length === d.people.length} onChange={(e) => setSel(e.target.checked ? d.people.map((p) => p.email) : [])} data-testid="leads-select-all" />Select all</label>
              <button disabled={!sel.length} onClick={() => setBulk(true)} className="btn-line !py-1.5 inline-flex items-center gap-2" data-testid="leads-delete-selected"><Trash2 size={14} />Delete selected ({sel.length})</button>
            </div>
          )}
          {d && (d.people.length === 0 ? <p className="mt-6 text-ink-2" data-testid="admin-leads-empty">No leads match.</p> : (
            <ul className="mt-2 border-t border-ink" data-testid="leads-list">
              {d.people.map((p) => <Person key={p.email} p={p} statuses={d.statuses} onSaved={load} picked={sel.includes(p.email)}
                onPick={(v) => setSel(v ? [...sel, p.email] : sel.filter((x) => x !== p.email))} />)}
            </ul>
          ))}
          <Confirm open={bulk} onClose={() => setBulk(false)} title={`Delete ${sel.length} lead${sel.length === 1 ? "" : "s"}?`} typed="DELETE" confirmLabel="Move to trash" testid="leads-bulk-delete-dialog" onConfirm={bulkDelete}>
            <p>Their timelines, status and notes, and audit or contact submissions go to the 30-day trash. Client accounts are never deleted here.</p>
            <p className="text-xs text-ink-3 break-all">{sel.slice(0, 8).join(", ")}{sel.length > 8 ? ` and ${sel.length - 8} more` : ""}</p>
          </Confirm>
          {d && <Webhook url={d.webhook_url} secret={d.webhook_secret_set} />}
        </>
      )}
    </Block>
  );
};
