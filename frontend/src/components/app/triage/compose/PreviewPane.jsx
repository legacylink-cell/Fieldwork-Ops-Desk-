import { useEffect, useState } from "react";

export const PreviewPane = ({ pv }) => {
  const [pick, setPick] = useState(0);
  const rs = pv?.recipients || [];
  useEffect(() => { if (pick >= rs.length) setPick(0); }, [rs.length, pick]);
  if (!pv) return null;
  const r = rs[pick];
  return (
    <div className="border border-ink bg-sheet p-4 min-w-0" data-testid="compose-preview">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="kicker">Preview</p>
        {rs.length > 1 && <select value={pick} onChange={(e) => setPick(Number(e.target.value))} className="field !w-auto !text-sm max-w-full" aria-label="Preview for" data-testid="compose-preview-pick">
          {rs.map((x, i) => <option key={x.email} value={i}>{x.to}</option>)}</select>}
      </div>
      <dl className="mt-3 text-sm grid grid-cols-[4.5rem_1fr] gap-x-2 gap-y-1 min-w-0">
        <dt className="text-ink-2">From</dt><dd className="break-all" data-testid="compose-preview-from">{pv.from_name} &lt;{pv.from_email}&gt;</dd>
        <dt className="text-ink-2">To</dt><dd className="break-all" data-testid="compose-preview-to">{r ? r.to : "Add a recipient"}</dd>
        <dt className="text-ink-2">Subject</dt><dd className="break-words font-medium" data-testid="compose-preview-subject">{r ? r.subject : ""}</dd>
      </dl>
      <pre className="mt-3 whitespace-pre-wrap break-words font-sans text-sm bg-paper border border-rule p-3 max-h-96 overflow-auto" data-testid="compose-preview-body">{r ? r.body : "Add a recipient to see their copy."}</pre>
      {rs.length > 1 && <p className="mt-2 text-xs text-ink-2">Each person gets their own copy with an unsubscribe link at the bottom. Nobody sees the other addresses.</p>}
    </div>
  );
};
