import { useEffect, useState } from "react";
import { toast } from "sonner";
import { ArrowUp, ArrowDown, X, Plus, FileDown } from "lucide-react";
import { http, errText, fmtDate, SEND_FAIL } from "@/lib/api";
import { Block, Pill, Empty } from "@/components/app/Ui";
import { ToolGate, openPdf } from "@/components/app/ToolGate";
import { TrialMeters, usageChanged } from "@/components/app/Trial";

const TYPES = [["short_text", "Short text"], ["long_text", "Long text"], ["email", "Email"], ["phone", "Phone"], ["date", "Date"], ["single_choice", "Single choice"], ["multiple_choice", "Multiple choice"], ["checkbox", "Checkbox"]];
const nid = () => Math.random().toString(36).slice(2, 10);
const hasBlank = (s) => /\[To confirm:[^\]]*\]/.test(s || "");

const Area = ({ label, value, onChange, rows = 3, testid }) => (
  <div><label className="label">{label}</label>
    <textarea rows={rows} className={`field !text-base ${hasBlank(value) ? "!border-vermilion" : ""}`} value={value} onChange={(e) => onChange(e.target.value)} data-testid={testid} />
    {hasBlank(value) && <p className="font-mono text-xs text-vermilion mt-1">Has a blank to fill: [To confirm: …]</p>}</div>
);

const ListEdit = ({ items, setItems, render, blank, testid, addLabel }) => (
  <div data-testid={testid}>
    <ul className="space-y-3">{items.map((it, i) => (
      <li key={i} className="flex gap-3 items-start" data-testid={`${testid}-${i}`}>
        <div className="flex-1">{render(it, (p) => setItems(items.map((x, j) => (j === i ? (typeof x === "string" ? p : { ...x, ...p }) : x))))}</div>
        <button type="button" onClick={() => setItems(items.filter((_, j) => j !== i))} aria-label="Remove" className="mt-2 text-vermilion" data-testid={`${testid}-${i}-remove`}><X size={15} /></button>
      </li>
    ))}</ul>
    <button type="button" onClick={() => setItems([...items, blank])} className="mt-3 text-sm underline underline-offset-4" data-testid={`${testid}-add`}><Plus size={13} className="inline" /> {addLabel}</button>
  </div>
);

const FieldRow = ({ f, i, n, upd, move, del }) => (
  <li className="py-4 border-b border-rule grid grid-cols-12 gap-3 items-start" data-testid={`onb-field-${i}`}>
    <input className="col-span-12 md:col-span-5 field !text-base !py-1" value={f.label} onChange={(e) => upd({ label: e.target.value })} aria-label="Question" data-testid={`onb-field-${i}-label`} />
    <select className="col-span-6 md:col-span-3 field !text-base !py-1" value={f.type} onChange={(e) => upd({ type: e.target.value, options: e.target.value.endsWith("choice") ? (f.options.length ? f.options : ["Option 1", "Option 2"]) : [] })} data-testid={`onb-field-${i}-type`}>
      {TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
    <label className="col-span-4 md:col-span-2 flex items-center gap-2 text-sm pt-2"><input type="checkbox" checked={f.required} onChange={(e) => upd({ required: e.target.checked })} data-testid={`onb-field-${i}-required`} /> Required</label>
    <div className="col-span-2 md:col-span-2 flex gap-2 justify-end pt-2">
      <button type="button" disabled={i === 0} onClick={() => move(-1)} aria-label="Move up"><ArrowUp size={15} /></button>
      <button type="button" disabled={i === n - 1} onClick={() => move(1)} aria-label="Move down"><ArrowDown size={15} /></button>
      <button type="button" onClick={del} aria-label="Remove field" className="text-vermilion" data-testid={`onb-field-${i}-remove`}><X size={15} /></button>
    </div>
    {f.type.endsWith("choice") && (
      <input className="col-span-12 field !text-sm !py-1" value={f.options.join(", ")} onChange={(e) => upd({ options: e.target.value.split(",").map((s) => s.trimStart()) })}
        placeholder="Options, separated by commas" aria-label="Options" data-testid={`onb-field-${i}-options`} />
    )}
  </li>
);

const SendForm = ({ t, onSent }) => {
  const [f, setF] = useState({ name: "", email: "", reminders_on: false });
  const [busy, setBusy] = useState(false);
  const go = async (e) => {
    e.preventDefault(); setBusy(true);
    try { const { data } = await http.post(`/portal/onboarding/templates/${t.id}/send`, f); toast(`Welcome pack sent to ${data.customer.email}.`); setF({ name: "", email: "", reminders_on: false }); onSent(); }
    catch (e2) { toast(errText(e2, SEND_FAIL)); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={go} className="mt-8 border border-ink p-5 grid grid-cols-1 md:grid-cols-3 gap-4 items-end" data-testid="onb-send-form">
      <p className="md:col-span-3 kicker">Send this pack to a new customer</p>
      <div><label className="label" htmlFor="os-name">Customer name</label><input id="os-name" required className="field !text-base" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid="onb-send-name" /></div>
      <div><label className="label" htmlFor="os-email">Customer email</label><input id="os-email" type="email" required className="field !text-base" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} data-testid="onb-send-email" /></div>
      <button className="btn-accent" disabled={busy} data-testid="onb-send-submit">{busy ? "Sending…" : "Send welcome pack"}</button>
      <label className="md:col-span-3 flex items-center gap-2 text-sm"><input type="checkbox" checked={f.reminders_on} onChange={(e) => setF({ ...f, reminders_on: e.target.checked })} data-testid="onb-send-reminders" /> Remind them at 2 and 5 days if the form isn't done</label>
    </form>
  );
};

const Editor = ({ t0, onSaved, onClose, onSent }) => {
  const [t, setT] = useState(t0);
  const [saving, setSaving] = useState(false);
  useEffect(() => setT(t0), [t0]);
  const pk = t.pack;
  const setPack = (p) => setT({ ...t, pack: { ...pk, ...p } });
  const save = async () => {
    setSaving(true);
    try {
      const body = { name: t.name, pack: { ...pk, checklist: pk.checklist.filter((c) => c.trim()) }, form: t.form.map((f) => ({ ...f, options: f.options.map((o) => o.trim()).filter(Boolean) })) };
      const { data } = await http.put(`/portal/onboarding/templates/${t.id}`, body); setT(data); onSaved(data); toast("Template saved.");
    } catch (e) { toast(errText(e)); } finally { setSaving(false); }
  };
  const form = t.form;
  const setField = (i, p) => setT({ ...t, form: form.map((f, j) => (j === i ? { ...f, ...p } : f)) });
  const move = (i, d) => { const fs = [...form]; [fs[i], fs[i + d]] = [fs[i + d], fs[i]]; setT({ ...t, form: fs }); };
  return (
    <Block n="02" title="Edit pack" testid="onb-editor" right={<button onClick={onClose} className="text-sm underline underline-offset-4" data-testid="onb-editor-close">Close</button>}>
      <div className="space-y-6">
        <div><label className="label" htmlFor="onb-name">Template name</label><input id="onb-name" className="field" value={t.name} onChange={(e) => setT({ ...t, name: e.target.value })} data-testid="onb-template-name" /></div>
        <Area label="Welcome letter" rows={8} value={pk.welcome} onChange={(v) => setPack({ welcome: v })} testid="onb-welcome" />
        <div><p className="label">What to expect</p>
          <ListEdit items={pk.timeline} setItems={(v) => setPack({ timeline: v })} blank={{ step: "", detail: "" }} testid="onb-timeline" addLabel="Add a step"
            render={(it, u) => <div className="grid grid-cols-1 md:grid-cols-3 gap-2"><input className="field !text-base !py-1" value={it.step} onChange={(e) => u({ step: e.target.value })} aria-label="Step" />
              <input className={`md:col-span-2 field !text-base !py-1 ${hasBlank(it.detail) ? "!border-vermilion" : ""}`} value={it.detail} onChange={(e) => u({ detail: e.target.value })} aria-label="Detail" /></div>} /></div>
        <div><p className="label">Checklist</p>
          <ListEdit items={pk.checklist} setItems={(v) => setPack({ checklist: v })} blank="" testid="onb-checklist" addLabel="Add an item"
            render={(it, u) => <input className="field !text-base !py-1" value={it} onChange={(e) => u(e.target.value)} aria-label="Checklist item" />} /></div>
        <div><p className="label">FAQs</p>
          <ListEdit items={pk.faqs} setItems={(v) => setPack({ faqs: v })} blank={{ q: "", a: "" }} testid="onb-faqs" addLabel="Add a question"
            render={(it, u) => <div className="space-y-1"><input className="field !text-base !py-1 font-medium" value={it.q} onChange={(e) => u({ q: e.target.value })} aria-label="Question" />
              <textarea rows={2} className={`field !text-sm ${hasBlank(it.a) ? "!border-vermilion" : ""}`} value={it.a} onChange={(e) => u({ a: e.target.value })} aria-label="Answer" /></div>} /></div>
        <Area label="Contact block" value={pk.contact} onChange={(v) => setPack({ contact: v })} testid="onb-contact" />
        <div><p className="label">Intake form</p>
          <ul className="border-t border-ink" data-testid="onb-form-fields">{form.map((f, i) => <FieldRow key={f.id} f={f} i={i} n={form.length} upd={(p) => setField(i, p)} move={(d) => move(i, d)} del={() => setT({ ...t, form: form.filter((_, j) => j !== i) })} />)}</ul>
          <button type="button" onClick={() => setT({ ...t, form: [...form, { id: nid(), label: "New question", type: "short_text", required: false, options: [] }] })} className="btn-line !py-2 mt-3" data-testid="onb-add-field"><Plus size={14} /> Add a field</button></div>
      </div>
      <div className="mt-8 flex flex-wrap gap-3">
        <button onClick={save} disabled={saving} className="btn-ink" data-testid="onb-save">{saving ? "Saving…" : "Save template"}</button>
        <button onClick={() => openPdf(`/portal/onboarding/templates/${t.id}/pdf`, "welcome-pack.pdf").catch((e) => toast(errText(e)))} className="btn-line" data-testid="onb-pdf"><FileDown size={15} /> PDF preview</button>
      </div>
      <SendForm t={t} onSent={onSent} />
    </Block>
  );
};

const Sends = ({ sends, reload }) => {
  const [open, setOpen] = useState(null);
  const toggle = async (s) => { await http.patch(`/portal/onboarding/sends/${s.id}`, { reminders_on: !s.reminders_on }); reload(); };
  if (!sends.length) return <Empty testid="onb-sends-empty">Nothing sent yet.</Empty>;
  return (
    <ul className="border-t border-ink">{sends.map((s) => (
      <li key={s.id} className="border-b border-rule" data-testid={`onb-send-${s.id}`}>
        <button onClick={() => setOpen(open === s.id ? null : s.id)} className="w-full py-3 grid grid-cols-12 gap-3 items-center text-left hover:bg-sheet">
          <span className="col-span-6 sm:col-span-4">{s.customer.name} <span className="font-mono text-xs text-ink-2">{s.customer.email}</span></span>
          <span className="col-span-6 sm:col-span-4 text-sm">{s.template_name}</span>
          <span className="col-span-6 sm:col-span-2 font-mono text-xs text-ink-2">{fmtDate(s.sent_at)}</span>
          <span className="col-span-6 sm:col-span-2 text-right"><Pill status={s.status} testid={`onb-send-${s.id}-status`} /></span>
        </button>
        {open === s.id && (
          <div className="pb-4 text-sm" data-testid={`onb-send-${s.id}-detail`}>
            {s.answers ? <dl className="grid grid-cols-1 md:grid-cols-2 gap-x-8 gap-y-2">{s.answers.map((a) => <div key={a.id}><dt className="kicker">{a.label}</dt><dd>{Array.isArray(a.value) ? (a.value.length ? a.value.join(", ") : "(blank)") : a.value === true ? "Yes" : a.value === false ? "No" : a.value || "(blank)"}</dd></div>)}</dl>
              : <label className="flex items-center gap-2"><input type="checkbox" checked={s.reminders_on} onChange={() => toggle(s)} data-testid={`onb-send-${s.id}-reminders`} /> Reminders at 2 and 5 days{s.reminders_sent.length ? ` (sent: day ${s.reminders_sent.join(", day ")})` : ""}</label>}
          </div>
        )}
      </li>
    ))}</ul>
  );
};

function OnbInner() {
  const [tpls, setTpls] = useState(null);
  const [sends, setSends] = useState([]);
  const [open, setOpen] = useState(null);
  const [service, setService] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const loadSends = () => http.get("/portal/onboarding/sends").then(({ data }) => setSends(data));
  useEffect(() => { http.get("/portal/onboarding/templates").then(({ data }) => setTpls(data)); loadSends(); }, []);
  const gen = async (e) => {
    e.preventDefault(); setBusy(true); setErr("");
    try {
      const { data } = await http.post("/portal/onboarding/generate", { service });
      setTpls((ts) => [data, ...(ts || [])]); setOpen(data.id); setService(""); usageChanged();
    } catch (e2) { setErr(errText(e2)); } finally { setBusy(false); }
  };
  const sel = tpls?.find((t) => t.id === open);
  return (
    <div data-testid="onboarding-page">
      <TrialMeters only={["client-onboarding-docs"]} testid="onb-trial-meters" />
      {sel ? <Editor t0={sel} onSaved={(d) => setTpls(tpls.map((x) => (x.id === d.id ? d : x)))} onClose={() => setOpen(null)} onSent={loadSends} /> : (
        <Block n="01" title="New onboarding pack" testid="onb-generate">
          <form onSubmit={gen}>
            <label className="label" htmlFor="onb-service">Describe the service a new customer is starting</label>
            <textarea id="onb-service" rows={3} required minLength={3} className="field !text-base" placeholder="For example: monthly bookkeeping for small cafes" value={service} onChange={(e) => setService(e.target.value)} data-testid="onb-service" />
            <button className="btn-accent mt-4" disabled={busy} data-testid="onb-generate-submit">{busy ? "Writing your pack…" : "Generate onboarding pack"}</button>
            {err && <p className="err" data-testid="onb-generate-error">{err}</p>}
          </form>
        </Block>
      )}
      <Block n={sel ? "03" : "02"} title="Templates" testid="onb-templates">
        {!tpls ? <p className="kicker">Loading…</p> : !tpls.length ? <Empty testid="onb-templates-empty">No templates yet.</Empty> : (
          <ul className="border-t border-ink">{tpls.map((t) => (
            <li key={t.id} className="border-b border-rule"><button onClick={() => setOpen(t.id)} className="w-full py-3 flex justify-between text-left hover:bg-sheet" data-testid={`onb-template-${t.id}`}>
              <span>{t.name}</span><span className="font-mono text-xs text-ink-2">{t.form.length} questions · sent {t.sends} time{t.sends === 1 ? "" : "s"}</span></button></li>
          ))}</ul>
        )}
      </Block>
      <Block n={sel ? "04" : "03"} title="Sent packs" testid="onb-sends"><Sends sends={sends} reload={loadSends} /></Block>
    </div>
  );
}

export function PortalOnboarding() {
  return <ToolGate slug="client-onboarding-docs"><OnbInner /></ToolGate>;
}
