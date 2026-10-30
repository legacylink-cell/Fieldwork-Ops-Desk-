import { useEffect, useState } from "react";
import { toast } from "sonner";
import { http, errText, num } from "@/lib/api";
import { Block } from "@/components/app/Ui";
import { useTestTools } from "@/lib/meta";

const today = () => new Date().toISOString().slice(0, 10);
export const freeOf = (u, slug) => {
  const f = u?.free_access?.[slug];
  if (f) return !f.until || f.until >= today() ? f : null;
  const e = u?.tools?.[slug];
  return e?.source === "comp" && e?.status === "active" ? { until: null } : null;
};
export const activeToolCount = (u) => [...new Set([...Object.keys(u?.tools || {}), ...Object.keys(u?.free_access || {})])]
  .filter((s) => ["active", "canceling"].includes(u.tools?.[s]?.status) || freeOf(u, s)).length;
const STATUS = { active: "Active", canceling: "Ends at period end", payment_issue: "Payment issue", inactive: "Off" };
export const isOn = (e) => ["active", "canceling"].includes(e?.status);
const e_status_ok = (e) => e?.status !== "payment_issue";

const ToolRow = ({ t, e, uid, call, trial, free }) => {
  const [confirm, setConfirm] = useState(false);
  const revoke = () => call(() => http.post(`/admin/clients/${uid}/tools/${t.slug}/comp`, { on: false }), `${t.name} subscription cancelled.`).then(() => setConfirm(false));
  const paid = e?.source === "stripe" && isOn(e);
  return (
  <li className="py-4 border-b border-rule grid grid-cols-12 gap-3 items-center" data-testid={`admin-tool-row-${t.slug}`}>
    <p className="col-span-12 sm:col-span-4 display text-xl">{t.name}</p>
    <p className="col-span-6 sm:col-span-4 font-mono text-xs" data-testid={`admin-tool-status-${t.slug}`}>
      {free && !paid ? (free.until ? `Free access until ${free.until}` : "Free access") : !isOn(e) && trial ? "Free trial" : STATUS[e?.status] || "Off"}{paid ? " · Stripe" : ""}
    </p>
    <div className="col-span-6 sm:col-span-4 flex justify-end gap-2">
      {paid && <button onClick={() => (!confirm ? setConfirm(true) : revoke())}
        className={`btn border !py-2 ${confirm ? "bg-vermilion text-sheet border-vermilion" : "border-ink/40"}`} data-testid={`admin-tool-revoke-${t.slug}`}>
        {confirm ? "Confirm: cancel subscription" : "Cancel subscription"}</button>}
    </div>
  </li>
  );
};

const TrialAdmin = ({ u, call }) => {
  const [days, setDays] = useState("");
  const testTools = useTestTools();
  const tr = u.trial || {};
  const can = ["running", "expired"].includes(tr.status);
  const running = tr.status === "running" && tr.ends_at > new Date().toISOString();
  const label = u.email_verified === false ? "Email not verified" : !tr.status ? "No trial" : tr.status === "used" ? "Trial already used on this email" : running ? "Running" : "Ended";
  const setEnd = (ev) => {
    ev.preventDefault();
    const ends = new Date(Date.now() + Number(days) * 86400000).toISOString();
    call(() => http.post(`/admin/clients/${u.id}/trial/ends-at`, { ends_at: ends }), "Trial end moved.");
  };
  return (
    <div className="mt-6 border-t border-ink pt-4 flex flex-wrap gap-x-8 gap-y-4 items-end" data-testid="admin-trial">
      <div><p className="kicker">Free trial</p>
        <p className="display text-2xl mt-1" data-testid="admin-trial-status">{label}</p>
        {tr.ends_at && <p className="font-mono text-xs text-ink-2 mt-1" data-testid="admin-trial-ends">{running ? "Ends" : "Ended"} {new Date(tr.ends_at).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" })}{tr.reminder_message_id ? " · reminder sent" : tr.reminder_failed ? " · reminder failed" : ""}</p>}
      </div>
      {can && <button onClick={() => call(() => http.post(`/admin/clients/${u.id}/trial/extend`), "Trial extended by 7 days.")} className="btn-ink" data-testid="admin-trial-extend">Extend 7 days</button>}
      {can && testTools && (
        <form onSubmit={setEnd} className="flex gap-2 items-end">
          <div><label htmlFor="trial-days" className="label">Test: set days left</label>
            <input id="trial-days" type="number" step="0.1" value={days} onChange={(ev) => setDays(ev.target.value)} placeholder="e.g. 2.9 or 0" className="field !text-base !w-36" data-testid="admin-trial-days-input" /></div>
          <button className="btn-line !py-2.5" disabled={days === ""} data-testid="admin-trial-days-save">Set</button>
        </form>
      )}
    </div>
  );
};

const LimitForm = ({ uid, field, label, value, call, testid }) => {
  const [v, setV] = useState(value ?? "");
  return (
    <form onSubmit={(ev) => { ev.preventDefault(); call(() => http.patch(`/admin/clients/${uid}/tools`, { [field]: v === "" ? null : Number(v) }), `${label} saved.`); }} className="flex gap-2 items-end">
      <div><label htmlFor={testid} className="label">{label}</label>
        <input id={testid} type="number" min="0" value={v} onChange={(ev) => setV(ev.target.value)} placeholder="tool default" className="field !text-base !w-36" data-testid={`${testid}-input`} /></div>
      <button className="btn-line !py-2.5" data-testid={`${testid}-save`}>Save</button>
    </form>
  );
};

export const AdminPlanTools = ({ data, reload }) => {
  const u = data.user;
  const [catalog, setCatalog] = useState([]);
  const [confirm, setConfirm] = useState(false);
  const testTools = useTestTools();
  useEffect(() => { http.get("/tools/catalog").then(({ data: c }) => setCatalog(c)); }, []);
  const call = async (fn, msg) => { try { await fn(); toast(msg); reload(); } catch (e) { toast(errText(e)); } };
  const active = catalog.filter((t) => isOn(u.tools?.[t.slug]) || freeOf(u, t.slug)).length;
  return (
    <Block n="00" title="Tools & billing" testid="admin-plan-tools">
      <dl className="grid grid-cols-2 sm:grid-cols-4 border-y border-ink">
        {[["Active tools", String(active), "admin-client-active-tools"],
          ["Chats used", `${num(data.chats_used, 0)} / ${data.chats_limit === null ? "∞" : num(data.chats_limit, 0)}`, "admin-client-chats"],
          ["Emails sent", `${num(data.emails_used, 0)} / ${num(data.emails_limit, 0)}`, "admin-client-emails"],
          ["Tools", u.suspended ? "Suspended" : "On", "admin-client-tools-state"]].map(([l, v, id]) => (
          <div key={id} className="py-4 pr-4"><dt className="kicker">{l}</dt><dd className="display text-2xl mt-1" data-testid={id}>{v}</dd></div>
        ))}
      </dl>
      <ul className="mt-4" data-testid="admin-tool-list">
        {catalog.map((t) => <ToolRow key={t.slug} t={t} e={u.tools?.[t.slug]} uid={u.id} call={call} free={freeOf(u, t.slug)}
          trial={u.trial?.status === "running" && u.trial.ends_at > new Date().toISOString() && e_status_ok(u.tools?.[t.slug])} />)}
      </ul>
      <TrialAdmin u={u} call={call} />
      <div className="mt-6 flex flex-wrap gap-3 items-end">
        <button onClick={() => call(() => http.patch(`/admin/clients/${u.id}/tools`, { suspended: !u.suspended }), u.suspended ? "Tools switched back on." : "Tools suspended.")}
          className={u.suspended ? "btn-ink" : "btn-accent"} data-testid="admin-suspend-toggle">{u.suspended ? "Unsuspend tools" : "Suspend tools"}</button>
        <button onClick={() => call(() => http.post(`/admin/clients/${u.id}/billing/sync`), "Synced with Stripe.")} className="btn-line" data-testid="admin-sync-billing">Sync with Stripe</button>
        {testTools && <label className="flex items-center gap-2 text-sm" title="Schedule days become minutes for quote and invoice reminders (testing only)">
          <input type="checkbox" checked={!!u.test_timing} onChange={(e) => call(() => http.patch(`/admin/clients/${u.id}/tools`, { test_timing: e.target.checked }), e.target.checked ? "Test timing on: days are now minutes." : "Test timing off.")} data-testid="admin-test-timing" />
          Test timing (days become minutes)
        </label>}
        <button onClick={() => (confirm ? call(() => http.post(`/admin/clients/${u.id}/billing/cancel`), "Paid tools cancelled.").then(() => setConfirm(false)) : setConfirm(true))}
          className={`btn border ${confirm ? "bg-vermilion text-sheet border-vermilion" : "border-ink/40"}`} data-testid="admin-cancel-subscription">{confirm ? "Confirm cancel" : "Cancel all paid tools"}</button>
        <LimitForm uid={u.id} field="chat_limit_override" label="Chat limit override" value={u.chat_limit_override} call={call} testid="admin-chat-limit" />
        <LimitForm uid={u.id} field="email_limit_override" label="Email limit override" value={u.email_limit_override} call={call} testid="admin-email-limit" />
      </div>
    </Block>
  );
};
