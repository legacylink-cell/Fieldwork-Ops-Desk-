import { Link } from "react-router-dom";
import { money, num } from "@/lib/api";

export const CatalogCard = ({ item, i, requestTo }) => (
  <article className="flex flex-col p-6 sm:p-7 border-b border-r border-ink bg-sheet transition-colors duration-200 hover:bg-paper" data-testid={`catalog-card-${item.slug}`}>
    <div className="flex items-baseline justify-between gap-3">
      <span className="figure text-sm text-vermilion">{String(i + 1).padStart(2, "0")}</span>
      {item.category && <span className="kicker">{item.category}</span>}
    </div>
    <h3 className="display text-3xl mt-4 font-medium" data-testid={`catalog-card-${item.slug}-name`}>{item.name}</h3>
    <p className="mt-3 text-[15px] leading-relaxed text-ink-2 flex-1">{item.description}</p>
    <dl className="mt-6 grid grid-cols-3 border-t border-rule pt-4 gap-2">
      <div><dt className="kicker !text-[10px]">Setup</dt><dd className="figure text-lg mt-1" data-testid={`catalog-card-${item.slug}-setup`}>{money(item.setup_price)}</dd></div>
      <div><dt className="kicker !text-[10px]">Monthly</dt><dd className="figure text-lg mt-1" data-testid={`catalog-card-${item.slug}-monthly`}>{money(item.monthly_price)}</dd></div>
      <div><dt className="kicker !text-[10px]">Saves</dt><dd className="figure text-lg mt-1" data-testid={`catalog-card-${item.slug}-hours`}>{num(item.hours_per_week)} h/wk</dd></div>
    </dl>
    <Link to={requestTo(item)} className="btn-ink mt-6" data-testid={`catalog-request-${item.slug}`}>Request this</Link>
  </article>
);

export const CatalogGrid = ({ items }) => (
  <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 border-t border-l border-ink" data-testid="catalog-grid">
    {items.map((it, i) => <CatalogCard key={it.id} item={it} i={i} requestTo={(x) => `/automations/${x.slug}/request`} />)}
  </div>
);
