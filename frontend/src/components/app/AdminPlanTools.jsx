import { useState } from "react";
import { toast } from "sonner";
import { http, errText, num } from "@/lib/api";
import { Block } from "@/components/app/Ui";

const PLAN_NAMES = { starter: "Starter", growth: "Growth", pro: "Pro" };

export const AdminPlanTools = ({ data, reload }) => {
  const u = data.user;
  const [limit, setLimit] = useState(u.chat_limit_override ?? "");
  const [elimit, setElimit] = useState(u.email_limit_override ?? "");
  const [confirm, setConfirm] = useState(false);
  const call = async (fn, msg) => { try { await fn(); toast(msg); reload(); } catch (e) { toast(errText(e)); } };
  return (
    <Block n="00" title="Plan & tools" testid="admin-plan-tools">
      <dl className="grid grid-cols-2 sm:grid-cols-5 border-y border-ink">
        {[["Plan", PLAN_NAMES[u.plan] || "None", "admin-client-plan"], ["Status", u.plan_status || "No plan", "admin-client-plan-status"],
          ["Chats used", `${num(data.chats_used, 0)} / ${data.chats_limit === null ? "∞" : num(data.chats_limit, 0)}`, "admin-client-chats"],
          ["Emails sent", `${num(data.emails_used, 0)} / ${num(data.emails_limit, 0)}`, "admin-client-emails"],
          ["Tools", u.suspended ? "Suspended" : "On", "admin-client-tools-state"]].map(([l, v, id]) => (
          <div key={id} className="py-4 pr-4"><dt className="kicker">{l}</dt><dd className="display text-2xl mt-1" data-testid={id}>{v}</dd></div>
        ))}
      </dl>
      <div className="mt-6 flex flex-wrap gap-3 items-end">
        <button onClick={() => call(() => http.patch(`/admin/clients/${u.id}/tools`, { suspended: !u.suspended }), u.suspended ? "Tools switched back on." : "Tools suspended.")}
          className={u.suspended ? "btn-ink" : "btn-accent"} data-testid="admin-suspend-toggle">{u.suspended ? "Unsuspend tools" : "Suspend tools"}</button>
        <button onClick={() => call(() => http.post(`/admin/clients/${u.id}/billing/sync`), "Synced with Stripe.")} className="btn-line" data-testid="admin-sync-billing">Sync with Stripe</button>
        <button onClick={() => (confirm ? call(() => http.post(`/admin/clients/${u.id}/billing/cancel`), "Subscription cancelled.").then(() => setConfirm(false)) : setConfirm(true))}
          className={`btn border ${confirm ? "bg-vermilion text-sheet border-vermilion" : "border-ink/40"}`} data-testid="admin-cancel-subscription">{confirm ? "Confirm cancel" : "Cancel subscription"}</button>
        <form onSubmit={(e) => { e.preventDefault(); call(() => http.patch(`/admin/clients/${u.id}/tools`, { chat_limit_override: limit === "" ? null : Number(limit) }), "Chat limit saved."); }} className="flex gap-2 items-end">
          <div><label htmlFor="lim" className="label">Chat limit override</label>
            <input id="lim" type="number" min="0" value={limit} onChange={(e) => setLimit(e.target.value)} placeholder="plan default" className="field !text-base !w-36" data-testid="admin-chat-limit-input" /></div>
          <button className="btn-line !py-2.5" data-testid="admin-chat-limit-save">Save</button>
        </form>
        <form onSubmit={(e) => { e.preventDefault(); call(() => http.patch(`/admin/clients/${u.id}/tools`, { email_limit_override: elimit === "" ? null : Number(elimit) }), "Email limit saved."); }} className="flex gap-2 items-end">
          <div><label htmlFor="elim" className="label">Email limit override</label>
            <input id="elim" type="number" min="0" value={elimit} onChange={(e) => setElimit(e.target.value)} placeholder="plan default" className="field !text-base !w-36" data-testid="admin-email-limit-input" /></div>
          <button className="btn-line !py-2.5" data-testid="admin-email-limit-save">Save</button>
        </form>
      </div>
    </Block>
  );
};
