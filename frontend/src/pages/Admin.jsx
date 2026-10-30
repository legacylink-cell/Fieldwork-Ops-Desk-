import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useOutletContext, useParams, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { http, errText, money, money2, num, fmtDate, fmtMonth } from "@/lib/api";
import { Shell, AppHead, useLoader } from "@/components/app/AppShell";
import { Pill, Empty, Block, Figure } from "@/components/app/Ui";
import { Thread } from "@/components/app/Thread";
import { CrudList } from "@/components/app/CrudList";
import { AdminPlanTools, activeToolCount } from "@/components/app/AdminPlanTools";
import { StripeStatus } from "@/components/app/StripeStatus";
import { MailerStatus } from "@/components/app/MailerStatus";
import { ProdCleanup } from "@/components/app/ProdCleanup";
import { SalesStrip } from "@/components/app/SalesStrip";
import { TempPassword } from "@/components/app/TempPassword";
import { FreeAccess } from "@/components/app/FreeAccess";

export const REQUEST_STATUSES = ["Requested", "Scoping", "Quoted", "In progress", "Live", "Declined"];
const get = (url) => () => http.get(url).then((r) => r.data);

export function AdminLayout() {
  const fetcher = useMemo(() => get("/admin/overview"), []);
  const { data, reload } = useLoader(fetcher);
  const tabs = [
    ["/admin", "Overview", "overview"], ["/admin/leads", "Leads", "leads"], ["/admin/clients", "Clients", "clients"],
    ["/admin/requests", "Requests", "requests", data?.open_requests || null], ["/admin/catalog", "Catalog", "catalog"],
    ["/admin/messages", "Messages", "messages", data?.unread_messages || null],
  ];
  return <Shell testid="admin-page" prefix="admin" tabs={tabs} ctx={{ overview: data, reloadOverview: reload }}
    head={<AppHead kicker="Fieldwork admin" title="The ops desk" testid="admin-title" />} />;
}

export function AdminOverview() {
  const { overview } = useOutletContext();
  const cells = overview && [["Leads", overview.leads, "/admin/leads", "leads"], ["Clients", overview.clients, "/admin/clients", "clients"],
    ["Open requests", overview.open_requests, "/admin/requests", "open-requests"], ["Unread messages", overview.unread_messages, "/admin/messages", "unread"]];
  return (
    <>
    <SalesStrip />
    {!overview ? <p className="kicker mt-8">Loading…</p> : (
    <div className="mt-8 grid grid-cols-2 lg:grid-cols-4 border-t border-l border-ink" data-testid="admin-overview">
      {cells.map(([l, v, to, id]) => (
        <Link key={id} to={to} className="p-5 sm:p-7 border-b border-r border-ink bg-sheet hover:bg-paper transition-colors" data-testid={`admin-overview-${id}`}>
          <p className="kicker">{l}</p><p className="figure text-5xl sm:text-6xl mt-3">{v}</p>
        </Link>
      ))}
    </div>
    )}
    <StripeStatus />
    <ProdCleanup />
    <MailerStatus />
    </>
  );
}

export function AdminLeads() {
  const [source, setSource] = useState("");
  const fetcher = useMemo(() => get(`/admin/leads${source ? `?source=${source}` : ""}`), [source]);
  const { data } = useLoader(fetcher);
  return (
    <Block n="·" title="Leads" testid="admin-leads" right={
      <div className="flex gap-2">{[["", "All"], ["audit", "Audit"], ["contact", "Contact"]].map(([v, l]) => (
        <button key={l} onClick={() => setSource(v)} className={`btn !py-1.5 !px-3 !text-xs border ${source === v ? "bg-ink text-paper border-ink" : "border-ink/40"}`} data-testid={`admin-leads-filter-${l.toLowerCase()}`}>{l}</button>
      ))}</div>}>
      {!data ? <p className="kicker">Loading…</p> : data.length === 0 ? <Empty testid="admin-leads-empty">No leads yet.</Empty> : (
        <div className="overflow-x-auto border border-ink bg-sheet">
          <table className="w-full min-w-[760px] text-sm">
            <thead><tr className="border-b border-ink text-left font-mono text-[11px] uppercase tracking-[0.12em] text-ink-2">
              {["Date", "Source", "Name / email", "Company", "Detail"].map((h) => <th key={h} className="p-3 font-medium">{h}</th>)}</tr></thead>
            <tbody>{data.map((l) => (
              <tr key={l.id} className="border-b border-rule align-top" data-testid={`admin-lead-${l.id}`}>
                <td className="p-3 font-mono whitespace-nowrap">{fmtDate(l.created_at)}</td>
                <td className="p-3"><Pill status={l.source === "audit" ? "Audit" : "Contact"} testid={`admin-lead-${l.id}-source`} /></td>
                <td className="p-3"><p className="font-semibold">{l.name || "-"}</p><p className="text-ink-2 break-all">{l.email}</p></td>
                <td className="p-3">{l.company || "-"}</td>
                <td className="p-3 max-w-[320px]">
                  {l.report_id ? <Link to={`/report/${l.report_id}`} className="underline underline-offset-4 text-vermilion" data-testid={`admin-lead-${l.id}-report-link`}>View report {l.report_id}</Link>
                    : l.source === "audit" ? <span className="text-ink-3">Report not generated</span> : <span className="text-ink-2 line-clamp-3">{l.message}</span>}
                </td>
              </tr>))}</tbody>
          </table>
        </div>
      )}
    </Block>
  );
}

const CLIENT_FIELDS = [
  { key: "name", label: "Contact name" }, { key: "company", label: "Company" },
  { key: "email", label: "Email", type: "email" }, { key: "password", label: "Temporary password (8+)", type: "text" },
];

export function AdminClients() {
  const fetcher = useMemo(() => get("/admin/clients"), []);
  const { data, reload } = useLoader(fetcher);
  return (
    <Block n="·" title="Clients" testid="admin-clients">
      {!data ? <p className="kicker">Loading…</p> : (
        <CrudList prefix="admin-client" basePath="/admin/clients" items={data.map((r) => ({ ...r, id: r.user.id }))} fields={CLIENT_FIELDS} onChanged={reload}
          addLabel="Add client" emptyText="No clients yet." noActions
          renderRow={(r) => (
            <Link to={`/admin/clients/${r.user.id}`} className="group grid grid-cols-12 gap-3 items-baseline" data-testid={`admin-client-link-${r.user.id}`}>
              <div className="col-span-12 sm:col-span-6 min-w-0"><p className="display text-2xl font-medium group-hover:text-vermilion transition-colors">{r.user.company || r.user.name || r.user.email}</p>
                <p className="text-sm text-ink-2 break-all">{r.user.name} · {r.user.email}</p></div>
              <p className="col-span-4 sm:col-span-2 font-mono text-xs" data-testid={`admin-client-plan-${r.user.id}`}>{(() => { const n = activeToolCount(r.user); return n ? `${n} tool${n > 1 ? "s" : ""} active` : r.user.trial?.status === "running" && r.user.trial.ends_at > new Date().toISOString() ? `Trial · ends ${fmtDate(r.user.trial.ends_at)}` : "No tools"; })()}{r.user.suspended ? " · suspended" : ""}<br />{r.chats_used} chats</p>
              <p className="col-span-4 sm:col-span-2 figure">{num(r.totals.hours, 2)} h</p>
              <p className="col-span-4 sm:col-span-2 figure text-right">{money(r.totals.dollars)}</p>
            </Link>
          )} />
      )}
    </Block>
  );
}

const F = {
  projects: [{ key: "name", label: "Project name" }, { key: "status", label: "Status", type: "select", options: ["Scoping", "Building", "Live", "Paused"], default: "Scoping" },
    { key: "due_date", label: "Target date", type: "date" }, { key: "description", label: "Description", type: "textarea", wide: true }],
  automations: [{ key: "name", label: "Automation name" }, { key: "status", label: "Status", type: "select", options: ["Live", "Building", "Paused"], default: "Live" },
    { key: "hours_per_week", label: "Hours saved / week", type: "number" }, { key: "started_on", label: "Started on", type: "date" },
    { key: "description", label: "Description", type: "textarea", wide: true }],
  savings: [{ key: "month", label: "Month", type: "month", default: new Date().toISOString().slice(0, 7) }, { key: "hours", label: "Hours saved", type: "number" },
    { key: "dollars", label: "Dollars saved", type: "number" }, { key: "note", label: "Note" }],
  invoices: [{ key: "number", label: "Invoice number" }, { key: "date", label: "Date", type: "date", default: new Date().toISOString().slice(0, 10) },
    { key: "amount", label: "Amount ($)", type: "number" }, { key: "status", label: "Status", type: "select", options: ["Due", "Paid"], default: "Due" },
    { key: "description", label: "Description", wide: true }],
};

const ROWS = {
  projects: (p) => <div className="flex flex-wrap items-baseline gap-3"><span className="font-semibold">{p.name}</span><Pill status={p.status} /><span className="text-sm text-ink-2">{p.description}</span></div>,
  automations: (a) => <div className="flex flex-wrap items-baseline gap-3"><span className="font-semibold">{a.name}</span><Pill status={a.status} /><span className="figure">{num(a.hours_per_week, 2)} h/wk</span></div>,
  savings: (s) => <div className="flex flex-wrap items-baseline gap-4"><span className="font-mono">{fmtMonth(s.month)}</span><span className="figure">{num(s.hours, 2)} h</span><span className="figure">{money2(s.dollars)}</span><span className="text-sm text-ink-2">{s.note}</span></div>,
  invoices: (i) => <div className="flex flex-wrap items-baseline gap-4"><span className="font-mono">{i.number}</span><span className="font-mono text-sm">{fmtDate(i.date)}</span><span className="figure">{money2(i.amount)}</span><Pill status={i.status} /></div>,
};

export const RequestStatusSelect = ({ r, onChanged }) => (
  <select value={r.status} onChange={async (e) => {
    try { await http.patch(`/admin/requests/${r.id}`, { status: e.target.value }); toast(`Status set to ${e.target.value}.`); onChanged(); } catch (ex) { toast(errText(ex)); }
  }} className="field !py-1.5 !text-sm !w-auto bg-transparent" data-testid={`admin-request-status-${r.id}`}>
    {REQUEST_STATUSES.map((s) => <option key={s}>{s}</option>)}
  </select>
);

const AdminThread = ({ cid, onRead }) => {
  const fetcher = useMemo(() => get(`/admin/clients/${cid}/messages`), [cid]);
  const { data, reload } = useLoader(fetcher);
  useEffect(() => { if (data) onRead?.(); }, [data, onRead]);
  const send = async (body) => { try { await http.post(`/admin/clients/${cid}/messages`, { body }); await reload(); } catch (e) { toast(errText(e)); } };
  return data ? <Thread messages={data} me="admin" onSend={send} testid="admin-thread" placeholder="Reply to the client…" /> : <p className="kicker">Loading…</p>;
};

export function AdminClientDetail() {
  const { cid } = useParams();
  const { reloadOverview } = useOutletContext();
  const fetcher = useMemo(() => get(`/admin/clients/${cid}`), [cid]);
  const { data, error, reload } = useLoader(fetcher);
  if (error) return <Empty testid="admin-client-missing">Client not found.</Empty>;
  if (!data) return <p className="kicker mt-8">Loading…</p>;
  const sections = [["projects", "Projects", data.project_list], ["automations", "Automations", data.automation_list], ["savings", "Savings entries", data.savings_list], ["invoices", "Invoices", data.invoice_list]];
  return (
    <div data-testid="admin-client-detail">
      <div className="mt-8 flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div><Link to="/admin/clients" className="kicker underline underline-offset-4" data-testid="admin-client-back">← All clients</Link>
          <h2 className="display text-4xl sm:text-5xl mt-3 font-medium" data-testid="admin-client-name">{data.user.company || data.user.name}</h2>
          <p className="text-ink-2 mt-1 break-all">{data.user.name} · {data.user.email}</p></div>
      </div>
      <div className="mt-6 grid grid-cols-2 border-y border-ink divide-x divide-rule">
        <div className="pr-6"><Figure label="Hours saved" value={num(data.totals.hours, 2)} testid="admin-client-total-hours" /></div>
        <div className="pl-6"><Figure label="Dollars saved" value={money2(data.totals.dollars)} testid="admin-client-total-dollars" /></div>
      </div>
      <AdminPlanTools data={data} reload={reload} />
      <FreeAccess uid={cid} reload={reload} />
      <TempPassword cid={cid} hasPassword={data.has_password} reload={reload} />
      {sections.map(([key, title, items], i) => (
        <Block key={key} n={String(i + 1).padStart(2, "0")} title={title} testid={`admin-client-${key}`}>
          <CrudList prefix={`admin-${key}`} basePath={`/admin/clients/${cid}/${key}`} items={items} fields={F[key]} renderRow={ROWS[key]}
            onChanged={reload} addLabel={`Add ${title.toLowerCase().replace(/s$/, "").replace("entrie", "entry")}`} emptyText={`No ${title.toLowerCase()} yet.`} />
        </Block>
      ))}
      <Block n="05" title="Requests" testid="admin-client-requests">
        {data.request_list.length === 0 ? <p className="text-ink-2">No requests from this client.</p> : (
          <ul className="border-t border-rule">{data.request_list.map((r) => (
            <li key={r.id} className="py-4 border-b border-rule flex flex-col sm:flex-row sm:items-center gap-3 justify-between">
              <div><p className="font-semibold">{r.catalog_name}</p>{r.note && <p className="text-sm text-ink-2">“{r.note}”</p>}</div>
              <RequestStatusSelect r={r} onChanged={reload} /></li>))}</ul>
        )}
      </Block>
      <Block n="06" title="Messages" testid="admin-client-messages"><AdminThread cid={cid} onRead={reloadOverview} /></Block>
    </div>
  );
}

export function AdminRequests() {
  const fetcher = useMemo(() => get("/admin/requests"), []);
  const { data, reload } = useLoader(fetcher);
  const { reloadOverview } = useOutletContext();
  const changed = () => { reload(); reloadOverview(); };
  return (
    <Block n="·" title="Automation requests" testid="admin-requests">
      {!data ? <p className="kicker">Loading…</p> : data.length === 0 ? <Empty testid="admin-requests-empty">No requests yet.</Empty> : (
        <ul className="border-t border-rule">{data.map((r) => (
          <li key={r.id} className="py-5 border-b border-rule grid grid-cols-12 gap-3 items-center" data-testid={`admin-request-${r.id}`}>
            <div className="col-span-12 sm:col-span-7 min-w-0"><p className="text-lg font-semibold">{r.catalog_name}</p>
              <p className="text-sm text-ink-2"><Link to={`/admin/clients/${r.client_id}`} className="underline underline-offset-4">{r.client_company || r.client_name}</Link> · {fmtDate(r.created_at)}</p>
              {r.note && <p className="text-sm mt-1 break-words">“{r.note}”</p>}</div>
            <div className="col-span-6 sm:col-span-2"><Pill status={r.status} testid={`admin-request-${r.id}-pill`} /></div>
            <div className="col-span-6 sm:col-span-3 text-right"><RequestStatusSelect r={r} onChanged={changed} /></div>
          </li>))}</ul>
      )}
    </Block>
  );
}

const CATALOG_FIELDS = [
  { key: "name", label: "Name" }, { key: "category", label: "Category" },
  { key: "setup_price", label: "Setup price ($)", type: "number" }, { key: "monthly_price", label: "Monthly price ($)", type: "number" },
  { key: "hours_per_week", label: "Expected hours / week", type: "number" }, { key: "sort", label: "Sort order", type: "number" },
  { key: "description", label: "Description", type: "textarea", wide: true }, { key: "hidden", label: "Hidden from the public menu", type: "checkbox" },
];

export function AdminCatalog() {
  const fetcher = useMemo(() => get("/admin/catalog"), []);
  const { data, reload } = useLoader(fetcher);
  return (
    <Block n="·" title="Automation catalog" testid="admin-catalog" right={<Link to="/automations" className="kicker underline underline-offset-4" data-testid="admin-catalog-public-link">View public menu</Link>}>
      {!data ? <p className="kicker">Loading…</p> : (
        <CrudList prefix="admin-catalog" basePath="/admin/catalog" items={data} fields={CATALOG_FIELDS} onChanged={reload} addLabel="Add automation" emptyText="The catalog is empty."
          renderRow={(c) => (
            <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1" data-testid={`admin-catalog-item-${c.slug}`}>
              <span className="font-semibold">{c.name}</span>{c.hidden && <Pill status="Hidden" testid={`admin-catalog-${c.slug}-hidden`} />}
              <span className="figure text-sm">{money(c.setup_price)} + {money(c.monthly_price)}/mo</span><span className="figure text-sm">{num(c.hours_per_week)} h/wk</span>
            </div>
          )} />
      )}
    </Block>
  );
}

export function AdminMessages() {
  const fetcher = useMemo(() => get("/admin/messages"), []);
  const { data, reload } = useLoader(fetcher);
  const { reloadOverview } = useOutletContext();
  const [params, setParams] = useSearchParams();
  const active = params.get("client");
  const onRead = useCallback(() => { reload(); reloadOverview(); }, [reload, reloadOverview]);
  return (
    <Block n="·" title="Messages" testid="admin-messages">
      {!data ? <p className="kicker">Loading…</p> : data.length === 0 ? <Empty testid="admin-messages-empty">No messages yet.</Empty> : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <ul className="lg:col-span-4 border-t border-ink" data-testid="admin-inbox">{data.map((t) => (
            <li key={t.client_id}>
              <button onClick={() => setParams({ client: t.client_id })} className={`w-full text-left py-4 px-3 border-b border-rule transition-colors ${active === t.client_id ? "bg-ink text-paper" : "hover:bg-sheet"}`} data-testid={`admin-inbox-thread-${t.client_id}`}>
                <div className="flex justify-between gap-2"><span className="font-semibold truncate">{t.client_company || t.client_name}</span>
                  {t.unread > 0 && <span className="figure text-[11px] bg-vermilion text-sheet px-1.5 shrink-0" data-testid={`admin-inbox-unread-${t.client_id}`}>{t.unread}</span>}</div>
                <p className={`text-sm mt-1 line-clamp-2 ${active === t.client_id ? "text-paper/70" : "text-ink-2"}`} data-testid={`admin-inbox-last-${t.client_id}`}>{t.last_sender === "admin" ? "You: " : ""}{t.last_body}</p>
              </button>
            </li>))}</ul>
          <div className="lg:col-span-8">{active ? <AdminThread key={active} cid={active} onRead={onRead} /> : <p className="text-ink-2 py-4">Pick a conversation.</p>}</div>
        </div>
      )}
    </Block>
  );
}
