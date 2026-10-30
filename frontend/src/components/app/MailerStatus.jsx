import { useEffect, useState } from "react";
import { http } from "@/lib/api";

export const MailerStatus = () => {
  const [s, setS] = useState(null);
  useEffect(() => { http.get("/admin/mailer").then((r) => setS(r.data)).catch(() => setS({ error: "Couldn't load mailer status" })); }, []);
  if (!s) return <p className="kicker mt-8">Loading email status…</p>;
  const pct = s.cap ? Math.round((s.today / s.cap) * 100) : 0;
  return (
    <section className="mt-10 border border-ink bg-sheet p-5 sm:p-7" data-testid="admin-mailer-status">
      {s.warn && <p className="mb-4 bg-vermilion text-sheet px-4 py-3 text-sm" data-testid="admin-mailer-warning">Email sending is at {pct}% of today's {s.cap.toLocaleString()} limit. Lower-priority emails will wait until tomorrow.</p>}
      {s.auth_failed && <p className="mb-4 err" data-testid="admin-mailer-auth-failed">Email login failed. Check the app password.</p>}
      <div className="flex flex-wrap items-center gap-3">
        <p className="kicker">Email</p>
        <span className="font-mono text-[11px] uppercase tracking-[0.14em] px-2 py-1 border border-ink" data-testid="admin-mailer-active">{s.active}</span>
        {s.from_address && <span className="font-mono text-xs text-ink-2">{s.from_address}</span>}
      </div>
      <ul className="mt-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-x-6 gap-y-2 font-mono text-xs">
        <li className="flex justify-between border-b border-rule py-1.5"><span className="text-ink-2">sent today (SMTP)</span><span data-testid="admin-mailer-today">{s.today} / {s.cap}</span></li>
        <li className="flex justify-between border-b border-rule py-1.5"><span className="text-ink-2">queued for tomorrow</span><span>{Object.values(s.deferred || {}).reduce((a, b) => a + b, 0)}</span></li>
        <li className="flex justify-between border-b border-rule py-1.5"><span className="text-ink-2">SMTP configured</span><span>{s.smtp_configured ? "yes" : "no"}</span></li>
        <li className="flex justify-between border-b border-rule py-1.5"><span className="text-ink-2">inbox last checked</span><span>{s.imap_last_poll ? new Date(s.imap_last_poll).toLocaleTimeString() : "never"}</span></li>
      </ul>
      {(s.last_error || s.imap_error || s.error) && <p className="err mt-4" data-testid="admin-mailer-error">Last error: {s.last_error || s.imap_error || s.error}</p>}
    </section>
  );
};
