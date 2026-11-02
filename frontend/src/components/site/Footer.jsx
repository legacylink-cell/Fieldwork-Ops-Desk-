import { Link } from "react-router-dom";
import { NAV } from "@/components/site/Header";
import { BookCall } from "@/components/site/BookCall";
import { LEGAL } from "@/lib/config";
import { PhoneLink, EmailLink } from "@/components/site/ContactLinks";

export const Footer = () => (
  <footer className="bg-ink text-paper mt-24" data-testid="site-footer">
    <div className="wrap pt-16 pb-10">
      <div className="grid grid-cols-1 md:grid-cols-12 gap-10">
        <div className="md:col-span-7">
          <p className="kicker !text-paper/60">Fieldwork · Operations automation</p>
          <p className="display text-4xl sm:text-5xl lg:text-6xl mt-4 max-w-2xl">
            Less retyping. More <em className="text-vermilion">actual work.</em>
          </p>
          <Link to="/audit" className="btn-accent mt-8" data-testid="footer-audit-cta">Run the free audit</Link>
          <div className="mt-8 flex flex-col sm:flex-row gap-3 sm:gap-8 text-paper/90" data-testid="footer-contact">
            <PhoneLink testid="footer-phone-link" className="link-u w-fit" />
            <EmailLink testid="footer-email-link" className="link-u w-fit" />
          </div>
        </div>
        <div className="md:col-span-5 grid grid-cols-2 gap-8 md:pl-10 md:border-l border-paper/20">
          <div>
            <p className="kicker !text-paper/50 mb-4">Pages</p>
            <ul className="space-y-2.5">
              {NAV.map(([to, label, slug]) => (
                <li key={to}><Link to={to} className="link-u text-paper/90" data-testid={`footer-nav-${slug}`}>{label}</Link></li>
              ))}
            </ul>
          </div>
          <div>
            <p className="kicker !text-paper/50 mb-4">Start here</p>
            <ul className="space-y-2.5">
              <li><Link to="/audit" className="link-u text-paper/90" data-testid="footer-nav-audit">Free audit</Link></li>
              <li><Link to="/roi-calculator" className="link-u text-paper/90" data-testid="footer-nav-roi">ROI calculator</Link></li>
              <li><BookCall className="link-u text-paper/90" testid="footer-nav-book" faq={false}>Book a 20-minute discovery call</BookCall></li>
              <li><Link to="/faq" className="link-u text-paper/90" data-testid="footer-faq-link">Questions first? Read the FAQ</Link></li>
            </ul>
          </div>
        </div>
      </div>
      <div className="mt-16 pt-6 border-t border-paper/20 flex flex-col sm:flex-row justify-between gap-3 font-mono text-[11px] uppercase tracking-[0.14em] text-paper/50">
        <span><span data-testid="footer-legal-line" suppressHydrationWarning>© {new Date().getFullYear()} {LEGAL.copyright}</span> · <Link to="/privacy" className="link-u text-paper/80" data-testid="footer-privacy-link">Privacy</Link> · <Link to="/terms" className="link-u text-paper/80" data-testid="footer-terms-link">Terms</Link></span>
        <span>All savings figures are estimates. We show our math.</span>
        <span className="print:hidden" data-testid="footer-credit">Managed by <a href="https://mozeid.com/" target="_blank" rel="noopener" className="link-u text-paper/80" data-testid="footer-credit-link">Mo Studio</a></span>
      </div>
    </div>
  </footer>
);
