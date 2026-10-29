import "@/App.css";
import { BrowserRouter, Routes, Route, useLocation } from "react-router-dom";
import { Toaster } from "sonner";
import { Layout } from "@/components/site/Layout";
import { AuthProvider } from "@/context/AuthContext";
import { AuthCallback, RequireRole } from "@/components/auth/Auth";
import Home from "@/pages/Home";
import Services from "@/pages/Services";
import HowWeWork from "@/pages/HowWeWork";
import Pricing from "@/pages/Pricing";
import About from "@/pages/About";
import Contact from "@/pages/Contact";
import Audit from "@/pages/Audit";
import Report from "@/pages/Report";
import RoiPage from "@/pages/RoiPage";
import NotFound from "@/pages/NotFound";
import Automations, { RequestAutomation } from "@/pages/Automations";
import { Login, Signup } from "@/pages/AuthPages";
import { PortalLayout, PortalOverview, PortalMenu, PortalRequests, PortalInvoices, PortalMessages, PortalAudits } from "@/pages/Portal";
import { AdminLayout, AdminOverview, AdminLeads, AdminClients, AdminClientDetail, AdminRequests, AdminCatalog, AdminMessages } from "@/pages/Admin";
import { PortalBilling } from "@/pages/Billing";
import { PortalChatbot } from "@/pages/Chatbot";
import TryIt from "@/pages/TryIt";
import { ToolsLayout, ToolsHome, EmailDrafter, ReviewWriter } from "@/pages/Tools";
import { FollowUps } from "@/pages/FollowUps";
import Unsubscribe from "@/pages/Unsubscribe";

const client = (el) => <RequireRole role="client">{el}</RequireRole>;
const admin = (el) => <RequireRole role="admin">{el}</RequireRole>;

function AppRoutes() {
  const location = useLocation();
  // Process a returning Google session before any route renders.
  if (location.hash?.includes("session_id=")) return <AuthCallback />;
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="services" element={<Services />} />
        <Route path="how-we-work" element={<HowWeWork />} />
        <Route path="pricing" element={<Pricing />} />
        <Route path="about" element={<About />} />
        <Route path="contact" element={<Contact />} />
        <Route path="audit" element={<Audit />} />
        <Route path="report/:id" element={<Report />} />
        <Route path="roi-calculator" element={<RoiPage />} />
        <Route path="automations" element={<Automations />} />
        <Route path="try" element={<TryIt />} />
        <Route path="unsubscribe/:token" element={<Unsubscribe />} />
        <Route path="automations/:slug/request" element={client(<RequestAutomation />)} />
        <Route path="login" element={<Login />} />
        <Route path="signup" element={<Signup />} />
        <Route path="portal" element={client(<PortalLayout />)}>
          <Route index element={<PortalOverview />} />
          <Route path="automations" element={<PortalMenu />} />
          <Route path="requests" element={<PortalRequests />} />
          <Route path="invoices" element={<PortalInvoices />} />
          <Route path="messages" element={<PortalMessages />} />
          <Route path="audits" element={<PortalAudits />} />
          <Route path="billing" element={<PortalBilling />} />
          <Route path="chatbot" element={<PortalChatbot />} />
          <Route path="tools" element={<ToolsLayout />}>
            <Route index element={<ToolsHome />} />
            <Route path="email" element={<EmailDrafter />} />
            <Route path="reviews" element={<ReviewWriter />} />
            <Route path="follow-ups" element={<FollowUps />} />
          </Route>
        </Route>
        <Route path="admin" element={admin(<AdminLayout />)}>
          <Route index element={<AdminOverview />} />
          <Route path="leads" element={<AdminLeads />} />
          <Route path="clients" element={<AdminClients />} />
          <Route path="clients/:cid" element={<AdminClientDetail />} />
          <Route path="requests" element={<AdminRequests />} />
          <Route path="catalog" element={<AdminCatalog />} />
          <Route path="messages" element={<AdminMessages />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Toaster
          position="bottom-left"
          theme="light"
          toastOptions={{ style: { background: "#141312", color: "#F3EEE4", border: "none", borderRadius: 0, fontFamily: "Schibsted Grotesk, sans-serif" } }}
        />
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
