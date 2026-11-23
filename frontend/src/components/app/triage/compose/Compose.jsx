import { useEffect, useRef, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { http, errText } from "@/lib/api";
import { FIELDS } from "@/lib/compose";
import { Recipients } from "./Recipients";
import { PreviewPane } from "./PreviewPane";
import { SendBar } from "./SendBar";

const EMPTY = { subject: "", notes: "", body: "", recipients: [] };

const AiNotes = ({ d, set }) => {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const go = async () => {
    setErr("");
    if (!d.notes.trim()) { setErr("Tell us what the email should say first."); return; }
    setBusy(true);
    try { const { data } = await http.post("/portal/triage/compose/ai", { subject: d.subject, notes: d.notes }, { timeout: 45000 }); set({ subject: data.subject, body: data.body }); }
    catch (e) { setErr(e?.response?.status === 422 ? errText(e) : "Could not draft the email. Your text is unchanged. Try again."); } finally { setBusy(false); }
  };
  return (
    <div className="mt-4 border border-ink p-4 bg-sheet">
      <label htmlFor="compose-notes" className="kicker">What should this email say?</label>
      <textarea id="compose-notes" rows={3} maxLength={2000} value={d.notes} onChange={(e) => set({ notes: e.target.value })} className="field !text-sm mt-2"
        placeholder="For example: We are closed Thanksgiving Day and reopen Friday at 9 AM." data-testid="compose-notes" />
      {err && <p className="err" role="alert" data-testid="compose-ai-error">{err}</p>}
      <button onClick={go} disabled={busy} className="btn-ink mt-3" data-testid="compose-ai">{busy ? "Drafting…" : "Draft with AI"}</button>
    </div>
  );
};

export const Compose = ({ id, onClose }) => {
  const [d, setD] = useState(id ? null : EMPTY);
  const [draftId, setDraftId] = useState(id || null);
  const [pv, setPv] = useState(null);
  const [saved, setSaved] = useState(true);
  const [sent, setSent] = useState(false);
  const body = useRef(null);
  const idRef = useRef(id || null);
  useEffect(() => { if (id) http.get(`/portal/triage/compose/drafts/${id}`).then(({ data }) => setD(data)); }, [id]);
  const set = (p) => { setD((x) => ({ ...x, ...p })); setSaved(false); };
  const payload = (x) => ({ subject: x.subject, notes: x.notes, body: x.body, recipients: x.recipients });
  const save = async () => {
    const p = payload(d);
    if (idRef.current) await http.put(`/portal/triage/compose/drafts/${idRef.current}`, p);
    else { const { data } = await http.post("/portal/triage/compose/drafts", p); idRef.current = data.id; setDraftId(data.id); }
    setSaved(true);
    return idRef.current;
  };
  useEffect(() => {
    if (!d || saved || sent) return undefined;
    const has = d.subject || d.notes || d.body || d.recipients.length;
    const t = setTimeout(() => { if (has) save().catch(() => {}); }, 700);
    return () => clearTimeout(t);
  }, [d, saved]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!d) return undefined;
    const t = setTimeout(() => http.post("/portal/triage/compose/preview", payload(d)).then(({ data }) => setPv(data)).catch(() => {}), 300);
    return () => clearTimeout(t);
  }, [d]); // eslint-disable-line react-hooks/exhaustive-deps
  const insert = (f) => {
    const el = body.current;
    const at = el ? el.selectionStart : d.body.length;
    set({ body: d.body.slice(0, at) + f + d.body.slice(at) });
    setTimeout(() => { el?.focus(); el?.setSelectionRange(at + f.length, at + f.length); }, 0);
  };
  if (!d) return <p className="kicker">Loading…</p>;
  const statusOf = (e) => pv?.recipients.find((r) => r.email === e)?.status;
  return (
    <section data-testid="compose" className="min-w-0">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
        <button onClick={onClose} className="text-sm underline underline-offset-4 inline-flex items-center gap-1" data-testid="compose-back"><ArrowLeft size={14} /> All messages</button>
        <span className="font-mono text-[11px] text-ink-2" data-testid="compose-saved">{sent ? "Sent" : saved ? (draftId ? "Draft saved" : "") : "Saving…"}</span>
      </div>
      <h3 className="display text-2xl sm:text-3xl">New email</h3>
      <div className="mt-6 grid lg:grid-cols-2 gap-8 min-w-0">
        <div className="min-w-0">
          <Recipients list={d.recipients} setList={(recipients) => set({ recipients })} statusOf={statusOf} crm={!!pv?.crm_access} />
          <label htmlFor="compose-subject" className="kicker block mt-6">Subject</label>
          <input id="compose-subject" maxLength={200} value={d.subject} onChange={(e) => set({ subject: e.target.value })} className="field !text-sm mt-2" data-testid="compose-subject" />
          <AiNotes d={d} set={set} />
          <label htmlFor="compose-body" className="kicker block mt-6">Body</label>
          <div className="mt-2 flex flex-wrap gap-1.5" data-testid="compose-fields">{FIELDS.map((f) => (
            <button key={f} type="button" onClick={() => insert(f)} className="font-mono text-[11px] border border-ink px-2 py-1 hover:bg-ink hover:text-paper transition-colors" data-testid={`compose-field-${f.slice(1, -1)}`}>{f}</button>))}</div>
          <p className="mt-1 text-xs text-ink-2" data-testid="compose-fields-hint">Personal fields are filled in for each person. With no first name, the greeting becomes "Hi there". You can type directly in the body.</p>
          <textarea id="compose-body" ref={body} rows={12} maxLength={10000} value={d.body} onChange={(e) => set({ body: e.target.value })} className="field !text-sm mt-2" data-testid="compose-body" />
        </div>
        <div className="min-w-0 space-y-6">
          <PreviewPane pv={pv} />
          <SendBar pv={pv} save={save} draftId={draftId || "new"} onSent={() => setSent(true)} />
        </div>
      </div>
    </section>
  );
};
