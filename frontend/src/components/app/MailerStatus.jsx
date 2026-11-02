import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { http, errText } from "@/lib/api";

const ROUTES = [["support", "Support"], ["leads", "Leads"], ["drafts", "Drafts"], ["reviews", "Reviews"], ["unmatched", "Unknown tag"], ["ignored", "Skipped"]];
const when = (iso) => (iso ? new Date(iso).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" }) : "never");
const Row = ({ k, v, testid }) => (
  <li className="flex justify-between gap-3 border-b border-rule py-1.5"><span className="text-ink-2">{k}</span><span className="text-right" data-testid={testid}>{v}</span></li>
);

const Inbound = ({ inb, reload }) => {
  const [busy, setBusy] = useState(false);
  const check = async () => {
    setBusy(true);
    try {
      const { data } = await http.post("/admin/inbound/check?reprocess=true");
      toast(data.processed ? `Checked. ${data.processed} message(s) processed.` : "Checked. Nothing new to process.");
      reload();
    } catch (e) { toast(errText(e)); } finally { setBusy(false); }
  };
  return (
    <div className="mt-6 border-t border-ink pt-4" data-testid="admin-inbound-status">
      <div className="flex flex-wrap items-center gap-3">
        <p className="kicker">Inbox reading</p>
        <span className={`font-mono text-[11px] uppercase tracking-[0.14em] px-2 py-1 border ${inb.configured ? "border-ink" : "border-vermilion text-vermilion"}`} data-testid="admin-inbound-configured">
          {inb.configured ? "on" : "not set up"}</span>
        {inb.user && <span className="font-mono text-xs text-ink-2">{inb.user}</span>}
        <button onClick={check} disabled={busy || !inb.configured} className="btn-line !py-1.5 ml-auto" data-testid="admin-inbound-check">{busy ? "Checking…" : "Check inbox now"}</button>
      </div>
      <ul className="mt-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-x-6 gap-y-1 font-mono text-xs">
        <Row k="last checked" v={when(inb.last_poll)} testid="admin-inbound-last-poll" />
        <Row k="checks every" v={`${Math.round(inb.poll_seconds / 60)} min, last ${inb.scan_days} days`} />
        {ROUTES.map(([k, l]) => <Row key={k} k={`${l}, last 24h`} v={inb.counts_24h?.[k] ?? 0} testid={`admin-inbound-count-${k}`} />)}
      </ul>
      {inb.last_error && <p className="err mt-3" data-testid="admin-inbound-error">Last inbox error ({when(inb.last_error_at)}): {inb.last_error}</p>}
      <p className="mt-2 text-xs text-ink-3">Check inbox now also retries mail from the last {inb.scan_days} days that was skipped or unmatched. Nothing is processed twice. Plain mail to hello@ without a plus tag is skipped. <a href="#unmatched" className="underline" data-testid="admin-inbound-unmatched-link">Review unmatched mail</a></p>
    </div>
  );
};

const SendTest = () => {
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState(null);
  const [last, setLast] = useState(null);
  const loadLast = useCallback(() => http.get("/admin/mailer/last-send").then((r) => setLast(r.data)).catch(() => {}), []);
  useEffect(() => { loadLast(); }, [loadLast]);
  const send = async () => {
    setBusy(true);
    try { const { data } = await http.post("/admin/mailer/test"); setRes(data); loadLast(); }
    catch (e) { setRes({ ok: false, error: errText(e) }); } finally { setBusy(false); }
  };
  return (
    <div className="mt-5 border-t border-rule pt-4" data-testid="admin-mailer-send-test">
      <div className="flex flex-wrap items-center gap-3">
        <p className="kicker">Sending</p>
        <span className="font-mono text-xs text-ink-2" data-testid="admin-mailer-last-ok">last sent OK: {when(last?.last_ok_at)}</span>
        <button onClick={send} disabled={busy} className="btn-line !py-1.5 ml-auto" data-testid="admin-mailer-test-button">{busy ? "Sending…" : "Send test email"}</button>
      </div>
      {res && (res.ok
        ? <p className="mt-3 text-sm" data-testid="admin-mailer-test-result">Sent to {res.to}. Message id {res.message_id}. Check that inbox.</p>
        : <p className="err mt-3" data-testid="admin-mailer-test-result">Test email failed{res.to ? ` to ${res.to}` : ""}: {res.error}</p>)}
      {last?.last_error && <p className="err mt-3" data-testid="admin-mailer-last-send-error">Last send error ({when(last.last_error_at)}{last.last_error_to ? `, to ${last.last_error_to}` : ""}): {last.last_error}</p>}
    </div>
  );
};

export const MailerStatus = () => {
  const [s, setS] = useState(null);
  const load = useCallback(() => http.get("/admin/mailer").then((r) => setS(r.data)).catch(() => setS({ error: "Couldn't load mailer status" })), []);
  useEffect(() => { load(); }, [load]);
  if (!s) return <p className="kicker mt-8">Loading email status…</p>;
  const pct = s.cap ? Math.round((s.today / s.cap) * 100) : 0;
  return (
    <section id="email" className="mt-10 border border-ink bg-sheet p-5 sm:p-7 scroll-mt-24" data-testid="admin-mailer-status">
      {s.warn && <p className="mb-4 bg-vermilion text-sheet px-4 py-3 text-sm" data-testid="admin-mailer-warning">Email sending is at {pct}% of today's {s.cap.toLocaleString()} limit. Lower-priority emails will wait until tomorrow.</p>}
      {s.auth_failed && <p className="mb-4 err" data-testid="admin-mailer-auth-failed">Email login failed. Check the app password.</p>}
      <div className="flex flex-wrap items-center gap-3">
        <p className="kicker">Email</p>
        <span className="font-mono text-[11px] uppercase tracking-[0.14em] px-2 py-1 border border-ink" data-testid="admin-mailer-active">{s.active}</span>
        {s.from_address && <span className="font-mono text-xs text-ink-2">{s.from_address}</span>}
      </div>
      <ul className="mt-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-x-6 gap-y-2 font-mono text-xs">
        <Row k="sent today (SMTP)" v={`${s.today} / ${s.cap}`} testid="admin-mailer-today" />
        <Row k="queued for tomorrow" v={Object.values(s.deferred || {}).reduce((a, b) => a + b, 0)} />
        <Row k="SMTP configured" v={s.smtp_configured ? "yes" : "no"} />
      </ul>
      {(s.last_error || s.error) && <p className="err mt-4" data-testid="admin-mailer-error">Last error: {s.last_error || s.error}</p>}
      <SendTest />
      {s.inbound && <Inbound inb={s.inbound} reload={load} />}
    </section>
  );
};
