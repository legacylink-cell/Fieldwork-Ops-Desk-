import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Copy, ArrowLeft } from "lucide-react";
import { http, errText, SEND_FAIL } from "@/lib/api";
import { Pill } from "@/components/app/Ui";
import { CATS, PRIS, NO_REPLY, when, plural, pointsOf } from "@/lib/triage";
import { NotesBox, Points, RuleLine } from "./GuidedReply";
import { Confirm } from "./Confirm";

const copy = (t, msg) => { navigator.clipboard?.writeText(t); toast(msg); };

const NoReply = ({ m, onDraft }) => {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const go = async () => {
    setErr(""); setBusy(true);
    try { const { data } = await http.post(`/portal/triage/messages/${m.id}/needs-reply`, {}, { timeout: 45000 }); onDraft(data); toast("Moved to Open with a draft reply."); }
    catch (e) { setErr(errText(e, "Could not draft a reply. Try again.")); } finally { setBusy(false); }
  };
  return (
    <div className="mt-6 border border-ink p-4" data-testid="triage-no-reply">
      <p className="kicker">No reply needed</p>
      <p className="mt-1 text-sm">{m.auto_reason ? `Filed automatically: ${m.auto_reason.charAt(0).toLowerCase()}${m.auto_reason.slice(1)}.` : "Filed as not needing a reply."} No draft was written.</p>
      {err && <p className="err" role="alert">{err}</p>}
      <button onClick={go} disabled={busy} className="btn-ink mt-3" data-testid="triage-needs-reply">{busy ? "Drafting…" : "Needs a reply"}</button>
    </div>
  );
};

export const TriageView = ({ m, onBack, onChange, rules, onEditRule }) => {
  const [draft, setDraft] = useState(m.draft);
  const [saved, setSaved] = useState(m.draft);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [ask, setAsk] = useState(false);
  useEffect(() => { setDraft(m.draft); setSaved(m.draft); setErr(""); }, [m.id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (draft === saved) return undefined;
    const t = setTimeout(() => http.patch(`/portal/triage/messages/${m.id}`, { draft }).then(() => setSaved(draft)).catch(() => {}), 700);
    return () => clearTimeout(t);
  }, [draft, saved, m.id]);
  const apply = (data) => { setDraft(data.draft); setSaved(data.draft); onChange(data); };
  const patch = async (b) => { const { data } = await http.patch(`/portal/triage/messages/${m.id}`, b); onChange(data); };
  const points = pointsOf(draft);
  const send = async (force) => {
    setErr(""); setAsk(false);
    if (points.length && !force) { setAsk(true); return; }
    setBusy(true);
    try { const { data } = await http.post(`/portal/triage/messages/${m.id}/reply`, { draft, confirm_anyway: !!force }); apply(data); toast(`Reply sent to ${m.from_email}.`); }
    catch (e) { setErr(errText(e, SEND_FAIL)); } finally { setBusy(false); }
  };
  const open = m.status !== NO_REPLY;
  return (
    <article data-testid="triage-view" className="min-w-0">
      <button onClick={onBack} className="text-sm underline underline-offset-4 inline-flex items-center gap-1 mb-4" data-testid="triage-back"><ArrowLeft size={14} /> All messages</button>
      <h3 className="display text-2xl sm:text-3xl break-words" data-testid="triage-view-subject">{m.subject}</h3>
      <p className="mt-1 text-sm text-ink-2 break-all">{m.from_name ? `${m.from_name} · ` : ""}{m.from_email} · {when(m.received_at)}</p>
      <p className="mt-4 border-l-4 border-vermilion pl-3" data-testid="triage-view-summary">{m.summary}</p>
      <div className="mt-4 flex flex-wrap gap-3">
        <select value={m.category} onChange={(e) => patch({ category: e.target.value })} className="field !w-auto !text-sm" aria-label="Category" data-testid="triage-view-category">{CATS.map((c) => <option key={c}>{c}</option>)}</select>
        <select value={m.priority} onChange={(e) => patch({ priority: e.target.value })} className="field !w-auto !text-sm" aria-label="Priority" data-testid="triage-view-priority">{PRIS.map((c) => <option key={c}>{c}</option>)}</select>
        <span className="self-center"><Pill status={m.status} testid="triage-view-status" /></span>
      </div>
      <p className="kicker mt-6">Original email</p>
      <pre className="mt-2 whitespace-pre-wrap break-words font-sans text-sm bg-sheet border border-rule p-4 max-h-80 overflow-auto" data-testid="triage-view-body">{m.body || "(no message text)"}</pre>
      {m.attachments?.length > 0 && <p className="mt-2 text-xs text-ink-2">Attachments: {m.attachments.join(", ")}</p>}
      {!open ? <NoReply m={m} onDraft={apply} /> : (
        <>
          <p className="kicker mt-8">Your reply</p>
          <div className="mt-2"><NotesBox m={m} onDraft={apply} /></div>
          <RuleLine m={m} rules={rules} onEditRule={onEditRule} onDraft={apply} />
          <Points m={m} draft={draft} points={points} onDraft={apply} />
          {m.error && <p className="err mt-4">{m.error}</p>}
          <div className="mt-6 flex flex-wrap items-baseline justify-between gap-2">
            <label htmlFor="triage-draft" className="kicker">Draft reply</label>
            <span className="font-mono text-[11px] text-ink-2" data-testid="triage-draft-saved">{draft === saved ? "Draft saved" : "Saving…"}</span>
          </div>
          <p className="text-sm text-ink-2 mt-1" data-testid="triage-draft-hint">You can also type directly in the draft.</p>
          <textarea id="triage-draft" rows={10} className="field !text-sm mt-2" value={draft} onChange={(e) => setDraft(e.target.value)} aria-label="Draft reply" data-testid="triage-view-draft" />
        </>
      )}
      {err && <p className="err" role="alert" data-testid="triage-send-error">{err}</p>}
      <div className="mt-4 flex flex-wrap items-center gap-3">
        {open && <button onClick={() => send(false)} disabled={busy || m.status === "Over limit" || !draft.trim()} className="btn-accent" data-testid="triage-send-reply">{busy ? "Sending…" : "Send reply"}</button>}
        {open && points.length > 0 && <span className="text-sm text-vermilion font-medium" data-testid="triage-points-left">{plural(points.length, "point")} still to confirm</span>}
        {open && <button onClick={() => copy(draft, "Reply copied.")} className="btn-line" data-testid="triage-copy-reply"><Copy size={14} /> Copy reply</button>}
        {m.status !== "Done" && <button onClick={() => patch({ status: "Done", draft })} className="btn-line" data-testid="triage-mark-done">Mark done</button>}
        {m.status === "Done" && <button onClick={() => patch({ status: "Open" })} className="btn-line" data-testid="triage-reopen">Reopen</button>}
      </div>
      <Confirm open={ask} testid="triage-send-confirm" confirmLabel="Send anyway" onConfirm={() => send(true)} onCancel={() => setAsk(false)}
        text={`This reply still has ${plural(points.length, "point")} to confirm. Send anyway?`} note="The [To confirm] text is sent as written. Cancel to fill it in first." />
    </article>
  );
};
