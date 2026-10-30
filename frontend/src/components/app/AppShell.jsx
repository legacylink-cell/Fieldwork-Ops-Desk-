import { useCallback, useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { LogOut } from "lucide-react";
import { useAuth } from "@/context/AuthContext";

export const AppTabs = ({ tabs, prefix, wrap }) => (
  <nav className={`mt-8 border-b border-ink ${wrap ? "" : "-mx-5 sm:mx-0 px-5 sm:px-0 overflow-x-auto"}`} data-testid={`${prefix}-tabs`}>
    <ul className={`flex gap-x-6 sm:gap-x-8 ${wrap ? "flex-wrap" : "min-w-max"}`}>
      {tabs.map(([to, label, slug, badge]) => (
        <li key={to}>
          <NavLink to={to} end data-testid={`${prefix}-tab-${slug}`}
            className={({ isActive }) => `inline-flex items-center gap-2 py-3 text-[15px] font-medium border-b-2 -mb-px transition-colors duration-150 ${isActive ? "border-vermilion text-ink" : "border-transparent text-ink-2 hover:text-ink"}`}>
            {label}{badge ? <span className="figure text-[11px] bg-vermilion text-sheet px-1.5">{badge}</span> : null}
          </NavLink>
        </li>
      ))}
    </ul>
  </nav>
);

export const SignOutButton = () => {
  const { logout } = useAuth();
  const nav = useNavigate();
  return (
    <button onClick={async () => { nav("/", { replace: true }); await logout(); }} className="btn-line !py-2 !px-4 !text-xs" data-testid="sign-out-button">
      <LogOut size={14} /> Sign out
    </button>
  );
};

export const AppHead = ({ kicker, title, testid }) => (
  <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 pt-10 sm:pt-14">
    <div className="min-w-0">
      <p className="kicker"><span className="text-vermilion">{kicker}</span></p>
      <h1 className="display text-4xl sm:text-6xl mt-3 font-medium break-words" data-testid={testid}>{title}</h1>
    </div>
    <SignOutButton />
  </div>
);

export const useLoader = (fn) => {
  const [data, setData] = useState(null);
  const [error, setError] = useState(false);
  const load = useCallback(() => fn().then((d) => { setData(d); setError(false); }).catch(() => setError(true)), [fn]);
  useEffect(() => { load(); }, [load]);
  return { data, error, reload: load };
};

export const Shell = ({ head, tabs, prefix, ctx, testid }) => (
  <div className="wrap pb-10" data-testid={testid}>
    {head}
    <AppTabs tabs={tabs} prefix={prefix} wrap={tabs.length > 9} />
    <Outlet context={ctx} />
  </div>
);
