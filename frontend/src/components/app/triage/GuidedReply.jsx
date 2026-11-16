import { useEffect, useState } from "react";
import { http, errText } from "@/lib/api";
import { plural } from "@/lib/triage";

const REWRITE_FAIL = "Could not rewrite the reply. Your draft is unchanged. Try again.";
const FILL_FAIL = "Could not fill in the answers. Your draft is unchanged. Try again.";

export const NotesBox = ({ m, onDraft }) => {
  const [notes, setNotes] = useState(m.notes || "");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => { setNotes(m.notes || ""); setErr(""); }, [m.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const go = async () => {
    setErr("");
    if (!notes.trim()) { setErr("Tell us what you want to say first."); return; }
    setBusy(true);
    try { const { data } = await http.post(`/portal/triage/messages/${m.id}/rewrite`, { notes }, { timeout: 35000 }); onDraft(data); }
    catch (e) { setErr(e?.response?.status === 422 ? errText(e) : REWRITE_FAIL); } finally { setBusy(false); }
  };
  return (
    <div className="border border-ink p-4 bg-sheet" data-testid="triage-notes-box">
      <label htmlFor="triage-notes" className="kicker">What do you want to say?</label>
      <textarea id="triage-notes" rows={3} maxLength={2000} className="field !text-sm mt-2" value={notes} onChange={(e) => setNotes(e.target.value)}
        placeholder="For example: Thanks, we can do Saturday at 10. Bring your insurance card." data-testid="triage-notes" />
      {err && <p className="err" role="alert" data-testid="triage-rewrite-error">{err}</p>}
      <button onClick={go} disabled={busy} className="btn-ink mt-3" data-testid="triage-rewrite">{busy ? "Rewriting…" : "Rewrite reply"}</button>
      <p className="mt-2 text-xs text-ink-2">We write a new draft from your notes in your Brand voice. Nothing is sent until you click Send reply.</p>
    </div>
  );
};

export const Points = ({ m, draft, points, onDraft }) => {
  const [answers, setAnswers] = useState({});
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => { setAnswers({}); setErr(""); }, [m.id]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!points.length) return null;
  const go = async () => {
    setErr("");
    const list = points.map((p) => ({ n: p.n, answer: (answers[p.n] || "").trim() })).filter((a) => a.answer);
    if (!list.length) { setErr("Type at least one answer first."); return; }
    setBusy(true);
    try { const { data } = await http.post(`/portal/triage/messages/${m.id}/fill`, { draft, answers: list }, { timeout: 35000 }); setAnswers({}); onDraft(data); }
    catch (e) { setErr(e?.response?.status === 422 ? errText(e) : FILL_FAIL); } finally { setBusy(false); }
  };
  return (
    <div className="mt-5 border-l-4 border-vermilion pl-4" data-testid="triage-points">
      <p className="kicker">{plural(points.length, "point")} to confirm</p>
      <p className="text-sm text-ink-2 mt-1">Answer what you can. We write your answers into the reply.</p>
      <div className="mt-3 space-y-3">{points.map((p) => (
        <label key={p.n} className="block" data-testid={`triage-point-${p.n}`}>
          <span className="text-sm font-medium" data-testid={`triage-point-label-${p.n}`}>{p.n}. {p.label}</span>
          <input className="field !text-sm mt-1" maxLength={1000} value={answers[p.n] || ""} onChange={(e) => setAnswers({ ...answers, [p.n]: e.target.value })}
            placeholder="Your answer" data-testid={`triage-point-answer-${p.n}`} />
        </label>))}</div>
      {err && <p className="err" role="alert" data-testid="triage-fill-error">{err}</p>}
      <button onClick={go} disabled={busy} className="btn-line mt-3" data-testid="triage-fill-answers">{busy ? "Filling in…" : "Fill in answers"}</button>
    </div>
  );
};

export const RuleLine = ({ m, rules, onEditRule, onDraft }) => {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const has = !!rules?.[m.category];
  const go = async () => {
    setErr(""); setBusy(true);
    try { const { data } = await http.post(`/portal/triage/messages/${m.id}/redraft`, {}, { timeout: 45000 }); onDraft(data); }
    catch (e) { setErr(errText(e, "Could not redraft the reply. Your draft is unchanged. Try again.")); } finally { setBusy(false); }
  };
  return (
    <div className="mt-4 text-sm flex flex-wrap items-center gap-x-4 gap-y-2" data-testid="triage-rule-line">
      <span data-testid="triage-rule-used">{m.rule_used ? `This draft follows your ${m.rule_used.category} rule.` : has ? `You have a ${m.category} rule. This draft was written before it.` : `No reply rule for ${m.category} emails yet.`}</span>
      <button onClick={() => onEditRule(m.category)} className="underline underline-offset-4" data-testid="triage-edit-rule">{has ? "Edit rule" : "Add a rule"}</button>
      {has && <button onClick={go} disabled={busy} className="btn-line !py-1.5 !text-sm" data-testid="triage-redraft-rules">{busy ? "Redrafting…" : "Redraft with my rules"}</button>}
      {err && <p className="err w-full" role="alert" data-testid="triage-redraft-error">{err}</p>}
    </div>
  );
};
