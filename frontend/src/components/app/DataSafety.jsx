import { useEffect, useState } from "react";
import { http, errText } from "@/lib/api";

const KEYS = [["users", "Users"], ["clients", "Clients"], ["disabled_clients", "Disabled"], ["leads", "Leads"], ["audits", "Audits"],
  ["payments", "Payments"], ["stripe_setup", "Stripe setup"], ["trash", "In 30-day trash"]];
const when = (iso) => new Date(iso).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" });

export const DataSafety = () => {
  const [d, setD] = useState(null);
  useEffect(() => { http.get("/admin/data-safety").then((r) => setD(r.data)).catch((e) => setD({ error: errText(e) })); }, []);
  if (!d) return null;
  if (d.error) return <p className="err mt-10" data-testid="admin-data-safety-error">{d.error}</p>;
  const dropped = d.deploys.filter((x) => Object.keys(x.drops || {}).length);
  return (
    <section className="mt-10 border border-ink bg-sheet p-5 sm:p-7" data-testid="admin-data-safety">
      <div className="flex flex-wrap items-center gap-3">
        <p className="kicker">Data safety</p>
        <span className={`font-mono text-[11px] uppercase tracking-[0.14em] px-2 py-1 border ${dropped.length ? "border-vermilion text-vermilion" : "border-ink"}`} data-testid="admin-data-safety-status">
          {dropped.length ? `${dropped.length} start(s) with a drop` : "no drops"}</span>
      </div>
      <ul className="mt-4 grid grid-cols-2 lg:grid-cols-4 gap-x-6 gap-y-1 font-mono text-xs">
        {KEYS.map(([k, l]) => <li key={k} className="flex justify-between gap-3 border-b border-rule py-1.5"><span className="text-ink-2">{l}</span><span data-testid={`admin-data-safety-now-${k}`}>{d.now[k]}</span></li>)}
      </ul>
      <div className="mt-5 overflow-x-auto">
        <table className="w-full font-mono text-xs" data-testid="admin-data-safety-log">
          <thead><tr className="text-left text-ink-2">{["Started", "Build", ...KEYS.slice(0, 6).map(([, l]) => l)].map((h) => <th key={h} className="py-1.5 pr-4 font-normal">{h}</th>)}</tr></thead>
          <tbody>
            {d.deploys.map((x, i) => (
              <tr key={x.at} className={`border-t border-rule ${Object.keys(x.drops || {}).length ? "text-vermilion" : ""}`} data-testid={`admin-data-safety-row-${i}`}>
                <td className="py-1.5 pr-4 whitespace-nowrap">{when(x.at)}</td><td className="pr-4">{x.build}</td>
                {KEYS.slice(0, 6).map(([k]) => <td key={k} className="pr-4">{x.counts[k]}{x.drops?.[k] ? ` (was ${x.drops[k][0]})` : ""}{x.intentional?.[k] ? ` (${x.intentional[k]} deleted by admin)` : ""}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {d.events.length > 0 && (
        <ul className="mt-4 text-xs text-ink-2 space-y-1" data-testid="admin-data-safety-events">
          {d.events.map((e, i) => <li key={i} data-testid={`admin-data-safety-event-${i}`}>{when(e.at)}: {e.event.replaceAll("_", " ")}{e.by ? ` by ${e.by}` : ""}{e.emails?.length ? `, ${e.emails.slice(0, 5).join(", ")}` : ""}
            {e.intentional && <span className="ml-2 font-mono text-[10px] uppercase tracking-[0.12em] border border-ink px-1.5" data-testid={`admin-data-safety-intentional-${i}`}>intentional admin action</span>}</li>)}
        </ul>
      )}
      <p className="mt-3 text-xs text-ink-3">One row is added every time the server starts. Rows are never edited or removed.</p>
    </section>
  );
};
