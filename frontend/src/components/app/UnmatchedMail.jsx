import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { http, errText } from "@/lib/api";

const ROUTES = [["support", "Support"], ["leads", "Leads"], ["drafts", "Drafts"], ["reviews", "Reviews"]];
const when = (iso) => (iso ? new Date(iso).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" }) : "");

const Assign = ({ item, clients, done }) => {
  const [cid, setCid] = useState("");
  const [route, setRoute] = useState(item.route || "support");
  const [busy, setBusy] = useState(false);
  const [q, setQ] = useState("");
  const shown = clients.filter((c) => `${c.company || ""} ${c.email}`.toLowerCase().includes(q.trim().toLowerCase())).slice(0, 50);
  const go = async () => {
    setBusy(true);
    try { const { data } = await http.post(`/admin/inbound/unmatched/${item.id}/assign`, { client_id: cid, route }); toast(data.message); done(); }
    catch (e) { toast.error(errText(e)); } finally { setBusy(false); }
  };
  return (
    <div className="mt-3 grid grid-cols-1 sm:grid-cols-[1fr_1fr_10rem_auto] gap-2" data-testid={`unmatched-assign-form-${item.id}`}>
      <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search clients by name or email" className="field !text-base w-full" aria-label="Search clients" data-testid={`unmatched-assign-search-${item.id}`} />
      <select value={cid} onChange={(e) => setCid(e.target.value)} className="field !text-base w-full" aria-label="Client" data-testid={`unmatched-assign-client-${item.id}`}>
        <option value="">{shown.length ? `Choose a client (${shown.length}${shown.length === 50 ? "+" : ""})` : "No clients match"}</option>
        {shown.map((c) => <option key={c.id} value={c.id}>{c.company ? `${c.company} (${c.email})` : c.email}</option>)}
      </select>
      <select value={route} onChange={(e) => setRoute(e.target.value)} className="field !text-base w-full" aria-label="Route" data-testid={`unmatched-assign-route-${item.id}`}>
        {ROUTES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
      </select>
      <button onClick={go} disabled={!cid || busy} className="btn-ink !py-2" data-testid={`unmatched-assign-submit-${item.id}`}>{busy ? "Filing…" : "Assign"}</button>
    </div>
  );
};

const Item = ({ item, clients, reload }) => {
  const [open, setOpen] = useState(false);
  const [all, setAll] = useState(false);
  const dismiss = async () => {
    try { const { data } = await http.post(`/admin/inbound/unmatched/${item.id}/dismiss`, { all_from_tag: all }); toast(data.message); reload(); }
    catch (e) { toast.error(errText(e)); }
  };
  return (
    <li className="border-b border-rule py-4" data-testid={`unmatched-item-${item.id}`}>
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <p className="font-semibold break-all" data-testid={`unmatched-subject-${item.id}`}>{item.subject}</p>
        <span className="font-mono text-[11px] uppercase tracking-[0.14em] px-2 py-0.5 border border-vermilion text-vermilion" data-testid={`unmatched-reason-${item.id}`}>{item.reason}</span>
      </div>
      <ul className="mt-2 font-mono text-xs text-ink-2 space-y-0.5">
        <li className="break-all">from <span data-testid={`unmatched-sender-${item.id}`}>{item.sender}</span></li>
        <li className="break-all">to <span data-testid={`unmatched-to-${item.id}`}>{item.to}</span></li>
        <li>received <span data-testid={`unmatched-at-${item.id}`}>{when(item.received_at)}</span></li>
      </ul>
      {item.status === "assigned_pending" ? <p className="mt-2 text-sm" data-testid={`unmatched-pending-${item.id}`}>Assigned. Waiting for the next inbox check to file it.</p> : (
        <>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <button onClick={() => setOpen(!open)} className="btn-line !py-1.5" data-testid={`unmatched-assign-toggle-${item.id}`}>Assign to client</button>
            <button onClick={dismiss} className="btn-line !py-1.5" data-testid={`unmatched-dismiss-${item.id}`}>Dismiss</button>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} data-testid={`unmatched-dismiss-all-${item.id}`} />Dismiss all from this tag</label>
          </div>
          {!item.can_process_now && <p className="mt-2 text-xs text-ink-3">This email arrived before we kept a copy. After you assign it, the next inbox check files it from the mailbox.</p>}
          {open && <Assign item={item} clients={clients} done={reload} />}
        </>
      )}
    </li>
  );
};

export const UnmatchedMail = () => {
  const [d, setD] = useState(null);
  const [clients, setClients] = useState([]);
  const load = useCallback(() => http.get("/admin/inbound/unmatched").then((r) => setD(r.data)).catch((e) => setD({ error: errText(e), items: [], count: 0 })), []);
  useEffect(() => {
    load();
    http.get("/admin/clients").then((r) => setClients(r.data.map((x) => ({ id: x.user.id, email: x.user.email, company: x.user.company })))).catch(() => {});
  }, [load]);
  return (
    <section id="unmatched" className="mt-10 border border-ink bg-sheet p-5 sm:p-7 scroll-mt-24" data-testid="admin-unmatched">
      <div className="flex flex-wrap items-center gap-3">
        <p className="kicker">Unmatched mail</p>
        <span className={`font-mono text-[11px] uppercase tracking-[0.14em] px-2 py-1 border ${d?.count ? "border-vermilion text-vermilion" : "border-ink"}`} data-testid="admin-unmatched-count">
          {d ? `${d.count} to review` : "loading"}</span>
      </div>
      <p className="mt-2 text-xs text-ink-3">Forwarded emails sent to a support+, leads+, drafts+ or reviews+ address with an unknown or revoked tag. Assigning files the email through the normal tool, with trial limits. Nothing is deleted from the mailbox.</p>
      {d?.error && <p className="err mt-3" data-testid="admin-unmatched-error">{d.error}</p>}
      {d && !d.items.length && !d.error && <p className="mt-4 text-sm" data-testid="admin-unmatched-empty">Nothing to review.</p>}
      <ul className="mt-2">{d?.items.map((it) => <Item key={it.id} item={it} clients={clients} reload={load} />)}</ul>
    </section>
  );
};
