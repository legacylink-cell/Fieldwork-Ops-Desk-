const at = (s, tz) => {
  if (!s) return "";
  const o = { month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" };
  try { return new Date(s).toLocaleString("en-US", { ...o, timeZone: tz || undefined }); } catch { return new Date(s).toLocaleString("en-US", o); }
};

const Body = ({ text, testid }) => (
  <pre className="mt-2 whitespace-pre-wrap break-words font-sans text-sm max-h-80 overflow-auto" data-testid={testid}>{text || "(no message text)"}</pre>
);

const Sent = ({ e, tz, i }) => {
  const bad = e.status === "Not delivered";
  return (
    <li className={`border p-4 ${bad ? "border-vermilion" : "border-ink"} bg-paper`} data-testid={`triage-thread-sent-${i}`}>
      <div className="flex flex-wrap items-center gap-2">
        <span className={`font-mono text-[10px] uppercase tracking-[0.14em] px-2 py-0.5 ${bad ? "bg-vermilion text-sheet" : "bg-ink text-paper"}`} data-testid={`triage-thread-badge-${i}`}>
          {bad ? "Not delivered" : e.legacy ? "Sent (copy saved before thread view)" : "Sent"}</span>
        <span className="text-sm break-all">To {e.to}</span>
      </div>
      <p className="mt-1 font-mono text-[11px] text-ink-2" data-testid={`triage-thread-time-${i}`}>{at(e.sent_at, tz)}</p>
      {bad && <p className="mt-2 text-sm text-vermilion font-medium" data-testid={`triage-thread-reason-${i}`}>{e.reason || "The customer's email server refused the message."} The message is Open again.</p>}
      <Body text={e.text} testid={`triage-thread-text-${i}`} />
      {e.bcc && <p className="mt-2 text-xs text-ink-2 break-all" data-testid={`triage-thread-copy-${i}`}>A copy was sent to {e.bcc}{e.copy_bounced ? `, but it bounced: ${e.copy_bounced}` : ""}</p>}
    </li>
  );
};

const Answer = ({ e, tz, i }) => (
  <li className="border border-rule p-4 bg-sheet" data-testid={`triage-thread-answer-${i}`}>
    <div className="flex flex-wrap items-center gap-2">
      <span className="font-mono text-[10px] uppercase tracking-[0.14em] px-2 py-0.5 border border-ink">{e.auto ? "Out of office" : "Customer reply"}</span>
      <span className="text-sm break-all">{e.from_name ? `${e.from_name} · ` : ""}{e.from_email}</span>
    </div>
    <p className="mt-1 font-mono text-[11px] text-ink-2">{at(e.received_at || e.at, tz)}</p>
    <Body text={e.text} testid={`triage-thread-answer-text-${i}`} />
  </li>
);

export const Thread = ({ m, tz }) => (
  <div className="mt-6" data-testid="triage-thread">
    <p className="kicker">Conversation</p>
    <ol className="mt-2 space-y-3">
      {!m.outbound && <li className="border border-rule p-4 bg-sheet" data-testid="triage-thread-original">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-[10px] uppercase tracking-[0.14em] px-2 py-0.5 border border-ink">Original email</span>
          <span className="text-sm break-all">{m.from_name ? `${m.from_name} · ` : ""}{m.from_email}</span>
        </div>
        <p className="mt-1 font-mono text-[11px] text-ink-2">{at(m.received_at, tz)}</p>
        <Body text={m.body} testid="triage-view-body" />
        {m.attachments?.length > 0 && <p className="mt-2 text-xs text-ink-2">Attachments: {m.attachments.join(", ")}</p>}
      </li>}
      {(m.thread || []).map((e, i) => (e.kind === "sent" ? <Sent key={e.id} e={e} tz={tz} i={i} /> : <Answer key={e.id} e={e} tz={tz} i={i} />))}
    </ol>
  </div>
);
