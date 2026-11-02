import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { http, errText } from "@/lib/api";

const MODES = {
  default: { title: "Remove test data", phrase: "DELETE TEST DATA", note: "Removes only accounts marked as test: the old seed accounts, accounts flagged as test, and accounts created outside production. Any account that looks real is always kept. Everything removed can be restored for 30 days." },
  full: { title: "Preview full reset", phrase: "RESET ALL DATA", note: "Preview only. Deletes every user except the owner and all their data. Restorable for 30 days." },
};
const when = (iso) => new Date(iso).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" });

const Counts = ({ rows, testid }) => (
  <ul className="mt-3 grid grid-cols-2 sm:grid-cols-4 gap-x-6 gap-y-1 font-mono text-xs" data-testid={testid}>
    {Object.entries(rows).map(([c, n]) => <li key={c} className="flex justify-between border-b border-rule py-1"><span className="text-ink-2">{c}</span><span>{n}</span></li>)}
  </ul>
);

const Accounts = ({ d, k }) => (
  <div className="mt-4 grid gap-4 sm:grid-cols-2 text-sm">
    <div data-testid={`admin-prod-cleanup-${k}-remove-list`}>
      <p className="kicker">Accounts to remove ({d.remove_accounts.length})</p>
      <ul className="mt-2 space-y-1 font-mono text-xs break-all">
        {d.remove_accounts.length ? d.remove_accounts.map((r) => <li key={r.email}>{r.email} <span className="text-ink-3">({r.reason})</span></li>) : <li className="text-ink-3">none</li>}
      </ul>
    </div>
    <div data-testid={`admin-prod-cleanup-${k}-kept-list`}>
      <p className="kicker">Kept: real account ({d.kept_real.length})</p>
      <ul className="mt-2 space-y-1 font-mono text-xs break-all">
        {d.kept_real.length ? d.kept_real.map((r) => <li key={r.email}>{r.email} <span className="text-ink-3">({r.kept_because.join(", ")})</span></li>) : <li className="text-ink-3">none</li>}
      </ul>
    </div>
  </div>
);

const Mode = ({ k, d, isOwner, ownerEmail, onDone }) => {
  const m = MODES[k];
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const apply = async (ev) => {
    ev.preventDefault();
    setBusy(true); setErr("");
    try { const { data } = await http.post("/admin/prod-cleanup", { mode: k, confirm: typed }); setTyped(""); onDone(data); }
    catch (e) { setErr(errText(e)); }
    setBusy(false);
  };
  return (
    <div className="mt-6 border-t border-ink pt-4" data-testid={`admin-prod-cleanup-${k}`}>
      <p className="display text-2xl">{m.title}</p>
      <p className="mt-1 text-sm text-ink-2">{m.note}</p>
      <p className="mt-3 font-mono text-sm" data-testid={`admin-prod-cleanup-${k}-total`}>{d.total} records to remove</p>
      <Counts rows={d.counts} testid={`admin-prod-cleanup-${k}-counts`} />
      {k === "default" && <Accounts d={d} k={k} />}
      {!isOwner ? <p className="err mt-3" data-testid={`admin-prod-cleanup-${k}-not-owner`}>Sign in as {ownerEmail} to run this.</p> : d.total > 0 && (
        <form onSubmit={apply} className="mt-4 flex flex-wrap gap-3 items-end">
          <div><label htmlFor={`cleanup-${k}`} className="label">Type {m.phrase} to confirm</label>
            <input id={`cleanup-${k}`} value={typed} onChange={(e) => setTyped(e.target.value)} className="field !text-base !w-64" data-testid={`admin-prod-cleanup-${k}-confirm`} /></div>
          <button className="btn-accent" disabled={busy || typed !== m.phrase} data-testid={`admin-prod-cleanup-${k}-apply`}>{busy ? "Working…" : `Apply: ${m.title.toLowerCase()}`}</button>
        </form>
      )}
      {err && <p className="err mt-3" data-testid={`admin-prod-cleanup-${k}-error`}>{err}</p>}
    </div>
  );
};

export const Trash = () => {
  const [rows, setRows] = useState(null);
  const load = useCallback(() => http.get("/admin/accounts/trash").then((r) => setRows(r.data)).catch(() => setRows([])), []);
  useEffect(() => { load(); }, [load]);
  const restore = async (email) => {
    try { const { data } = await http.post("/admin/accounts/restore", { email }); toast(`Restored ${email} (${data.documents} records).${data.has_password ? "" : " Send them a password reset."}`); load(); }
    catch (e) { toast(errText(e)); }
  };
  if (!rows?.length) return null;
  return (
    <div className="mt-6 border-t border-ink pt-4" data-testid="admin-trash">
      <p className="kicker">Removed accounts (restore within 30 days)</p>
      <ul className="mt-3 space-y-2 text-sm">
        {rows.map((r, i) => (
          <li key={`${r.email}-${i}`} className="flex flex-wrap items-center gap-3 border-b border-rule pb-2" data-testid={`admin-trash-row-${i}`}>
            <span className="font-mono text-xs break-all">{r.email}</span><span className="text-xs text-ink-3">{r.company} · {when(r.deleted_at)} · {r.mode}{r.by ? ` · by ${r.by}` : ""}</span>
            <button onClick={() => restore(r.email)} className="btn-line !py-1 !px-3 !text-xs ml-auto" data-testid={`admin-trash-restore-${i}`}>Restore</button>
          </li>
        ))}
      </ul>
    </div>
  );
};

export const ProdCleanup = () => {
  const [s, setS] = useState(null);
  const [done, setDone] = useState(null);
  const load = () => http.get("/admin/prod-cleanup").then((r) => setS(r.data)).catch(() => setS(false));
  useEffect(() => { load(); }, []);
  if (!s || !s.enabled) return null;
  const kept = s.default.kept;
  return (
    <section className="mt-10 border-2 border-vermilion bg-sheet p-5 sm:p-7" data-testid="admin-prod-cleanup">
      <p className="kicker text-vermilion">Production cleanup</p>
      <p className="mt-2 text-sm text-ink-2">Always keeps {s.owner_email}, every real-looking account, the catalog ({kept.catalog}), the sample report ({kept.sample_reports}), the legal details and the Stripe setup.</p>
      {done && (
        <div className="mt-4 bg-paper border border-ink p-4" data-testid="admin-prod-cleanup-result">
          <p className="font-mono text-sm">Moved {done.total} records to the 30-day trash.</p>
          <p className="kicker mt-3">Remaining</p>
          <Counts rows={done.remaining} testid="admin-prod-cleanup-remaining" />
        </div>
      )}
      {Object.keys(MODES).filter((k) => s[k]).map((k) => <Mode key={k} k={k} d={s[k]} isOwner={s.is_owner} ownerEmail={s.owner_email} onDone={(r) => { setDone(r); load(); }} />)}
      <Trash />
    </section>
  );
};
