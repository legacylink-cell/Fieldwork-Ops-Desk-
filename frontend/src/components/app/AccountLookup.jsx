import { useState } from "react";
import { http, errText } from "@/lib/api";

const when = (iso) => (iso ? new Date(iso).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" }) : "never");
const yes = (v) => (v ? "yes" : "no");

const Facts = ({ a }) => {
  const rows = [
    ["Name", `${a.name || ""}${a.company ? `, ${a.company}` : ""}`, "name"], ["Role", a.role, "role"],
    ["Email verified", yes(a.email_verified), "verified"], ["Has a password", yes(a.has_password), "has-password"],
    ["Sign-in methods", (a.providers || []).join(", ") || "none", "providers"],
    ["Paused", yes(a.paused), "paused"], ["Disabled", a.disabled ? `yes, since ${when(a.disabled_at)}` : "no", "disabled"],
    ["Locked out (too many tries)", yes(a.locked_out), "locked"],
    ["Trial", a.trial?.status ? `${a.trial.status}${a.trial.ends_at ? `, ends ${when(a.trial.ends_at)}` : ""}` : "none", "trial"],
    ["Created", when(a.created_at), "created"], ["Last login", when(a.last_login_at), "last-login"],
  ];
  return (
    <ul className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-1 font-mono text-xs">
      {rows.map(([k, v, id]) => (
        <li key={id} className="flex justify-between gap-3 border-b border-rule py-1.5"><span className="text-ink-2">{k}</span><span className="text-right break-all" data-testid={`admin-lookup-${id}`}>{v}</span></li>
      ))}
    </ul>
  );
};

const LastReset = ({ r }) => !r ? null : (
  <p className="mt-3 text-xs text-ink-2" data-testid="admin-lookup-last-reset">
    Last reset link: {when(r.created_at)} ({r.source === "admin" ? "sent by admin" : "requested on the site"}).{" "}
    {r.sent_message_id ? `Email accepted, id ${r.sent_message_id}.` : r.send_error ? `Email failed: ${r.send_error}` : "No send result recorded."}
  </p>
);

export const AccountLookup = () => {
  const [email, setEmail] = useState("");
  const [a, setA] = useState(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(null);
  const look = async (e) => {
    e?.preventDefault();
    setBusy(true); setSent(null);
    try { setA((await http.get("/admin/accounts/lookup", { params: { email } })).data); }
    catch (ex) { setA({ error: errText(ex) }); } finally { setBusy(false); }
  };
  const reset = async () => {
    setBusy(true);
    try {
      setSent((await http.post("/admin/accounts/reset", { email: a.email })).data);
      setA((await http.get("/admin/accounts/lookup", { params: { email: a.email } })).data);
    }
    catch (ex) { setSent({ ok: false, error: errText(ex) }); } finally { setBusy(false); }
  };
  const restore = async () => {
    setBusy(true);
    try {
      const { data } = await http.post("/admin/accounts/restore", { email: a?.email || email });
      setSent({ ok: true, restoredMsg: `Account ${data.restored}.${data.has_password ? "" : " It has no password now, so send a password reset."}` });
      setA((await http.get("/admin/accounts/lookup", { params: { email } })).data);
    } catch (ex) { setSent({ ok: false, error: errText(ex) }); } finally { setBusy(false); }
  };
  return (
    <section className="mt-10 border border-ink bg-sheet p-5 sm:p-7" data-testid="admin-account-lookup">
      <p className="kicker">Look up account</p>
      <form onSubmit={look} className="mt-4 flex flex-col sm:flex-row gap-3">
        <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="name@company.com"
          className="field flex-1" autoComplete="off" data-testid="admin-lookup-input" />
        <button disabled={busy} className="btn-ink" data-testid="admin-lookup-submit">{busy ? "Checking…" : "Look up"}</button>
      </form>
      {a?.error && <p className="err mt-3" data-testid="admin-lookup-error">{a.error}</p>}
      {a && !a.error && !a.exists && (
        <p className="mt-4 text-sm" data-testid="admin-lookup-none">No account uses {a.email}.
          {a.near_matches?.length ? ` Close match stored as: ${a.near_matches.join(", ")}.` : " No close matches either."}
          {a.in_trash && <> Removed {when(a.in_trash.deleted_at)}, still in the 30-day trash. <button onClick={restore} disabled={busy} className="btn-line !py-1 ml-2" data-testid="admin-lookup-restore-trash">Restore account</button></>}</p>
      )}
      {sent?.restoredMsg && <p className="mt-3 text-sm" data-testid="admin-lookup-restore-result">{sent.restoredMsg}</p>}
      {sent && !sent.ok && !a?.exists && <p className="err mt-3" data-testid="admin-lookup-restore-error">{sent.error}</p>}
      {a?.exists && (
        <div data-testid="admin-lookup-result">
          <p className="mt-4 text-sm" data-testid="admin-lookup-found">Account found: <span className="font-mono">{a.email}</span></p>
          {a.login_blocked && <p className="err mt-2" data-testid="admin-lookup-blocked">Sign-in is blocked for this account because it is disabled.</p>}
          <Facts a={a} />
          <LastReset r={a.last_reset} />
          <div className="mt-4 flex flex-wrap gap-3">
            {(a.disabled || a.paused) && <button onClick={restore} disabled={busy} className="btn-ink" data-testid="admin-lookup-restore">Restore account</button>}
            <button onClick={reset} disabled={busy} className="btn-line" data-testid="admin-lookup-send-reset">Send password reset</button>
          </div>
          {sent && !sent.restoredMsg && (sent.ok
            ? <p className="mt-3 text-sm" data-testid="admin-lookup-reset-result">Reset email accepted for {sent.to}. Message id {sent.message_id}. The link works once for 1 hour.</p>
            : <p className="err mt-3" data-testid="admin-lookup-reset-result">Reset email failed: {sent.error}</p>)}
        </div>
      )}
    </section>
  );
};
