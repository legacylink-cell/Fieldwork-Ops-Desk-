import { useEffect, useState } from "react";
import { http, errText } from "@/lib/api";

const MODES = {
  default: { title: "Remove test data", phrase: "DELETE TEST DATA", note: "Removes test and demo accounts (tscheck, @resend.dev, @example.com, demo clients) and their records." },
  full: { title: "Pre-launch full reset", phrase: "RESET ALL DATA", note: "Deletes every user except the owner, and all leads, audits, requests, messages, logs, chatbot, triage, quotes, invoices, appointments, CRM, trials and checkout records." },
};

const Counts = ({ rows, testid }) => (
  <ul className="mt-3 grid grid-cols-2 sm:grid-cols-4 gap-x-6 gap-y-1 font-mono text-xs" data-testid={testid}>
    {Object.entries(rows).map(([c, n]) => <li key={c} className="flex justify-between border-b border-rule py-1"><span className="text-ink-2">{c}</span><span>{n}</span></li>)}
  </ul>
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

export const ProdCleanup = () => {
  const [s, setS] = useState(null);
  const [done, setDone] = useState(null);
  const load = () => http.get("/admin/prod-cleanup").then((r) => setS(r.data)).catch(() => setS(false));
  useEffect(() => { load(); }, []);
  if (!s) return null;
  const kept = s.default.kept;
  return (
    <section className="mt-10 border-2 border-vermilion bg-sheet p-5 sm:p-7" data-testid="admin-prod-cleanup">
      <p className="kicker text-vermilion">Production cleanup</p>
      <p className="mt-2 text-sm text-ink-2">Always keeps {s.owner_email}, the catalog ({kept.catalog}), the sample report ({kept.sample_reports}), the legal details and the live Stripe setup.</p>
      {done && (
        <div className="mt-4 bg-paper border border-ink p-4" data-testid="admin-prod-cleanup-result">
          <p className="font-mono text-sm">Deleted {done.total} records.</p>
          <p className="kicker mt-3">Remaining</p>
          <Counts rows={done.remaining} testid="admin-prod-cleanup-remaining" />
        </div>
      )}
      {["default", "full"].map((k) => <Mode key={k} k={k} d={s[k]} isOwner={s.is_owner} ownerEmail={s.owner_email} onDone={(r) => { setDone(r); load(); }} />)}
    </section>
  );
};
