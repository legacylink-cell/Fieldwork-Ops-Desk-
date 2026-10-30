import { useEffect, useState } from "react";
import { http } from "@/lib/api";

const usd = (cents) => `$${Math.round((cents || 0) / 100).toLocaleString("en-US")}`;

export const SalesStrip = () => {
  const [s, setS] = useState(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => { http.get("/admin/sales-summary").then((r) => setS(r.data)).catch(() => setFailed(true)); }, []);
  const cells = s ? [["Total sales", s.total_sales.toLocaleString("en-US"), "total"], ["Revenue collected", usd(s.revenue_cents), "revenue"],
    ["This month", usd(s.month_cents), "month"], ["Monthly recurring revenue", usd(s.mrr_cents), "mrr"]] : [];
  return (
    <section className="mt-8" data-testid="admin-sales" aria-labelledby="admin-sales-title">
      <h2 id="admin-sales-title" className="kicker text-vermilion">Sales</h2>
      {failed && <p className="mt-3 border border-ink bg-sheet p-5 text-ink-2" data-testid="admin-sales-error">Sales numbers are unavailable right now.</p>}
      {!s && !failed && <p className="kicker mt-3" data-testid="admin-sales-loading">Loading…</p>}
      {s && (
        <>
          <dl className="mt-3 grid grid-cols-2 lg:grid-cols-4 border-t border-l border-ink bg-ink text-paper">
            {cells.map(([l, v, id]) => (
              <div key={id} className="p-5 sm:p-7 border-b border-r border-paper/20 min-w-0" data-testid={`admin-sales-${id}`}>
                <dt className="kicker text-paper/70">{l}</dt>
                <dd className="figure text-3xl sm:text-5xl mt-3 break-words" data-testid={`admin-sales-${id}-value`}>{v}</dd>
              </div>
            ))}
          </dl>
          {s.empty && <p className="mt-3 text-ink-2" data-testid="admin-sales-empty">No live sales yet. Your first one will show up here.</p>}
          {!s.live_only && <p className="mt-2 font-mono text-xs text-ink-2" data-testid="admin-sales-preview-note">Preview shows test sales only</p>}
        </>
      )}
    </section>
  );
};
