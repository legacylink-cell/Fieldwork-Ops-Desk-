import { useEffect, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { Menu, X, ArrowUpRight } from "lucide-react";
import { useAuth, homeFor } from "@/context/AuthContext";
import { TrialCta } from "@/components/site/TrialCta";
import { PhoneLink } from "@/components/site/ContactLinks";

export const NAV = [
  ["/services", "Services", "services"],
  ["/how-we-work", "How We Work", "how-we-work"],
  ["/automations", "Automations", "automations"],
  ["/try", "Try it", "try"],
  ["/pricing", "Pricing", "pricing"],
  ["/roi-calculator", "ROI Calculator", "roi-calculator"],
  ["/faq", "FAQ", "faq"],
  ["/about", "About", "about"],
  ["/contact", "Contact", "contact"],
];

export const Logo = ({ testid = "nav-home" }) => (
  <Link to="/" data-testid={testid} className="flex items-baseline gap-2 shrink-0">
    <span className="display text-[26px] sm:text-[28px] font-semibold leading-none">Fieldwork</span>
    <span className="hidden sm:inline font-mono text-[10px] uppercase tracking-[0.2em] text-vermilion">Ops&nbsp;desk</span>
  </Link>
);

const authLink = (user) => (user ? [homeFor(user), user.role === "admin" ? "Admin" : "Portal"] : ["/login", "Sign in"]);

const MobileMenu = ({ onClose, user, onSignOut }) => {
  const [to, label] = authLink(user);
  return (
    <div className="xl:hidden fixed inset-x-0 top-[65px] bottom-0 z-40 bg-paper border-t border-ink overflow-y-auto" data-testid="mobile-menu">
      <nav className="wrap py-6 flex flex-col">
        {!user && <TrialCta testid="mobile-nav-trial" className="mb-4 pb-5 border-b border-ink" btn="btn-accent" />}
        {[["/", "Home", "home"], ...NAV, ["/audit", "Free audit", "audit"]].map(([href, text, slug], i) => (
          <NavLink key={href} to={href} end onClick={onClose} data-testid={`mobile-nav-${slug}`}
            className={({ isActive }) => `flex items-baseline justify-between py-3.5 border-b border-rule display text-3xl ${isActive ? "text-vermilion" : "text-ink"}`}>
            {text}<span className="font-mono text-xs text-ink-3">{String(i + 1).padStart(2, "0")}</span>
          </NavLink>
        ))}
        <div className="mt-8 grid grid-cols-2 gap-3">
          <Link to={to} onClick={onClose} className="btn-ink" data-testid="mobile-nav-auth">{label}</Link>
          {user ? <button onClick={onSignOut} className="btn-line" data-testid="mobile-nav-sign-out">Sign out</button>
            : <Link to="/audit" onClick={onClose} className="btn-accent" data-testid="mobile-nav-audit-cta">Free audit</Link>}
        </div>
      </nav>
    </div>
  );
};

export const Header = () => {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const { user, logout } = useAuth();
  const nav = useNavigate();
  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => { document.body.style.overflow = open ? "hidden" : ""; }, [open]);
  const [authTo, authLabel] = authLink(user);
  const signOut = async () => { setOpen(false); nav("/", { replace: true }); await logout(); };

  return (
    <header className="sticky top-0 z-50 bg-paper border-b border-ink" data-testid="site-header">
      <div className="wrap h-16 flex items-center justify-between gap-6">
        <Logo />
        <nav className="hidden xl:flex items-center gap-4" data-testid="desktop-nav">
          {NAV.map(([to, label, slug]) => (
            <NavLink key={to} to={to} data-testid={`nav-${slug}`}
              className={({ isActive }) => `text-[13.5px] font-medium link-u ${isActive ? "text-vermilion" : "text-ink"}`}>
              {label}
            </NavLink>
          ))}
          <PhoneLink testid="nav-phone" iconOnly className="2xl:hidden pl-5 border-l border-rule text-ink hover:text-vermilion" />
          <PhoneLink testid="nav-phone-full" icon={false} className="hidden 2xl:inline-flex text-[13.5px] font-medium link-u pl-5 border-l border-rule whitespace-nowrap" />
          {!user && (
            <Link to="/signup" title="Try every tool free for 14 days. No card needed." className="text-[13.5px] font-semibold text-vermilion link-u pl-5 border-l border-rule" data-testid="nav-trial-cta">Start free trial</Link>
          )}
          <NavLink to={authTo} data-testid="nav-auth" aria-hidden={user === null || undefined} tabIndex={user === null ? -1 : undefined}
            className={`text-[14px] font-semibold pl-5 border-l border-rule link-u ${user === null ? "invisible" : ""}`}>{authLabel}</NavLink>
          <Link to="/audit" className="btn-ink !py-2.5 !px-4" data-testid="nav-audit-cta">
            Free audit <ArrowUpRight size={15} />
          </Link>
        </nav>
        <div className="xl:hidden flex items-center gap-4">
          <PhoneLink testid="nav-phone-mobile" iconOnly className="p-2 text-ink hover:text-vermilion" />
          <Link to={authTo} aria-hidden={user === null || undefined} tabIndex={user === null ? -1 : undefined}
            className={`text-sm font-semibold ${user === null ? "invisible" : ""}`} data-testid="nav-auth-mobile">{authLabel}</Link>
          <button className="p-2 -mr-2" onClick={() => setOpen((o) => !o)} aria-label="Menu" data-testid="mobile-menu-toggle">
            {open ? <X size={24} /> : <Menu size={24} />}
          </button>
        </div>
      </div>
      {open && <MobileMenu onClose={() => setOpen(false)} user={user} onSignOut={signOut} />}
    </header>
  );
};
