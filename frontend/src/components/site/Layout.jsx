import { useEffect } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { Header } from "@/components/site/Header";
import { Footer } from "@/components/site/Footer";

const TITLES = {
  "/": "Fieldwork — Operations automation for owner-run businesses",
  "/services": "Services — Fieldwork",
  "/how-we-work": "How we work — Fieldwork",
  "/pricing": "Pricing — Fieldwork",
  "/about": "About — Fieldwork",
  "/contact": "Contact — Fieldwork",
  "/audit": "Free automation audit — Fieldwork",
  "/roi-calculator": "ROI calculator — Fieldwork",
  "/automations": "Automation menu — Fieldwork",
  "/try": "Try the chatbot — Fieldwork",
  "/login": "Sign in — Fieldwork",
  "/signup": "Create an account — Fieldwork",
};

export const Layout = () => {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
    document.title = TITLES[pathname] || (pathname.startsWith("/report/") ? "Your automation audit — Fieldwork"
      : pathname.startsWith("/portal") ? "Client portal — Fieldwork" : pathname.startsWith("/admin") ? "Admin — Fieldwork" : "Fieldwork");
  }, [pathname]);
  return (
    <div className="app-root">
      <Header />
      <main className="flex-1" data-testid="page-main">
        <Outlet />
      </main>
      <Footer />
    </div>
  );
};
