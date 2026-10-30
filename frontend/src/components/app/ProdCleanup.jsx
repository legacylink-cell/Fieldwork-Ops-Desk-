import { useEffect, useState } from "react";
import { http, errText } from "@/lib/api";

const PHRASE = "DELETE TEST DATA";

export const ProdCleanup = () => {
  const [s, setS] = useState(null);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const load = () => http.get("/admin/prod-cleanup").then((r) => setS(r.data)).catch(() => setS(false));
  useEffect(() => { load(); }, []);
  if (!s) return null;
  const apply = async (ev) => {
    ev.preventDefault();
    setBusy(true); setMsg("");
    try {
      const { data } = await http.post("/admin/prod-cleanup", { confirm: typed });
      setMsg(`Deleted ${data.total} records.`); setTyped(""); load();
    } catch (e) { setMsg(errText(e)); }
    setBusy(false);
  };
  return (
    <section className="mt-10 border-2 border-vermilion bg-sheet p-5 sm:p-7" data-testid="admin-prod-cleanup">
      <p className="kicker text-vermilion">Production cleanup</p>
      <p className="mt-2 text-sm text-ink-2">Removes test and demo accounts and their records. Always keeps {s.owner_email}, the catalog ({s.kept.catalog}) and the sample report ({s.kept.sample_reports}).</p>
      <p className="display text-3xl mt-4" data-testid="admin-prod-cleanup-total">{s.total} records to remove</p>
      {s.examples.length > 0 && <p className="font-mono text-xs text-ink-2 mt-1">e.g. {s.examples.join(", ")}</p>}
      <ul className="mt-4 grid grid-cols-2 sm:grid-cols-4 gap-x-6 gap-y-1 font-mono text-xs" data-testid="admin-prod-cleanup-counts">
        {Object.entries(s.counts).map(([c, n]) => <li key={c} className="flex justify-between border-b border-rule py-1"><span className="text-ink-2">{c}</span><span>{n}</span></li>)}
      </ul>
      {!s.is_owner ? <p className="err mt-4" data-testid="admin-prod-cleanup-not-owner">Sign in as {s.owner_email} to run the cleanup.</p> : s.total > 0 && (
        <form onSubmit={apply} className="mt-5 flex flex-wrap gap-3 items-end">
          <div><label htmlFor="cleanup-confirm" className="label">Type {PHRASE} to confirm</label>
            <input id="cleanup-confirm" value={typed} onChange={(e) => setTyped(e.target.value)} className="field !text-base !w-64" data-testid="admin-prod-cleanup-confirm" /></div>
          <button className="btn-accent" disabled={busy || typed !== PHRASE} data-testid="admin-prod-cleanup-apply">{busy ? "Cleaning up…" : "Apply cleanup"}</button>
        </form>
      )}
      {msg && <p className="mt-3 text-sm" data-testid="admin-prod-cleanup-msg">{msg}</p>}
    </section>
  );
};
