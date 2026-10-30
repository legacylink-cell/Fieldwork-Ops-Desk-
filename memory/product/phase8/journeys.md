# Phase 8 journeys
superseded: [JRN-23, JRN-24, JRN-25, JRN-34, JRN-35, JRN-36, JRN-45, JRN-53, JRN-56] (plans and "Request this" are replaced by standalone tools)

- JRN-91: Open /automations and Pricing logged out.
  expected: Only the 7 built tools appear (Website Chatbot, Email Reply Drafter, Review Replies, Lead Follow-up, Quote Generator, Client Onboarding Docs, Invoice Chaser), each with setup + monthly price and an accurate description. No Starter/Growth/Pro anywhere. The 15% rule is explained. The 5 unbuilt tools are not visible.
- JRN-92: As a new client, open Quote Generator in the portal.
  expected: Locked, showing "$2,200 setup + $99/month" and "Get started".
- JRN-93: Click Get started, pay with 4242.
  expected: Stripe Checkout shows the setup fee + first month together ($2,299). On return the tool is Active and unlocked.
- JRN-94: Cancel at checkout.
  expected: "Checkout cancelled, you haven't been charged." The tool stays locked.
- JRN-95: Buy a 2nd and then a 3rd tool.
  expected: After the 3rd, Billing shows 15% off on every monthly price (setup fees not discounted).
- JRN-96: Cancel one tool so 2 remain.
  expected: The cancelled tool stays active until period end. The discount is removed from the next cycle.
- JRN-97: Simulate a failed payment on one tool.
  expected: Only that tool locks, with "Payment issue, update your billing to keep this tool running."
- JRN-98: As admin, comp a tool to a client, then revoke it.
  expected: The tool is unlocked without payment, then locked again.
- JRN-99: Log in as Northside and Brightline.
  expected: Northside has Chatbot, Email Reply Drafter, Review Replies and Lead Follow-up active. Brightline has the Chatbot only (at its limit). Earlier chatbot/tools journeys still pass.
- JRN-100: Set the business profile with a PNG logo, then try a 10 MB file.
  expected: The logo shows crisp in previews. The large file is rejected with "Use a PNG, JPG, SVG or WebP under 5 MB."
- JRN-101: Add 4 rate card items. Draft a quote from "Replace kitchen tap and fix leaking pipe under sink, plus a new garden hose fitting".
  expected: Lines use only rate card items with quantities. Uncovered work appears as "Custom, set a price". Totals match lines + tax exactly.
- JRN-102: Try to send with an unpriced line.
  expected: "Set a price for every line before sending."
- JRN-103: Price it, send it to delivered+quote@resend.dev.
  expected: Status Sent, number Q-0001. The email links to a branded quote page (client logo/color) with a PDF download. Opening it sets status Viewed.
- JRN-104: On the quote page, type a full name and Accept.
  expected: Status Accepted with name and time recorded. The client gets an email and a portal notification.
- JRN-105: Decline a second quote with a reason. Open a third past its validity date.
  expected: Declined with the reason shown to the client. The expired one shows "This quote has expired. Contact {business} for an updated quote." with accept disabled.
- JRN-106: Download the quote PDF.
  expected: Clean branded layout: logo not stretched, lines/totals aligned, no em dashes.
- JRN-107: Generate an onboarding pack for "Monthly bookkeeping for small cafes".
  expected: Welcome letter, timeline, checklist, FAQs and contact block in the brand voice. Unknown facts are marked blanks, not invented. An editable intake form is proposed.
- JRN-108: Edit the intake form (add a required date field), save as a template, send it to delivered+onb@resend.dev.
  expected: Status Sent. The email links to a branded onboarding page with the pack, the form and a PDF.
- JRN-109: Submit the intake form with a required field empty, then complete it.
  expected: Inline errors first. Then status Completed, the answers visible in the portal and the client notified.
- JRN-110: Add an invoice manually (due in 3 days, pay link set), then import a CSV with 5 rows including 1 duplicate number and 1 bad email.
  expected: "Imported 3, skipped 2" with the reasons "Duplicate invoice number" and an invalid email.
- JRN-111: Click "Write my reminders".
  expected: 5 steps drafted with escalating tone, the placeholders present, no legal threats or invented fees.
- JRN-112: With minute-scale test timing (an admin test override), let reminders send.
  expected: Steps send in order via the mailer with placeholders filled and Reply-To set to the client's email.
- JRN-113: Click "I've already paid" in a reminder.
  expected: Status "Payment claimed", reminders paused, the client notified.
- JRN-114: Mark Paid / Disputed / Paused on others.
  expected: No further reminders for those invoices.
- JRN-115: Open the Invoice Chaser dashboard.
  expected: Outstanding, overdue, collected this month and aging buckets that match the invoice data.
- JRN-116: As client A, fetch client B's quote, invoice, template or submission by ID.
  expected: 404. Public links use random tokens and are noindex.
- JRN-117: View the new tools, the quote page and the onboarding page at 390px.
  expected: No overflow. Forms are usable. Branding is intact.
