import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { http, errText } from "@/lib/api";
import { Block } from "@/components/app/Ui";
import { Switch } from "@/components/ui/switch";

export const dayLabel = (d) => new Date(`${d}T12:00:00Z`).toLocaleDateString("en-US", { dateStyle: "medium" });
const WARN = "They already pay for this. Turning on free access will not cancel their subscription.";

const Row = ({ r, toggle, busy }) => (
  <li className="py-4 border-b border-rule" data-testid={`free-access-row-${r.slug}`}>
    <div className="flex items-center justify-between gap-4">
      <div className="min-w-0">
        <p className="text-base sm:text-lg font-semibold">{r.name}</p>
        <p className="font-mono text-[11px] uppercase tracking-[0.12em] text-ink-2 mt-1" data-testid={`free-access-status-${r.slug}`}>
          {r.on ? (r.until ? `Included until ${dayLabel(r.until)}` : "Included, no end date") : r.ended ? `Ended ${dayLabel(r.ended)}` : "Off"}
          {r.paid && <span className="ml-2 inline-block whitespace-nowrap px-1.5 py-0.5 bg-ink text-paper" data-testid={`free-access-paid-${r.slug}`}>Paid by client</span>}
        </p>
      </div>
      <Switch checked={r.on} disabled={busy} onCheckedChange={(v) => toggle(r, v)} aria-label={`Free access for ${r.name}`} data-testid={`free-access-toggle-${r.slug}`} />
    </div>
    {r.paid && <p className="mt-2 text-sm border-l-2 border-vermilion pl-3" data-testid={`free-access-warning-${r.slug}`}>{WARN}</p>}
  </li>
);

const AllSwitch = ({ allOn, run, busy }) => {
  const [ask, setAsk] = useState(null);
  return (
    <div className="flex flex-wrap items-center gap-3" data-testid="free-access-all">
      <Switch checked={allOn} disabled={busy} onCheckedChange={(v) => setAsk(v)} aria-label="Free access for all tools" data-testid="free-access-all-toggle" />
      <span className="font-semibold">All tools</span>
      {ask !== null && (
        <span className="flex flex-wrap items-center gap-2 text-sm" data-testid="free-access-all-confirm">
          {ask ? "Turn on free access for every tool?" : "Turn off free access for every tool?"}
          <button className="btn-accent !py-1.5" onClick={() => run(ask).then(() => setAsk(null))} data-testid="free-access-all-confirm-yes">Confirm</button>
          <button className="btn-line !py-1.5" onClick={() => setAsk(null)} data-testid="free-access-all-confirm-no">Cancel</button>
        </span>
      )}
    </div>
  );
};

const Log = ({ log, names }) => (
  <div className="mt-6" data-testid="free-access-log">
    <p className="kicker mb-2">Change log</p>
    {log.length === 0 ? <p className="text-sm text-ink-3" data-testid="free-access-log-empty">No changes yet.</p> : (
      <ul className="text-sm space-y-1.5">
        {log.map((l, i) => (
          <li key={`${l.at}-${l.tool}-${i}`} className="break-words" data-testid={`free-access-log-item-${i}`}>
            <span className="font-mono text-xs text-ink-3">{new Date(l.at).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" })}</span>{" "}
            {l.admin_email} turned {names[l.tool] || l.tool} <strong>{l.on ? "on" : "off"}</strong>{l.on ? (l.until ? ` until ${dayLabel(l.until)}` : ", no end date") : ""}{l.all ? " (all tools)" : ""}
          </li>
        ))}
      </ul>
    )}
  </div>
);

export const FreeAccess = ({ uid, reload }) => {
  const [d, setD] = useState(null);
  const [until, setUntil] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => http.get(`/admin/clients/${uid}/free-access`).then((r) => setD(r.data)), [uid]);
  useEffect(() => { load(); }, [load]);
  const act = async (fn, msg) => {
    setBusy(true);
    try { const { data } = await fn(); setD(data); toast(msg); reload?.(); } catch (e) { toast(errText(e)); } finally { setBusy(false); }
  };
  const body = (on) => ({ on, until: on && until ? until : null });
  const toggle = (r, on) => act(() => http.put(`/admin/clients/${uid}/free-access/${r.slug}`, body(on)), `${r.name}: free access ${on ? "on" : "off"}.`);
  const all = (on) => act(() => http.post(`/admin/clients/${uid}/free-access/all`, body(on)), `Free access ${on ? "on" : "off"} for every tool.`);
  if (!d) return null;
  const names = Object.fromEntries(d.tools.map((t) => [t.slug, t.name]));
  return (
    <Block n="·" title="Free access" testid="admin-free-access">
      <p className="text-ink-2 max-w-2xl text-sm">Switch any tool on at no charge. Access starts and stops straight away, paid usage limits apply, and it never counts toward the discount, sales or MRR. Turning it off keeps the client's data.</p>
      <div className="mt-5 flex flex-wrap items-end justify-between gap-4 border-y border-ink py-4">
        <AllSwitch allOn={d.tools.every((t) => t.on)} run={all} busy={busy} />
        <div>
          <label htmlFor="free-access-until" className="label">End date for tools you turn on</label>
          <input id="free-access-until" type="date" value={until} onChange={(e) => setUntil(e.target.value)} className="field !text-base !w-48" data-testid="free-access-until-input" />
          <p className="text-xs text-ink-3 mt-1">Leave blank for lifetime.</p>
        </div>
      </div>
      <ul data-testid="free-access-list">{d.tools.map((r) => <Row key={r.slug} r={r} toggle={toggle} busy={busy} />)}</ul>
      <Log log={d.log} names={names} />
    </Block>
  );
};
