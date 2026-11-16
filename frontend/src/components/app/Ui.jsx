const TONE = {
  Past: "border-rule text-ink-3",
  Live: "bg-ink text-paper border-ink",
  Paid: "border-ink text-ink",
  Building: "border-vermilion text-vermilion",
  "In progress": "border-vermilion text-vermilion",
  Quoted: "bg-vermilion text-sheet border-vermilion",
  Due: "bg-vermilion text-sheet border-vermilion",
  Scoping: "border-ink/50 text-ink",
  Requested: "border-ink/50 text-ink",
  Paused: "border-rule text-ink-3",
  Declined: "border-rule text-ink-3 line-through",
  Draft: "border-ink/40 text-ink-2",
  Sent: "border-ink text-ink",
  Viewed: "border-vermilion text-vermilion",
  Accepted: "bg-ink text-paper border-ink",
  Expired: "border-rule text-ink-3",
  Opened: "border-vermilion text-vermilion",
  Completed: "bg-ink text-paper border-ink",
  Paid: "bg-ink text-paper border-ink",
  Paused: "border-ink/40 text-ink-2",
  Disputed: "border-vermilion text-vermilion",
  "Payment claimed": "border-vermilion text-vermilion",
  "Not due": "border-ink/40 text-ink-2",
  Scheduled: "border-ink/40 text-ink-2",
  Reminded: "border-ink text-ink",
  Confirmed: "bg-ink text-paper border-ink",
  "Reschedule requested": "bg-vermilion text-sheet border-vermilion",
  Cancelled: "border-rule text-ink-3 line-through",
  Synced: "bg-ink text-paper border-ink",
  Failed: "bg-vermilion text-sheet border-vermilion",
  "Not connected": "border-rule text-ink-3",
  Preview: "border-ink/40 text-ink-2",
  Sending: "border-vermilion text-vermilion",
  Retrying: "border-vermilion text-vermilion",
  Skipped: "border-rule text-ink-3",
  "Not delivered": "bg-vermilion text-sheet border-vermilion",
  Urgent: "bg-vermilion text-sheet border-vermilion",
  High: "border-vermilion text-vermilion",
  Normal: "border-ink/40 text-ink-2",
  Low: "border-rule text-ink-3",
  Billing: "border-ink text-ink",
  Question: "border-ink/40 text-ink-2",
  Complaint: "border-vermilion text-vermilion",
  "Sales lead": "bg-ink text-paper border-ink",
  Other: "border-rule text-ink-3",
  Open: "border-ink text-ink",
  Done: "border-ink/40 text-ink-2",
  "Over limit": "bg-vermilion text-sheet border-vermilion",
  "No reply needed": "border-ink/40 text-ink-2 border-dashed",
  "New reply": "border-vermilion text-vermilion",
};

// Stored values stay as saved; only the label is shown in US spelling.
const LABELS = { Cancelled: "Canceled" };
export const statusLabel = (s) => LABELS[s] || s;

export const Pill = ({ status, label, testid }) => (
  <span className={`inline-block border px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.14em] whitespace-nowrap ${TONE[status] || "border-ink/40"}`} data-testid={testid}>
    {label || statusLabel(status)}
  </span>
);

export const Empty = ({ children, action, testid }) => (
  <div className="border border-dashed border-ink/40 p-6 sm:p-8" data-testid={testid}>
    <p className="display text-2xl font-medium">{children}</p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);

export const Block = ({ n, title, children, right, testid }) => (
  <section className="mt-14" data-testid={testid}>
    <div className="flex flex-wrap items-end justify-between gap-3 pb-3 border-b border-ink">
      <h2 className="display text-3xl sm:text-4xl font-medium">{n && n !== "·" && <span className="figure text-sm text-vermilion align-top mr-3">{n}</span>}{title}</h2>
      {right}
    </div>
    <div className="mt-6">{children}</div>
  </section>
);

export const Figure = ({ label, value, sub, testid }) => (
  <div className="py-6">
    <p className="kicker">{label}</p>
    <p className="figure text-5xl sm:text-6xl mt-2" data-testid={testid}>{value}</p>
    {sub && <p className="mt-1 text-sm text-ink-2">{sub}</p>}
  </div>
);
