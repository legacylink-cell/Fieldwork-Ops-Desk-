import { Link } from "react-router-dom";
import { money, num } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { freeOf } from "@/components/app/AdminPlanTools";

const TOOL_PATH = {
  "website-chatbot": "/portal/chatbot", "email-reply-drafter": "/portal/tools/email", "review-replies": "/portal/tools/reviews",
  "lead-follow-up": "/portal/tools/follow-ups", "quote-generator": "/portal/quotes", "client-onboarding-docs": "/portal/onboarding",
  "invoice-chaser": "/portal/chaser", "appointment-reminders": "/portal/appointments", "crm-data-entry": "/portal/crm",
  "weekly-ops-report": "/portal/ops-report", "support-triage": "/portal/triage",
};

const useUnlocked = (slug) => {
  const { user } = useAuth() || {};
  if (!user || user.role !== "client" || !TOOL_PATH[slug]) return { open: false, paid: false };
  const st = (user.tools || {})[slug]?.status;
  const paid = st === "active" || st === "canceling" || !!freeOf(user, slug);
  return { open: paid || user.trial?.status === "running", paid };
};

const CardActions = ({ slug }) => {
  const { open, paid } = useUnlocked(slug);
  const buy = `/portal/billing?tool=${slug}`;
  if (!open) return <Link to={buy} className="btn-ink mt-6" data-testid={`catalog-get-started-${slug}`}>Get started</Link>;
  return (
    <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-3">
      <Link to={TOOL_PATH[slug]} className="btn-ink" data-testid={`catalog-get-started-${slug}`}>Open the tool</Link>
      {!paid && <Link to={buy} className="link-u text-sm" data-testid={`catalog-buy-${slug}`}>Buy it now</Link>}
      {!paid && <span className="w-full font-mono text-[11px] uppercase tracking-[0.12em] text-ink-3" data-testid={`catalog-trial-note-${slug}`}>Included in your free trial</span>}
    </div>
  );
};

export const CatalogCard = ({ item, i }) => (
  <article id={item.slug} className="scroll-mt-24 flex flex-col p-6 sm:p-7 border-b border-r border-ink bg-sheet transition-colors duration-200 hover:bg-paper" data-testid={`catalog-card-${item.slug}`}>
    <div className="flex items-baseline justify-between gap-3">
      <span className="figure text-sm text-vermilion">{String(i + 1).padStart(2, "0")}</span>
      {item.category && <span className="kicker">{item.category}</span>}
    </div>
    <h2 className="display text-3xl mt-4 font-medium" data-testid={`catalog-card-${item.slug}-name`}>{item.name}</h2>
    <p className="mt-3 text-[15px] leading-relaxed text-ink-2 flex-1">{item.description}</p>
    <dl className="mt-6 grid grid-cols-3 border-t border-rule pt-4 gap-2">
      <div><dt className="kicker !text-[10px]">Setup</dt><dd className="figure text-lg mt-1" data-testid={`catalog-card-${item.slug}-setup`}>{money(item.setup_price)}</dd></div>
      <div><dt className="kicker !text-[10px]">Monthly</dt><dd className="figure text-lg mt-1" data-testid={`catalog-card-${item.slug}-monthly`}>{money(item.monthly_price)}</dd></div>
      <div><dt className="kicker !text-[10px]">Est. saving</dt><dd className="figure text-lg mt-1" data-testid={`catalog-card-${item.slug}-hours`}>{num(item.hours_per_week)} h/wk</dd></div>
    </dl>
    <CardActions slug={item.slug} />
  </article>
);

export const CatalogGrid = ({ items }) => (
  <div className="grid grid-cols-1 md:grid-cols-2 border-t border-l border-ink" data-testid="catalog-grid">
    {items.map((it, i) => <CatalogCard key={it.id} item={it} i={i} />)}
  </div>
);
