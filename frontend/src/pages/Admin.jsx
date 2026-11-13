import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useLocation, useNavigate, useOutletContext, useParams, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { http, errText, money, money2, num, fmtDate, fmtMonth } from "@/lib/api";
import { Shell, AppHead, useLoader } from "@/components/app/AppShell";
import { Pill, Empty, Block, Figure } from "@/components/app/Ui";
import { Thread } from "@/components/app/Thread";
import { CrudList } from "@/components/app/CrudList";
import { AdminPlanTools, activeToolCount } from "@/components/app/AdminPlanTools";
import { StripeStatus } from "@/components/app/StripeStatus";
import { MailerStatus } from "@/components/app/MailerStatus";
import { UnmatchedMail } from "@/components/app/UnmatchedMail";
import { AccountLookup } from "@/components/app/AccountLookup";
import { DataSafety } from "@/components/app/DataSafety";
import { AdminKpis } from "@/components/app/AdminKpis";
import { ProdCleanup } from "@/components/app/ProdCleanup";
import { SalesStrip } from "@/components/app/SalesStrip";
import { TempPassword } from "@/components/app/TempPassword";
import { FreeAccess } from "@/components/app/FreeAccess";
import { AdminLeadsView } from "@/components/app/AdminLeadsView";
import { AdminBrandKit } from "@/components/app/AdminBrand";
import { Confirm, DeleteClient, TrashPanel } from "@/components/app/AdminDelete";
import { AdminPricing } from "@/components/app/AdminPricing";
import { AdminDecks } from "@/components/app/AdminDecks";
import { AdminSetupRequests } from "@/components/app/AdminSetupRequests";

export const REQUEST_STATUSES = ["Requested", "Scoping", "Quoted", "In progress", "Live", "Declined"];
const get = (url) => () => http.get(url).then((r) => r.data);

export function AdminLayout() {
  const fetcher = useMemo(() => get("/admin/overview"), []);
  const { data, reload } = useLoader(fetcher);
  const tabs = [
    ["/admin", "Overview", "overview"], ["/admin/kpis", "KPIs", "kpis"], ["/admin/leads", "Leads", "leads"], ["/admin/brand", "Brand kit", "brand"], ["/admin/clients", "Clients", "clients"],
    ["/admin/requests", "Requests", "requests", data?.open_requests || null], ["/admin/catalog", "Catalog", "catalog"], ["/admin/pricing", "Pricing", "pricing"], ["/admin/decks", "Pitch decks", "decks"], ["/admin/setup-requests", "Setup requests", "setup-requests"],
    ["/admin/messages", "Messages", "messages", data?.unread_messages || null],
  ];
  return <Shell testid="admin-page" prefix="admin" tabs={tabs} ctx={{ overview: data, reloadOverview: reload }}
    head={<AppHead kicker="Fieldwork admin" title="The ops desk" testid="admin-title" />} />;
}

export function AdminOverview() {
  const { overview } = useOutletContext();
  const { hash } = useLocation();
  useEffect(() => {
    if (!hash) return undefined;
    let n = 0, t, top = null;
    const stop = () => { n = 99; };
    const go = () => {
      const el = document.getElementById(hash.slice(1));
      const y = el && el.getBoundingClientRect().top + window.scrollY;
      if (el && y !== top) { top = y; el.scrollIntoView({ block: "start" }); }
      if (n++ < 30) t = setTimeout(go, 100);
    };
    go();
    window.addEventListener("wheel", stop, { once: true });
    window.addEventListener("touchstart", stop, { once: true });
    return () => { clearTimeout(t); window.removeEventListener("wheel", stop); window.removeEventListener("touchstart", stop); };
  }, [hash]);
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
    <UnmatchedMail />
    <AccountLookup />
    <DataSafety />
    <TrashPanel />
    </>
  );
}

export function AdminKpisPage() {
  return <AdminKpis />;
}

export function AdminBrand() {
  return <AdminBrandKit />;
}

export function AdminLeads() {
  return <AdminLeadsView />;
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
            <div className="flex flex-col sm:flex-row sm:items-center gap-3">
            <Link to={`/admin/clients/${r.user.id}`} className="group grid grid-cols-12 gap-3 items-baseline flex-1 min-w-0" data-testid={`admin-client-link-${r.user.id}`}>
              <div className="col-span-12 sm:col-span-6 min-w-0"><p className="display text-2xl font-medium group-hover:text-vermilion transition-colors">{r.user.company || r.user.name || r.user.email}{r.user.disabled_at ? <span className="ml-2 font-mono text-[11px] uppercase tracking-[0.14em] px-2 py-0.5 border border-vermilion text-vermilion align-middle" data-testid={`admin-client-disabled-${r.user.id}`}>disabled</span>
                  : r.user.suspended ? <span className="ml-2 font-mono text-[11px] uppercase tracking-[0.14em] px-2 py-0.5 border border-ink align-middle" data-testid={`admin-client-paused-${r.user.id}`}>paused</span> : null}</p>
                <p className="text-sm text-ink-2 break-all">{r.user.name} · {r.user.email}</p></div>
              <p className="col-span-4 sm:col-span-2 font-mono text-xs" data-testid={`admin-client-plan-${r.user.id}`}>{(() => { const n = activeToolCount(r.user); return n ? `${n} tool${n > 1 ? "s" : ""} active` : r.user.trial?.status === "running" && r.user.trial.ends_at > new Date().toISOString() ? `Trial · ends ${fmtDate(r.user.trial.ends_at)}` : "No tools"; })()}<br />{r.chats_used} chats</p>
              <p className="col-span-4 sm:col-span-2 figure">{num(r.totals.hours, 2)} h</p>
              <p className="col-span-4 sm:col-span-2 figure text-right">{money(r.totals.dollars)}</p>
            </Link>
            <DeleteClient cid={r.user.id} onDone={reload} compact />
            </div>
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

const AdminThread = ({ cid, onRead, onGone }) => {
  const fetcher = useMemo(() => get(`/admin/clients/${cid}/messages`), [cid]);
  const { data, reload } = useLoader(fetcher);
  const [del, setDel] = useState(null);
  useEffect(() => { if (data) onRead?.(); }, [data, onRead]);
  const send = async (body) => { try { await http.post(`/admin/clients/${cid}/messages`, { body }); await reload(); } catch (e) { toast(errText(e)); } };
  const remove = async () => {
    try {
      const { data: r } = await http.post("/admin/messages/delete", del === "thread" ? { client_ids: [cid] } : { message_ids: [del.id] });
      toast(r.message); const wasThread = del === "thread"; setDel(null); await reload(); onRead?.(); if (wasThread) onGone?.();
    } catch (e) { toast.error(errText(e)); }
  };
  if (!data) return <p className="kicker">Loading…</p>;
  return (
    <>
      <Thread messages={data} me="admin" onSend={send} testid="admin-thread" placeholder="Reply to the client…" onDelete={setDel} />
      {data.length > 0 && <button onClick={() => setDel("thread")} className="btn-line !py-1.5 mt-3" data-testid="admin-thread-delete">Delete whole thread ({data.length})</button>}
      <Confirm open={!!del} onClose={() => setDel(null)} title={del === "thread" ? `Delete ${data.length} message${data.length === 1 ? "" : "s"}?` : "Delete this message?"}
        confirmLabel="Delete" testid="admin-message-delete-dialog" onConfirm={remove}>
        <p>It disappears for you and the client and goes to the 30-day trash.</p>
      </Confirm>
    </>
  );
};

const ContactMessages = () => {
  const [rows, setRows] = useState(null);
  const [sel, setSel] = useState([]);
  const [del, setDel] = useState(false);
  const load = useCallback(() => http.get("/admin/contact-messages").then((r) => setRows(r.data)).catch(() => setRows([])), []);
  useEffect(() => { load(); }, [load]);
  const remove = async () => {
    try { const { data } = await http.post("/admin/messages/delete", { contact_ids: sel }); toast(data.message); setSel([]); setDel(false); load(); }
    catch (e) { toast.error(errText(e)); }
  };
  if (!rows) return <p className="kicker">Loading…</p>;
  if (!rows.length) return <Empty testid="admin-contact-empty">No contact form messages.</Empty>;
  return (
    <div data-testid="admin-contact-messages">
      <div className="flex flex-wrap items-center gap-3 mb-2">
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={sel.length === rows.length} onChange={(e) => setSel(e.target.checked ? rows.map((r) => r.id) : [])} data-testid="admin-contact-select-all" />Select all</label>
        <button disabled={!sel.length} onClick={() => setDel(true)} className="btn-line !py-1.5" data-testid="admin-contact-delete-selected">Delete selected ({sel.length})</button>
      </div>
      <ul className="border-t border-ink">{rows.map((m) => (
        <li key={m.id} className="py-4 border-b border-rule flex gap-3" data-testid={`admin-contact-${m.id}`}>
          <input type="checkbox" checked={sel.includes(m.id)} onChange={(e) => setSel(e.target.checked ? [...sel, m.id] : sel.filter((x) => x !== m.id))} className="mt-1 shrink-0" aria-label={`Select message from ${m.email}`} data-testid={`admin-contact-select-${m.id}`} />
          <div className="min-w-0"><p className="font-semibold break-all">{m.name || m.email} <span className="font-normal text-sm text-ink-2">{m.email}{m.company ? ` · ${m.company}` : ""}</span></p>
            <p className="font-mono text-xs text-ink-3">{fmtDate(m.created_at)}</p>
            <p className="mt-1 text-sm whitespace-pre-wrap break-words">{m.message}</p></div>
        </li>))}</ul>
      <Confirm open={del} onClose={() => setDel(false)} title={`Delete ${sel.length} message${sel.length === 1 ? "" : "s"}?`} confirmLabel="Delete" testid="admin-contact-delete-dialog" onConfirm={remove}>
        <p>They go to the 30-day trash. The rest of each lead's timeline stays.</p>
      </Confirm>
    </div>
  );
};

export function AdminClientDetail() {
  const { cid } = useParams();
  const navigate = useNavigate();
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
        <DeleteClient cid={cid} onDone={() => { reloadOverview(); navigate("/admin/clients"); }} />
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
  { key: "hours_per_week", label: "Expected hours / week", type: "number" }, { key: "sort", label: "Sort order", type: "number" },
  { key: "description", label: "Description", type: "textarea", wide: true }, { key: "hidden", label: "Hidden from the public menu", type: "checkbox" },
];

export function AdminPricingPage() {
  return <AdminPricing />;
}

export function AdminDecksPage() {
  return <AdminDecks />;
}

export function AdminSetupRequestsPage() {
  return <AdminSetupRequests />;
}

export function AdminCatalog() {
  const fetcher = useMemo(() => get("/admin/catalog"), []);
  const { data, reload } = useLoader(fetcher);
  return (
    <Block n="·" title="Automation catalog" testid="admin-catalog" right={<div className="flex gap-4"><Link to="/admin/pricing" className="kicker underline underline-offset-4" data-testid="admin-catalog-pricing-link">Edit prices</Link><Link to="/automations" className="kicker underline underline-offset-4" data-testid="admin-catalog-public-link">View public menu</Link></div>}>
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
  const tab = params.get("tab") || "clients";
  const [sel, setSel] = useState([]);
  const [del, setDel] = useState(false);
  const onRead = useCallback(() => { reload(); reloadOverview(); }, [reload, reloadOverview]);
  const removeThreads = async () => {
    try { const { data: r } = await http.post("/admin/messages/delete", { client_ids: sel }); toast(r.message); setSel([]); setDel(false); setParams({}); onRead(); }
    catch (e) { toast.error(errText(e)); }
  };
  const tabBtn = (v, l) => <button onClick={() => setParams(v === "clients" ? {} : { tab: v })} className={`btn !py-1.5 !px-3 !text-xs border ${tab === v ? "bg-ink text-paper border-ink" : "border-ink/40"}`} data-testid={`admin-messages-tab-${v}`}>{l}</button>;
  return (
    <Block n="·" title="Messages" testid="admin-messages" right={<div className="flex gap-2">{tabBtn("clients", "Clients")}{tabBtn("contact", "Contact form")}</div>}>
      {tab === "contact" ? <ContactMessages /> : !data ? <p className="kicker">Loading…</p> : data.length === 0 ? <Empty testid="admin-messages-empty">No messages yet.</Empty> : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-4">
          <div className="flex flex-wrap items-center gap-3 mb-2">
            <button disabled={!sel.length} onClick={() => setDel(true)} className="btn-line !py-1.5" data-testid="admin-inbox-delete-selected">Delete selected threads ({sel.length})</button>
          </div>
          <ul className="border-t border-ink" data-testid="admin-inbox">{data.map((t) => (
            <li key={t.client_id} className="flex items-stretch">
              <input type="checkbox" checked={sel.includes(t.client_id)} onChange={(e) => setSel(e.target.checked ? [...sel, t.client_id] : sel.filter((x) => x !== t.client_id))} className="mx-2 self-center shrink-0" aria-label={`Select thread with ${t.client_company || t.client_name}`} data-testid={`admin-inbox-select-${t.client_id}`} />
              <button onClick={() => setParams({ client: t.client_id })} className={`flex-1 min-w-0 text-left py-4 px-3 border-b border-rule transition-colors ${active === t.client_id ? "bg-ink text-paper" : "hover:bg-sheet"}`} data-testid={`admin-inbox-thread-${t.client_id}`}>
                <div className="flex justify-between gap-2"><span className="font-semibold truncate">{t.client_company || t.client_name}</span>
                  {t.unread > 0 && <span className="figure text-[11px] bg-vermilion text-sheet px-1.5 shrink-0" data-testid={`admin-inbox-unread-${t.client_id}`}>{t.unread}</span>}</div>
                <p className={`text-sm mt-1 line-clamp-2 ${active === t.client_id ? "text-paper/70" : "text-ink-2"}`} data-testid={`admin-inbox-last-${t.client_id}`}>{t.last_sender === "admin" ? "You: " : ""}{t.last_body}</p>
              </button>
            </li>))}</ul>
          </div>
          <div className="lg:col-span-8">{active ? <AdminThread key={active} cid={active} onRead={onRead} onGone={() => setParams({})} /> : <p className="text-ink-2 py-4">Pick a conversation.</p>}</div>
          <Confirm open={del} onClose={() => setDel(false)} title={`Delete ${sel.length} thread${sel.length === 1 ? "" : "s"}?`} confirmLabel="Delete" testid="admin-inbox-delete-dialog" onConfirm={removeThreads}>
            <p>Every message in {sel.length === 1 ? "this thread" : "these threads"} disappears for you and the client and goes to the 30-day trash.</p>
          </Confirm>
        </div>
      )}
    </Block>
  );
}
