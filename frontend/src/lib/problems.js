// One source for the "problems we solve" table on the homepage and /automations. Tool names match the catalog exactly.
export const PROBLEMS = [
  { says: "People pay me late", tools: [["invoice-chaser", "Invoice Chaser"]], does: "Sends polite payment reminders before and after the due date, and stops when they pay" },
  { says: "Customers no-show", tools: [["appointment-reminders", "Appointment Reminders"]], does: "Emails reminders with Confirm and Reschedule buttons" },
  { says: "Leads go cold", tools: [["lead-follow-up", "Lead Follow-up"], ["website-chatbot", "Website Chatbot"]], does: "Answers website visitors and follows up with new leads by email" },
  { says: "Quoting takes forever", tools: [["quote-generator", "Quote Generator"]], does: "Builds quotes from your own price list that customers accept online" },
  { says: "Our inbox is drowning", tools: [["support-triage", "Support Triage"], ["email-reply-drafter", "Email Reply Drafter"]], does: "Sorts emails and drafts replies. You click send" },
  { says: "I never answer reviews", tools: [["review-replies", "Review Replies"]], does: "Writes review responses in your voice" },
  { says: "New clients need paperwork", tools: [["client-onboarding-docs", "Client Onboarding Docs"]], does: "Welcome pack and intake form they fill in online" },
  { says: "Nobody updates the CRM", tools: [["crm-data-entry", "CRM Data Entry"]], does: "Turns an email or call note into a CRM record you check and save" },
  { says: "I don't know how the week went", tools: [["weekly-ops-report", "Weekly Ops Report"]], does: "Monday 8am email with last week's numbers" },
];

export const toolHref = (slug) => `/faq#tool-${slug}`;
