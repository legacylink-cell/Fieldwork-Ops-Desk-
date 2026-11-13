import { useCallback, useEffect, useState } from "react";
import { Link, useLocation, useOutletContext } from "react-router-dom";
import { toast } from "sonner";
import { http, money, money2, num, fmtDate, errText } from "@/lib/api";
import { Shell, AppHead, useLoader } from "@/components/app/AppShell";
import { Pill, Empty, Block, Figure } from "@/components/app/Ui";
import { SavingsChart } from "@/components/app/SavingsChart";
import { Thread } from "@/components/app/Thread";
import { CatalogGrid } from "@/components/app/Catalog";
import { useCatalog } from "@/pages/Automations";
import { TrialBanner } from "@/components/app/Trial";
import { SetupStatusBar } from "@/components/app/SetupStatus";
import { OverviewSummary, SavingsEstimate, ToolCards, MoreTools, PlanBlock } from "@/components/app/OverviewTools";

const MenuLink = ({ testid = "portal-empty-menu-link" }) => <Link to="/portal/automations" className="btn-ink !py-2.5" data-testid={testid}>Browse the automation menu</Link>;

export function PortalLayout() {
  const fetcher = useCallback(() => http.get("/portal/summary").then((r) => r.data), []);
  const { data, error, reload } = useLoader(fetcher);
  const { pathname } = useLocation();
  useEffect(() => { reload(); }, [pathname, reload]);
  if (error) return <div className="wrap py-24" data-testid="portal-error"><p className="display text-3xl">We couldn't load your portal.</p><button className="btn-ink mt-6" onClick={reload}>Try again</button></div>;
  if (!data) return <div className="wrap py-24 kicker" data-testid="portal-loading">Opening your portal…</div>;
  const name = data.user.company || data.user.name || data.user.email;
  const tabs = [
    ["/portal", "Overview", "overview"], ["/portal/automations", "Automation menu", "menu"],
    ["/portal/requests", "My requests", "requests"], ["/portal/invoices", "Invoices", "invoices"],
    ["/portal/messages", "Messages", "messages", data.unread_messages], ["/portal/audits", "Your audits", "audits", data.audits.length || null],
    ["/portal/chatbot", "Chatbot", "chatbot"], ["/portal/tools", "Tools", "tools"], ["/portal/quotes", "Quotes", "quotes"], ["/portal/chaser", "Invoice chaser", "chaser"], ["/portal/onboarding", "Onboarding", "onboarding"], ["/portal/appointments", "Appointments", "appointments"], ["/portal/crm", "CRM entry", "crm"], ["/portal/ops-report", "Weekly report", "ops-report"], ["/portal/triage", "Support triage", "triage"],
    ["/portal/profile", "Business profile", "profile"], ["/portal/billing", "Tools & billing", "billing"],
  ];
  const n = data.tools_on;
  const plan = n ? ` · ${n} tool${n > 1 ? "s" : ""} active` : "";
  return <Shell testid="portal-page" prefix="portal" tabs={tabs} ctx={{ data, reload }}
    head={<><AppHead kicker={`Client portal${plan}`} title={name} testid="portal-company-name" /><TrialBanner /><SetupStatusBar /></>} />;
}

const CompanyPrompt = ({ reload }) => {
  const [company, setCompany] = useState("");
  const save = async (e) => {
    e.preventDefault();
    try { await http.patch("/portal/profile", { company }); reload(); } catch (ex) { toast(errText(ex)); }
  };
  return (
    <form onSubmit={save} className="mt-8 border border-vermilion p-5 flex flex-col sm:flex-row gap-3 sm:items-end" data-testid="portal-company-prompt">
      <div className="flex-1"><label htmlFor="pc" className="label">Add your company name</label>
        <input id="pc" value={company} onChange={(e) => setCompany(e.target.value)} className="field !text-base" data-testid="portal-company-input" /></div>
      <button className="btn-ink" disabled={!company.trim()} data-testid="portal-company-save">Save</button>
    </form>
  );
};

const NoTools = () => (
  <Empty testid="overview-no-tools" action={<MenuLink testid="overview-no-tools-link" />}>You have no tools on yet. Start a free trial or pick one from the menu.</Empty>
);

const LegacyRecords = ({ totals, monthly, automations }) => {
  const active = automations.filter((a) => a.status === "Live");
  return (<>
    {totals.entries > 0 && (
      <div className="mt-8 grid grid-cols-1 sm:grid-cols-3 border-y border-ink sm:divide-x divide-rule" data-testid="portal-recorded-totals">
        <div className="sm:pr-8"><Figure label="Hours recorded by Fieldwork" value={num(totals.hours, 2)} sub={`from ${totals.entries} savings ${totals.entries === 1 ? "entry" : "entries"}`} testid="portal-total-hours" /></div>
        <div className="sm:px-8 border-t sm:border-t-0 border-rule"><Figure label="Saved to date" value={money2(totals.dollars)} sub="as recorded by Fieldwork" testid="portal-total-dollars" /></div>
        <div className="sm:pl-8 border-t sm:border-t-0 border-rule"><Figure label="Custom automations live" value={active.length} sub={`${num(active.reduce((s, a) => s + a.hours_per_week, 0), 2)} h/wk combined`} testid="portal-active-count" /></div>
      </div>
    )}
    {monthly.length > 0 && <Block n="·" title="Monthly savings" testid="portal-monthly"><SavingsChart data={monthly} /></Block>}
  </>);
};

export function PortalOverview() {
  const { data, reload } = useOutletContext();
  const { totals, monthly, projects, automations } = data;
  const fetcher = useCallback(() => http.get("/portal/overview").then((r) => r.data), []);
  const { data: o, error } = useLoader(fetcher);
  return (
    <div data-testid="portal-overview">
      {!data.user.company && <CompanyPrompt reload={reload} />}
      {error && <p className="mt-8 text-sm" data-testid="overview-error">We couldn't load your tools just now. Refresh the page to try again.</p>}
      {!o && !error && <p className="mt-8 kicker" data-testid="overview-loading">Loading your tools…</p>}
      {o && <PlanBlock plan={o.plan} />}
      {o && (o.tools.length ? <>
        <OverviewSummary o={o} />
        <SavingsEstimate s={o.savings} />
        {o.rest.length > 0 && <Block n="01" title={o.plan.items.some((i) => i.has_access) ? "Your other tools" : "Your tools"} testid="overview-tools"><ToolCards tools={o.rest} /></Block>}
      </> : <div className="mt-8"><NoTools /></div>)}
      <LegacyRecords totals={totals} monthly={monthly} automations={automations} />

      {automations.length > 0 && <Block n="·" title="Custom automations" testid="portal-automations">
        {(
          <ul className="border-t border-rule">
            {automations.map((a) => (
              <li key={a.id} className="py-5 border-b border-rule grid grid-cols-12 gap-3 items-baseline" data-testid={`portal-automation-${a.id}`}>
                <div className="col-span-12 sm:col-span-7"><p className="text-lg font-semibold">{a.name}</p><p className="text-sm text-ink-2 mt-1">{a.description}</p></div>
                <div className="col-span-6 sm:col-span-2"><Pill status={a.status} testid={`portal-automation-${a.id}-status`} /></div>
                <p className="col-span-6 sm:col-span-3 text-right figure text-2xl" data-testid={`portal-automation-${a.id}-hours`}>{num(a.hours_per_week, 2)} <span className="text-sm">h/wk</span></p>
              </li>
            ))}
          </ul>
        )}
      </Block>}

      {projects.length > 0 && <Block n="·" title="Projects" testid="portal-projects">
        {(
          <ul className="grid grid-cols-1 md:grid-cols-2 border-t border-l border-ink">
            {projects.map((p) => (
              <li key={p.id} className="p-5 sm:p-6 border-b border-r border-ink bg-sheet" data-testid={`portal-project-${p.id}`}>
                <div className="flex items-start justify-between gap-3"><p className="display text-2xl font-medium">{p.name}</p><Pill status={p.status} testid={`portal-project-${p.id}-status`} /></div>
                <p className="mt-3 text-sm text-ink-2 leading-relaxed">{p.description}</p>
                {p.due_date && <p className="mt-3 font-mono text-[11px] uppercase tracking-[0.14em] text-ink-3">Target: {fmtDate(p.due_date)}</p>}
              </li>
            ))}
          </ul>
        )}
      </Block>}
      {o && <MoreTools others={o.others} />}
    </div>
  );
}

export function PortalMenu() {
  const items = useCatalog();
  useEffect(() => { if (items?.length && window.location.hash) document.getElementById(window.location.hash.slice(1))?.scrollIntoView(); }, [items]);
  return (
    <Block n="·" title="Automation menu" testid="portal-menu">
      <p className="mb-6 text-ink-2 max-w-2xl">Every tool has a monthly price. Setup is free if you do it yourself, or Fieldwork can do it for a one-time fee. Open any tool you already have, whether paid, on free access or in your free trial, and buy only the ones you want to keep.</p>
      {items === null ? <p className="kicker">Loading…</p> : <CatalogGrid items={items} />}
    </Block>
  );
}

export function PortalRequests() {
  const { data } = useOutletContext();
  return (
    <Block n="·" title="My requests" testid="portal-requests" right={<MenuLink testid="portal-requests-menu-link" />}>
      {data.requests.length === 0 ? <Empty testid="portal-requests-empty">No requests yet. Pick something from the menu and it'll show up here with its status.</Empty> : (
        <ul className="border-t border-rule">
          {data.requests.map((r) => (
            <li key={r.id} className="py-5 border-b border-rule flex flex-col sm:flex-row sm:items-baseline gap-2 sm:gap-6" data-testid={`portal-request-${r.id}`}>
              <div className="flex-1 min-w-0"><p className="text-lg font-semibold" data-testid={`portal-request-${r.id}-name`}>{r.catalog_name}</p>
                {r.note && <p className="text-sm text-ink-2 mt-1 break-words">“{r.note}”</p>}</div>
              <p className="font-mono text-xs text-ink-3">{fmtDate(r.created_at)}</p>
              <Pill status={r.status} testid={`portal-request-${r.id}-status`} />
            </li>
          ))}
        </ul>
      )}
    </Block>
  );
}

export function PortalInvoices() {
  const { data } = useOutletContext();
  return (
    <Block n="·" title="Invoices" testid="portal-invoices">
      {data.invoices.length === 0 ? <Empty testid="portal-invoices-empty">No invoices yet. Nothing to pay, nothing to chase.</Empty> : (
        <div className="overflow-x-auto border border-ink bg-sheet">
          <table className="w-full min-w-[520px] text-sm">
            <thead><tr className="border-b border-ink text-left font-mono text-[11px] uppercase tracking-[0.12em] text-ink-2">
              {["Number", "Date", "Description", "Amount", "Status"].map((h) => <th key={h} className={`p-3 font-medium ${h === "Amount" ? "text-right" : ""}`}>{h}</th>)}
            </tr></thead>
            <tbody>
              {data.invoices.map((i) => (
                <tr key={i.id} className="border-b border-rule last:border-0" data-testid={`portal-invoice-${i.id}`}>
                  <td className="p-3 font-mono">{i.number}</td><td className="p-3 font-mono">{fmtDate(i.date)}</td>
                  <td className="p-3">{i.description}</td><td className="p-3 font-mono text-right">{money2(i.amount)}</td>
                  <td className="p-3"><Pill status={i.status} testid={`portal-invoice-${i.id}-status`} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="mt-3 text-sm text-ink-2">Questions about an invoice? Send us a message and we'll sort it out.</p>
    </Block>
  );
}

export function PortalMessages() {
  const fetcher = useCallback(() => http.get("/portal/messages").then((r) => r.data), []);
  const { data, reload: refetch } = useLoader(fetcher);
  const send = async (body) => {
    try { await http.post("/portal/messages", { body }); await refetch(); } catch (e) { toast(errText(e)); }
  };
  return (
    <Block n="·" title="Messages" testid="portal-messages">
      <p className="mb-5 text-ink-2">Straight to Fieldwork. We read every message ourselves and aim to reply within two business days.</p>
      {data ? <Thread messages={data} me="client" onSend={send} testid="portal-thread" /> : <p className="kicker">Loading…</p>}
    </Block>
  );
}

export function PortalAudits() {
  const { data } = useOutletContext();
  return (
    <Block n="·" title="Your audits" testid="portal-audits">
      {data.audits.length === 0 ? <Empty testid="portal-audits-empty" action={<Link to="/audit" className="btn-ink !py-2.5" data-testid="portal-audits-run-link">Run the free audit</Link>}>
        No audits under {data.user.email} yet.</Empty> : (
        <ul className="border-t border-rule">
          {data.audits.map((a) => (
            <li key={a.id} data-testid={`portal-audit-${a.id}`}>
              <Link to={`/report/${a.id}`} className="group py-5 border-b border-rule grid grid-cols-12 gap-3 items-baseline" data-testid={`portal-audit-link-${a.id}`}>
                <div className="col-span-12 sm:col-span-7"><p className="text-lg font-semibold group-hover:text-vermilion transition-colors">{a.headline}</p>
                  <p className="font-mono text-[11px] uppercase tracking-[0.14em] text-ink-3 mt-1">{fmtDate(a.created_at)} · {a.model_label}</p></div>
                <p className="col-span-6 sm:col-span-2 figure">{num(a.hours_week, 2)} h/wk</p>
                <p className="col-span-6 sm:col-span-3 figure text-right">{money(a.annual_usd)}/yr</p>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Block>
  );
}
