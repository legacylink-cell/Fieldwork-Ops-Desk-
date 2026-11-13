import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { http } from "@/lib/api";

const PATHS = { "website-chatbot": "/portal/chatbot", "email-reply-drafter": "/portal/tools/email", "review-replies": "/portal/tools/reviews",
  "lead-follow-up": "/portal/tools/follow-ups", "quote-generator": "/portal/quotes", "client-onboarding-docs": "/portal/onboarding",
  "invoice-chaser": "/portal/chaser", "appointment-reminders": "/portal/appointments", "crm-data-entry": "/portal/crm",
  "weekly-ops-report": "/portal/ops-report", "support-triage": "/portal/triage" };

// Shows done-for-you setup status on the matching tool page.
export const SetupStatusBar = () => {
  const { pathname } = useLocation();
  const [reqs, setReqs] = useState([]);
  useEffect(() => { http.get("/billing/setup-requests").then((r) => setReqs(r.data)).catch(() => {}); }, []);
  const r = reqs.find((x) => x.status !== "Done" && PATHS[x.tool] && pathname.startsWith(PATHS[x.tool]));
  if (!r) return null;
  return (
    <p className="mt-4 border-l-2 border-vermilion pl-4 py-1 text-sm" data-testid="setup-status-bar">
      Done-for-you setup for {r.tool_name}: <span className="font-semibold" data-testid="setup-status-value">{r.status}</span>.{" "}
      {r.status === "Not started" ? "Book your setup call and we'll do it with you. " : "We'll see you on the call. "}
      <a href={r.booking_link} className="link-u" data-testid="setup-status-book">Book or change your setup call</a>
    </p>
  );
};
