import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { http, errText } from "@/lib/api";

// Shown before any reminder is scheduled: says exactly when the first email goes out.
export const ConfirmPlan = ({ plan, onStart, onSave, onCancel, startLabel = "Start chasing", saveLabel = "Save without chasing", heldLabel = "Save it paused", testid }) => {
  const ref = useRef(null);
  useEffect(() => { ref.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }); }, []);
  return (
  <div ref={ref} className="mt-4 border border-ink bg-sheet p-4 sm:p-5" role="alertdialog" aria-labelledby={`${testid}-msg`} data-testid={testid}>
    <p className="kicker-accent">Before we start</p>
    <p id={`${testid}-msg`} className="mt-2 text-base sm:text-lg" data-testid={`${testid}-message`}>{plan.message}</p>
    {plan.steps?.length > 0 && !plan.held && (
      <ol className="mt-3 font-mono text-xs text-ink-2 space-y-1" data-testid={`${testid}-steps`}>
        {plan.steps.map((s) => <li key={s.label || s.step}>{s.label || `Step ${s.step}`}: {s.when}</li>)}
      </ol>
    )}
    {plan.note && <p className="mt-2 text-xs text-ink-2" data-testid={`${testid}-note`}>{plan.note}</p>}
    <div className="mt-4 flex flex-wrap gap-3">
      {onStart && !plan.held && <button type="button" onClick={onStart} className="btn-accent !py-2" data-testid={`${testid}-start`}>{startLabel}</button>}
      {onSave && <button type="button" onClick={onSave} className="btn-line !py-2" data-testid={`${testid}-save`}>{plan.held ? heldLabel : saveLabel}</button>}
      <button type="button" onClick={onCancel} className="text-sm underline underline-offset-4" data-testid={`${testid}-cancel`}>Cancel</button>
    </div>
  </div>
  );
};

// Tool-wide switch. Resume shows a summary of what would send before anything goes out.
export const PauseAll = ({ paused, onChange }) => {
  const [plan, setPlan] = useState(null);
  const pause = async () => {
    try { const { data } = await http.post("/portal/chaser/pause-all"); toast(`All chasing paused. ${data.paused} invoice${data.paused === 1 ? "" : "s"} paused.`); onChange(); }
    catch (e) { toast(errText(e)); }
  };
  const ask = async () => { try { setPlan((await http.get("/portal/chaser/resume-all/plan")).data); } catch (e) { toast(errText(e)); } };
  const resume = async () => {
    try { const { data } = await http.post("/portal/chaser/resume-all"); setPlan(null); toast(data.resumed ? `Chasing resumed on ${data.resumed} invoice${data.resumed === 1 ? "" : "s"}.` : "Chasing is back on for new invoices."); onChange(); }
    catch (e) { toast(errText(e)); }
  };
  return (
    <div className="mb-6" data-testid="chaser-pause-all">
      {paused ? (
        <div className="border border-vermilion p-4 flex flex-col sm:flex-row sm:items-center gap-3 justify-between">
          <p className="text-sm" data-testid="chaser-paused-banner">All chasing is paused. No reminders will be sent until you resume.</p>
          {!plan && <button onClick={ask} className="btn-ink !py-2" data-testid="chaser-resume-all">Resume all chasing</button>}
        </div>
      ) : (
        <button onClick={pause} className="btn-line !py-2" data-testid="chaser-pause-all-button">Pause all chasing</button>
      )}
      {plan && <ConfirmPlan plan={plan} testid="chaser-resume-all-confirm" startLabel={plan.count ? "Resume all" : "Turn chasing back on"} onStart={resume} onCancel={() => setPlan(null)} />}
    </div>
  );
};

// Rendered emails exactly as a customer sees them, with a test send to the client's own inbox.
export const StepPreviews = ({ version }) => {
  const test = async (n) => { try { toast((await http.post(`/portal/chaser/settings/test/${n}`)).data.message); } catch (e) { toast(errText(e)); } };
  return <EmailPreviews url="/portal/chaser/settings/preview" version={version} prefix="chaser" onTest={test} kicker="Preview, with a sample customer. Save first to preview your edits." />;
};

export const EmailPreviews = ({ url, version, prefix, onTest, busy = false, kicker }) => {
  const [items, setItems] = useState(null);
  const [open, setOpen] = useState(null);
  useEffect(() => { http.get(url).then(({ data }) => setItems(data)).catch(() => setItems([])); }, [url, version]);
  if (!items) return null;
  return (
    <div className="mt-8" data-testid={`${prefix}-previews`}>
      <p className="kicker">{kicker}</p>
      <ul className="mt-3 border-t border-rule">
        {items.map((p) => (
          <li key={p.step} className="py-3 border-b border-rule" data-testid={`${prefix}-preview-${p.step}`}>
            <div className="flex flex-wrap items-center gap-3 justify-between">
              <span className="text-sm min-w-0 break-words"><span className="figure text-vermilion mr-2">Step {p.step}</span>{p.subject}</span>
              <span className="flex gap-3">
                <button onClick={() => setOpen(open === p.step ? null : p.step)} className="text-sm underline underline-offset-4" data-testid={`${prefix}-preview-toggle-${p.step}`}>{open === p.step ? "Hide" : "Preview"}</button>
                <button onClick={() => onTest(p.step)} disabled={busy} className="text-sm underline underline-offset-4 disabled:opacity-50" data-testid={`${prefix}-test-send-${p.step}`}>Send me a test</button>
              </span>
            </div>
            {open === p.step && <iframe title={`Step ${p.step} preview`} srcDoc={p.html} sandbox="" className="mt-3 w-full h-[520px] border border-rule bg-white" data-testid={`${prefix}-preview-frame-${p.step}`} />}
          </li>
        ))}
      </ul>
    </div>
  );
};
