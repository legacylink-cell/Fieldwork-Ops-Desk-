import "@/App.css";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { Toaster } from "sonner";
import { Layout } from "@/components/site/Layout";
import { ScrollToTop } from "@/components/site/ScrollToTop";
import { VisitCounter } from "@/components/site/VisitCounter";
import { AuthProvider } from "@/context/AuthContext";
import { RequireRole } from "@/components/auth/Auth";
import Home from "@/pages/Home";
import Services from "@/pages/Services";
import HowWeWork from "@/pages/HowWeWork";
import Pricing from "@/pages/Pricing";
import About from "@/pages/About";
import Contact from "@/pages/Contact";
import Audit from "@/pages/Audit";

import RoiPage from "@/pages/RoiPage";
import NotFound from "@/pages/NotFound";
import { useTestTools } from "@/lib/meta";
import Automations, { RequestAutomation } from "@/pages/Automations";
import TryIt from "@/pages/TryIt";
import Faq from "@/pages/Faq";

import { lazy, Suspense } from "react";
const named = (load, name) => lazy(() => load().then((m) => ({ default: m[name] })));
const Report = lazy(() => import("@/pages/Report"));
const Login = named(() => import("@/pages/AuthPages"), "Login");
const Signup = named(() => import("@/pages/AuthPages"), "Signup");
const ForgotPassword = named(() => import("@/pages/PasswordReset"), "ForgotPassword");
const ResetPassword = named(() => import("@/pages/PasswordReset"), "ResetPassword");
const VerifyEmail = lazy(() => import("@/pages/VerifyEmail"));
const portal = () => import("@/pages/Portal");
const PortalLayout = named(portal, "PortalLayout");
const PortalOverview = named(portal, "PortalOverview");
const PortalMenu = named(portal, "PortalMenu");
const PortalRequests = named(portal, "PortalRequests");
const PortalInvoices = named(portal, "PortalInvoices");
const PortalMessages = named(portal, "PortalMessages");
const PortalAudits = named(portal, "PortalAudits");
const adminMod = () => import("@/pages/Admin");
const AdminLayout = named(adminMod, "AdminLayout");
const AdminOverview = named(adminMod, "AdminOverview");
const AdminLeads = named(adminMod, "AdminLeads");
const AdminBrand = named(adminMod, "AdminBrand");
const AdminKpisPage = named(adminMod, "AdminKpisPage");
const AdminClients = named(adminMod, "AdminClients");
const AdminClientDetail = named(adminMod, "AdminClientDetail");
const AdminRequests = named(adminMod, "AdminRequests");
const AdminCatalog = named(adminMod, "AdminCatalog");
const AdminPricingPage = named(adminMod, "AdminPricingPage");
const AdminDecksPage = named(adminMod, "AdminDecksPage");
const AdminSetupRequestsPage = named(adminMod, "AdminSetupRequestsPage");
const AdminMessages = named(adminMod, "AdminMessages");
const PortalBilling = named(() => import("@/pages/Billing"), "PortalBilling");
const PortalChatbot = named(() => import("@/pages/Chatbot"), "PortalChatbot");
const BusinessProfile = named(() => import("@/pages/BusinessProfile"), "BusinessProfile");
const PortalQuotes = named(() => import("@/pages/Quotes"), "PortalQuotes");
const QuotePublic = lazy(() => import("@/pages/QuotePublic"));
const PortalChaser = named(() => import("@/pages/Chaser"), "PortalChaser");
const InvoicePaid = lazy(() => import("@/pages/InvoicePaid"));
const StopReminders = lazy(() => import("@/pages/StopReminders"));
const PortalOnboarding = named(() => import("@/pages/Onboarding"), "PortalOnboarding");
const OnboardingPublic = lazy(() => import("@/pages/OnboardingPublic"));
const PortalAppointments = named(() => import("@/pages/Appointments"), "PortalAppointments");
const ApptPublic = lazy(() => import("@/pages/ApptPublic"));
const DeckShare = lazy(() => import("@/pages/DeckShare"));
const PortalCrm = named(() => import("@/pages/Crm"), "PortalCrm");
const PortalOpsReport = named(() => import("@/pages/OpsReport"), "PortalOpsReport");
const PortalTriage = named(() => import("@/pages/Triage"), "PortalTriage");
const tools = () => import("@/pages/Tools");
const ToolsLayout = named(tools, "ToolsLayout");
const ToolsHome = named(tools, "ToolsHome");
const EmailDrafter = named(tools, "EmailDrafter");
const ReviewWriter = named(tools, "ReviewWriter");
const FollowUps = named(() => import("@/pages/FollowUps"), "FollowUps");
const Unsubscribe = lazy(() => import("@/pages/Unsubscribe"));
const TypeSpecimen = lazy(() => import("@/pages/TypeSpecimen"));
const TypeGate = () => { const t = useTestTools(); return t === undefined ? null : t ? <TypeSpecimen /> : <NotFound />; };
const Privacy = named(() => import("@/pages/Legal"), "Privacy");
const Terms = named(() => import("@/pages/Legal"), "Terms");

const client = (el) => <RequireRole role="client">{el}</RequireRole>;
const admin = (el) => <RequireRole role="admin">{el}</RequireRole>;

function AppRoutes() {
  return (
    <Suspense fallback={<div className="min-h-screen" />}>
    <Routes>
      <Route path="q/:token" element={<QuotePublic />} />
      <Route path="invoice-paid/:token" element={<InvoicePaid />} />
      <Route path="stop-reminders/:token" element={<StopReminders />} />
      <Route path="onboard/:token" element={<OnboardingPublic />} />
      <Route path="appt/:token/:action?" element={<ApptPublic />} />
      <Route path="decks/s/:token" element={<DeckShare />} />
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
        <Route path="faq" element={<Faq />} />
        <Route path="type" element={<TypeGate />} />
        <Route path="privacy" element={<Privacy />} />
        <Route path="terms" element={<Terms />} />
        <Route path="unsubscribe/:token" element={<Unsubscribe />} />
        <Route path="automations/:slug/request" element={client(<RequestAutomation />)} />
        <Route path="login" element={<Login />} />
        <Route path="signup" element={<Signup />} />
        <Route path="forgot-password" element={<ForgotPassword />} />
        <Route path="reset-password" element={<ResetPassword />} />
        <Route path="verify-email" element={<VerifyEmail />} />
        <Route path="portal" element={client(<PortalLayout />)}>
          <Route index element={<PortalOverview />} />
          <Route path="automations" element={<PortalMenu />} />
          <Route path="requests" element={<PortalRequests />} />
          <Route path="invoices" element={<PortalInvoices />} />
          <Route path="messages" element={<PortalMessages />} />
          <Route path="audits" element={<PortalAudits />} />
          <Route path="billing" element={<PortalBilling />} />
          <Route path="chatbot" element={<PortalChatbot />} />
          <Route path="profile" element={<BusinessProfile />} />
          <Route path="quotes" element={<PortalQuotes />} />
          <Route path="chaser" element={<PortalChaser />} />
          <Route path="onboarding" element={<PortalOnboarding />} />
          <Route path="appointments" element={<PortalAppointments />} />
          <Route path="crm" element={<PortalCrm />} />
          <Route path="ops-report" element={<PortalOpsReport />} />
          <Route path="triage" element={<PortalTriage />} />
          <Route path="tools" element={<ToolsLayout />}>
            <Route index element={<ToolsHome />} />
            <Route path="email" element={<EmailDrafter />} />
            <Route path="reviews" element={<ReviewWriter />} />
            <Route path="follow-ups" element={<FollowUps />} />
          </Route>
        </Route>
        <Route path="admin" element={admin(<AdminLayout />)}>
          <Route index element={<AdminOverview />} />
          <Route path="kpis" element={<AdminKpisPage />} />
          <Route path="leads" element={<AdminLeads />} />
          <Route path="brand" element={<AdminBrand />} />
          <Route path="clients" element={<AdminClients />} />
          <Route path="clients/:cid" element={<AdminClientDetail />} />
          <Route path="requests" element={<AdminRequests />} />
          <Route path="catalog" element={<AdminCatalog />} />
          <Route path="pricing" element={<AdminPricingPage />} />
          <Route path="decks" element={<AdminDecksPage />} />
          <Route path="setup-requests" element={<AdminSetupRequestsPage />} />
          <Route path="messages" element={<AdminMessages />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
    </Suspense>
  );
}

// Everything inside the router; the browser wraps it in BrowserRouter, the build-time renderer in StaticRouter.
export function AppShell() {
  return (
    <>
      <ScrollToTop />
      <VisitCounter />
      <AuthProvider>
        <Toaster
          position="bottom-left"
          theme="light"
          toastOptions={{ style: { background: "#141312", color: "#F3EEE4", border: "none", borderRadius: 0, fontFamily: "Schibsted Grotesk, sans-serif" } }}
        />
        <AppRoutes />
      </AuthProvider>
    </>
  );
}

function App() {
  return (
    <BrowserRouter>
      <AppShell />
    </BrowserRouter>
  );
}

export default App;
