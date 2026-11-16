import { useState } from "react";
import { http } from "@/lib/api";
import { slugOf } from "@/lib/triage";

const HINTS = {
  Urgent: "For example: Say we will call back within the hour and give our main number.",
  Billing: "For example: Never discuss refunds in email. Ask them to call the office.",
  Question: "For example: Keep it to three sentences and link our FAQ page.",
  Complaint: "For example: Apologize once, do not argue, and offer a call with the manager.",
  "Sales lead": "For example: Politely decline vendor pitches and say we are not taking new suppliers right now.",
  Other: "For example: Thank them and keep it short.",
};

const RuleBox = ({ cat, value, onSaved }) => {
  const [text, setText] = useState(value || "");
  const [state, setState] = useState("");
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true); setState("");
    try { const { data } = await http.put("/portal/triage/rules", { category: cat, text }); onSaved(data.rules); setState("saved"); }
    catch { setState("error"); } finally { setBusy(false); }
  };
  const s = slugOf(cat);
  return (
    <div id={`triage-rule-${s}`} className="py-5 border-b border-rule scroll-mt-24" data-testid={`triage-rule-${s}`}>
      <label htmlFor={`triage-rule-input-${s}`} className="font-medium">{cat}</label>
      <textarea id={`triage-rule-input-${s}`} rows={3} maxLength={1000} className="field !text-sm mt-2" value={text} placeholder={HINTS[cat]}
        onChange={(e) => { setText(e.target.value); setState(""); }} data-testid={`triage-rule-input-${s}`} />
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <button onClick={save} disabled={busy} className="btn-line !py-1.5 !text-sm" data-testid={`triage-rule-save-${s}`}>{busy ? "Saving…" : "Save"}</button>
        <span className="font-mono text-[11px] text-ink-2" data-testid={`triage-rule-count-${s}`}>{text.length.toLocaleString("en-US")} / 1,000</span>
        {state === "saved" && <span className="text-sm text-ink" role="status" data-testid={`triage-rule-saved-${s}`}>Rule saved</span>}
        {state === "error" && <span className="err !mt-0" role="alert" data-testid={`triage-rule-error-${s}`}>Could not save the rule. Try again.</span>}
      </div>
    </div>
  );
};

export const ReplyRules = ({ data, setRules }) => (
  <div data-testid="triage-rules">
    <p className="max-w-2xl text-sm text-ink-2">Tell Support Triage how to answer each kind of email. Every new draft in that category follows your rule. Leave a box empty to use your Brand voice only.</p>
    <div className="mt-2 max-w-3xl">{data.categories.map((c) => <RuleBox key={c} cat={c} value={data.rules[c]} onSaved={setRules} />)}</div>
  </div>
);

export const focusRule = (cat) => {
  const s = slugOf(cat);
  document.getElementById(`triage-rule-${s}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  setTimeout(() => document.getElementById(`triage-rule-input-${s}`)?.focus({ preventScroll: true }), 400);
};
