import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Download, ExternalLink } from "lucide-react";
import { http, errText, fmtDate } from "@/lib/api";
import { Block, Pill, Empty } from "@/components/app/Ui";
import { ToolGate, cur } from "@/components/app/ToolGate";
import { TrialMeters, usageChanged } from "@/components/app/Trial";
import { CrmImport } from "@/components/app/CrmImport";

const STAGES = ["New lead", "Qualified", "Proposal", "Negotiation", "Won", "Lost"];
const BLANK = { first_name: "", last_name: "", email: "", phone: "", job_title: "", company: "", website: "", deal_name: "", deal_value: "", deal_stage: "", next_step: "", next_step_due: "", notes: "" };
const LAYOUT = [["first_name", "First name"], ["last_name", "Last name"], ["email", "Email", "email"], ["phone", "Phone"], ["job_title", "Job title"],
  ["company", "Company"], ["website", "Website"], ["deal_name", "Deal"], ["deal_value", "Deal value", "number"], ["next_step", "Next step"], ["next_step_due", "Next step due", "date"]];

const toBody = (f) => ({ ...f, deal_value: f.deal_value === "" || f.deal_value === null ? null : Number(f.deal_value), next_step_due: f.next_step_due || null });
const fromRec = (r) => Object.fromEntries(Object.keys(BLANK).map((k) => [k, r[k] ?? ""]));

const FieldsForm = ({ f, setF, prefix }) => (
  <div className="grid grid-cols-1 md:grid-cols-3 gap-x-6 gap-y-4">
    {LAYOUT.map(([k, l, t]) => (
      <div key={k}><label className="label" htmlFor={`${prefix}-${k}`}>{l}</label>
        <input id={`${prefix}-${k}`} type={t || "text"} step={t === "number" ? "0.01" : undefined} className="field !text-base" value={f[k] ?? ""}
          onChange={(e) => setF({ ...f, [k]: e.target.value })} data-testid={`${prefix}-${k}`} /></div>
    ))}
    <div><label className="label" htmlFor={`${prefix}-stage`}>Stage</label>
      <select id={`${prefix}-stage`} className="field !text-base" value={f.deal_stage} onChange={(e) => setF({ ...f, deal_stage: e.target.value })} data-testid={`${prefix}-deal_stage`}>
        <option value="">None</option>{STAGES.map((s) => <option key={s}>{s}</option>)}</select></div>
    <div className="md:col-span-3"><label className="label" htmlFor={`${prefix}-notes`}>Notes</label>
      <textarea id={`${prefix}-notes`} rows={2} className="field !text-sm" value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} data-testid={`${prefix}-notes`} /></div>
  </div>
);

const Extract = ({ onSaved }) => {
  const [text, setText] = useState("");
  const [f, setF] = useState(null);
  const [busy, setBusy] = useState(false);
  const [dup, setDup] = useState(null);
  const [err, setErr] = useState("");
  const run = async () => {
    setBusy(true); setErr(""); setDup(null);
    try { const { data } = await http.post("/portal/crm/extract", { text }); setF({ ...BLANK, ...Object.fromEntries(Object.entries(data).map(([k, v]) => [k, v ?? ""])) }); }
    catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  const save = async (mode) => {
    setErr("");
    try {
      const { data } = await http.post("/portal/crm/records", { ...toBody(f), mode: mode || null, match_id: dup?.match_id || null });
      setF(null); setText(""); setDup(null); usageChanged(); onSaved();
      toast(data.sync.status === "Synced" ? "Saved and sent to your CRM." : data.sync.status === "Failed" ? `Saved. CRM sync failed: ${data.sync.error}` : "Saved to your contacts.");
    } catch (e) {
      const d = e?.response?.data?.detail;
      if (e?.response?.status === 409 && d?.match_id) setDup(d); else setErr(errText(e));
    }
  };
  return (
    <div data-testid="crm-extract">
      <label className="label" htmlFor="crm-text">Paste an email, notes or a call summary</label>
      <textarea id="crm-text" rows={6} className="field !text-sm" value={text} onChange={(e) => setText(e.target.value)} data-testid="crm-extract-input" />
      <div className="mt-3 flex flex-wrap gap-3 items-center">
        <button onClick={run} disabled={busy || text.trim().length < 3} className="btn-accent" data-testid="crm-extract-button">{busy ? "Reading…" : "Extract"}</button>
        <button onClick={() => { setF({ ...BLANK }); setDup(null); }} className="btn-line" data-testid="crm-manual-button">Fill in by hand</button>
        <p className="text-xs text-ink-2">Anything the text doesn't say is left blank for you.</p>
      </div>
      {err && <p className="err" data-testid="crm-extract-error">{err}</p>}
      {f && (
        <div className="mt-8 border-t border-ink pt-6" data-testid="crm-fields">
          <FieldsForm f={f} setF={setF} prefix="crm-f" />
          {dup ? (
            <div className="mt-6 border border-vermilion p-4" data-testid="crm-duplicate">
              <p>{dup.message} ({dup.match_name})</p>
              <div className="mt-3 flex gap-3">
                <button onClick={() => save("update")} className="btn-ink" data-testid="crm-update-existing">Update existing</button>
                <button onClick={() => save("new")} className="btn-line" data-testid="crm-save-new">Save as new</button>
              </div>
            </div>
          ) : <button onClick={() => save()} className="btn-ink mt-6" data-testid="crm-save-button">Save record</button>}
        </div>
      )}
    </div>
  );
};

const SYNC_LABEL = { Synced: "Sent to CRM", Failed: "Not sent to CRM", Queued: "Sending to CRM", "Not sent": "Not sent to CRM" };

const SyncBadge = ({ r, reload, connected }) => {
  const retry = async () => { try { const { data } = await http.post(`/portal/crm/records/${r.id}/sync`); toast(data.sync.status === "Synced" ? "Sent to your CRM." : data.sync.error); reload(); } catch (e) { toast(errText(e)); } };
  const s = r.sync?.status || "Not connected";
  return (
    <span className="flex flex-wrap items-center gap-2 justify-end">
      <Pill status={s} label={SYNC_LABEL[s]} testid={`crm-sync-${r.id}`} />
      {s === "Synced" && r.sync.url && <a href={r.sync.url} target="_blank" rel="noreferrer" className="text-xs underline inline-flex items-center gap-1" data-testid={`crm-sync-link-${r.id}`}>Open <ExternalLink size={11} /></a>}
      {s === "Failed" && <span className="text-xs text-vermilion max-w-[220px] truncate" title={r.sync.error} data-testid={`crm-sync-error-${r.id}`}>{r.sync.error}</span>}
      {connected && s !== "Synced" && <button onClick={retry} className="text-xs underline" data-testid={`crm-sync-retry-${r.id}`}>{s === "Failed" ? "Retry" : "Send to CRM"}</button>}
    </span>
  );
};

const RecordRow = ({ r, reload, connected }) => {
  const [edit, setEdit] = useState(null);
  const save = async () => { try { await http.put(`/portal/crm/records/${r.id}`, toBody(edit)); setEdit(null); reload(); } catch (e) { toast(errText(e)); } };
  const del = async () => { await http.delete(`/portal/crm/records/${r.id}`); reload(); };
  const name = [r.first_name, r.last_name].filter(Boolean).join(" ") || r.email || r.company;
  return (
    <li className="border-b border-rule py-3" data-testid={`crm-row-${r.id}`}>
      <div className="grid grid-cols-12 gap-3 items-center">
        <button onClick={() => setEdit(edit ? null : fromRec(r))} className="col-span-12 sm:col-span-4 text-left" data-testid={`crm-row-open-${r.id}`}>
          <span className="block">{name}</span><span className="block text-xs text-ink-2">{[r.job_title, r.company].filter(Boolean).join(", ")}{r.email ? ` · ${r.email}` : ""}</span></button>
        <span className="col-span-6 sm:col-span-3 text-sm">{r.deal_name}{r.deal_value !== null && r.deal_value !== undefined ? ` · ${cur(r.deal_value)}` : ""}{r.deal_stage ? <span className="block text-xs text-ink-2">{r.deal_stage}</span> : null}</span>
        <span className="col-span-6 sm:col-span-2 text-xs font-mono">{r.next_step}{r.next_step_due ? <span className="block">{fmtDate(r.next_step_due)}</span> : null}</span>
        <span className="col-span-12 sm:col-span-3"><SyncBadge r={r} reload={reload} connected={connected} /></span>
      </div>
      {edit && (
        <div className="mt-4 pb-2" data-testid={`crm-edit-${r.id}`}>
          <FieldsForm f={edit} setF={setEdit} prefix={`crm-e-${r.id}`} />
          <div className="mt-4 flex gap-3"><button onClick={save} className="btn-ink" data-testid={`crm-edit-save-${r.id}`}>Save changes</button>
            <button onClick={del} className="text-sm underline underline-offset-4 text-vermilion" data-testid={`crm-delete-${r.id}`}>Delete</button></div>
        </div>
      )}
    </li>
  );
};

const Records = ({ rows, q, setQ, flt, setFlt, reload, connected }) => {
  const exportCsv = async () => {
    const { data } = await http.get("/portal/crm/records.csv", { responseType: "blob" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(data); a.download = "crm-records.csv"; a.click();
  };
  return (
    <div data-testid="crm-records">
      <div className="flex flex-wrap gap-3 items-end mb-4">
        <div className="grow min-w-[200px]"><label className="label" htmlFor="crm-q">Search</label><input id="crm-q" className="field !text-base" value={q} onChange={(e) => setQ(e.target.value)} data-testid="crm-search" /></div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={flt.has_deal} onChange={(e) => setFlt({ ...flt, has_deal: e.target.checked })} data-testid="crm-filter-deal" /> Has a deal</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={flt.due} onChange={(e) => setFlt({ ...flt, due: e.target.checked })} data-testid="crm-filter-due" /> Next step due in 7 days</label>
        <button onClick={exportCsv} className="btn-line !py-2" data-testid="crm-export"><Download size={14} /> Export CSV</button>
      </div>
      {!rows ? <p className="kicker">Loading…</p> : !rows.length ? <Empty testid="crm-empty">No records match.</Empty> : (
        <ul className="border-t border-ink" data-testid="crm-list">{rows.map((r) => <RecordRow key={r.id} r={r} reload={reload} connected={connected} />)}</ul>
      )}
    </div>
  );
};

const Connection = ({ c, setC }) => {
  const [f, setF] = useState({ provider: c.provider || "hubspot", token: "", domain: c.domain || "", auto_sync: c.auto_sync ?? true });
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const save = async (e) => {
    e.preventDefault(); setBusy(true); setMsg("");
    try { const { data } = await http.put("/portal/crm/connection", f); setC(data); setMsg(data.message); setF({ ...f, token: "" }); } catch (e2) { setMsg(errText(e2)); } finally { setBusy(false); }
  };
  const test = async () => { setBusy(true); try { const { data } = await http.post("/portal/crm/connection/test"); setC(data); setMsg(data.message); } catch (e) { setMsg(errText(e)); } finally { setBusy(false); } };
  const off = async () => { await http.delete("/portal/crm/connection"); setC({ connected: false }); setMsg(""); };
  return (
    <div data-testid="crm-connection">
      {c.connected && <p className="mb-4 font-mono text-xs" data-testid="crm-conn-saved">{c.provider === "hubspot" ? "HubSpot" : "Pipedrive"} token {c.token}{c.account ? ` · ${c.account}` : ""}{c.status === "error" ? " · not working" : ""}</p>}
      <form onSubmit={save} className="grid grid-cols-1 md:grid-cols-12 gap-4 items-end">
        <div className="md:col-span-3"><label className="label" htmlFor="crm-prov">CRM</label>
          <select id="crm-prov" className="field !text-base" value={f.provider} onChange={(e) => setF({ ...f, provider: e.target.value })} data-testid="crm-conn-provider"><option value="hubspot">HubSpot</option><option value="pipedrive">Pipedrive</option></select></div>
        <div className="md:col-span-5"><label className="label" htmlFor="crm-tok">{f.provider === "hubspot" ? "Private app access token" : "API token"}</label>
          <input id="crm-tok" type="password" autoComplete="off" className="field !text-base" value={f.token} onChange={(e) => setF({ ...f, token: e.target.value })} placeholder={c.connected ? "Leave blank to keep the saved token" : ""} data-testid="crm-conn-token" /></div>
        {f.provider === "pipedrive" && <div className="md:col-span-4"><label className="label" htmlFor="crm-dom">Company domain</label>
          <input id="crm-dom" className="field !text-base" value={f.domain} onChange={(e) => setF({ ...f, domain: e.target.value })} placeholder="yourcompany" data-testid="crm-conn-domain" /></div>}
        <label className="md:col-span-12 flex items-center gap-2 text-sm"><input type="checkbox" checked={f.auto_sync} onChange={(e) => setF({ ...f, auto_sync: e.target.checked })} data-testid="crm-conn-auto" /> Send every saved record to the CRM automatically</label>
        <div className="md:col-span-12 flex flex-wrap gap-3">
          <button disabled={busy} className="btn-accent" data-testid="crm-conn-save">{busy ? "Checking…" : "Save and test connection"}</button>
          {c.connected && <button type="button" onClick={test} disabled={busy} className="btn-line" data-testid="crm-conn-test">Test connection</button>}
          {c.connected && <button type="button" onClick={off} className="text-sm underline underline-offset-4 text-vermilion" data-testid="crm-conn-disconnect">Disconnect</button>}
        </div>
      </form>
      {msg && <p className={msg.startsWith("Connected") ? "mt-4 display text-xl" : "err"} data-testid="crm-conn-message">{msg}</p>}
      <p className="mt-4 text-sm">Have a list already? <a href="#crm-import" className="underline underline-offset-4" data-testid="crm-conn-import-link">Import from CSV</a> and choose Also send these to my CRM.</p>
      <p className="mt-4 text-xs text-ink-2 max-w-2xl">HubSpot: Settings, Integrations, Private apps, create an app with CRM contacts, companies, deals and tasks read and write scopes, then copy its access token. Pipedrive: Personal preferences, API, copy your personal API token. Tokens are stored encrypted and never shown in full.</p>
    </div>
  );
};

function CrmInner() {
  const [rows, setRows] = useState(null);
  const [q, setQ] = useState("");
  const [flt, setFlt] = useState({ has_deal: false, due: false });
  const [c, setC] = useState(null);
  const load = () => http.get("/portal/crm/records", { params: { q, ...flt } }).then(({ data }) => setRows(data));
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [q, flt]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { http.get("/portal/crm/connection").then(({ data }) => setC(data)); }, []);
  return (
    <div data-testid="crm-page">
      <TrialMeters only={["crm-data-entry"]} testid="crm-trial-meters" />
      <Block n="01" title="New record" testid="crm-new"><Extract onSaved={load} />
        <p className="mt-4 text-sm text-ink-2">Adding many at once? <a href="#crm-import" className="underline underline-offset-4" data-testid="crm-import-jump">Import from CSV</a></p></Block>
      <div id="crm-import" className="scroll-mt-24"><Block n="02" title="Import from CSV" testid="crm-import-block"><CrmImport onDone={load} /></Block></div>
      <Block n="03" title="Contacts" testid="crm-contacts"><Records rows={rows} q={q} setQ={setQ} flt={flt} setFlt={setFlt} reload={load} connected={!!c?.connected} /></Block>
      <Block n="04" title="Connect your CRM" testid="crm-connect">{c ? <Connection c={c} setC={setC} /> : <p className="kicker">Loading…</p>}</Block>
    </div>
  );
}

export function PortalCrm() {
  return <ToolGate slug="crm-data-entry"><CrmInner /></ToolGate>;
}
