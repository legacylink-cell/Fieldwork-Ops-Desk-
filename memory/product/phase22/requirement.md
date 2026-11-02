# Phase 22: Real-price ROI payback and full-site review
Version: phase-22

## ROI calculator
- REQ-1200 [always] The formula shown shall read "payback = setup ÷ (monthly savings − monthly fee)"; no "plan" wording anywhere in the calculator, results, share sentence or audit report math notes.
- REQ-1201 [always] The calculator shall let the visitor pick one or more Fieldwork tools (default: none picked, showing "Pick the tools you'd use to see payback").
- REQ-1202 [always] Payback shall use the picked tools' real setup fees and monthly prices from the stored pricing (same source as /pricing), applying the multi-tool discount to monthly fees when the threshold is met.
- REQ-1203 [always] Results shall show: total setup, total monthly fee (with discount if applied), monthly savings, and payback in months; if monthly savings are not more than the monthly fee, show "At these numbers, the tools would cost more than they save." instead of a payback number.
- REQ-1204 [always] Remove the "$4,500 plus $149/mo" example cost everywhere (calculator, ROI page, FAQ, audit math note, sample report if present).
- REQ-1205 [always] Picked tools shall be kept in the share link and carried into the audit link (as an optional interest list, not as answers).
- REQ-1206 [always] Hours and dollars formulas and slider ranges are unchanged; restore links from before this change keep working.

## Full-site review
- REQ-1210 [always] Every public page, portal page and admin page shall be reviewed for: broken links and buttons, 404s, console errors, failed API calls, stale wording (plans, old prices, Calendly, Google sign-in, removed services, Zoho/QuickBooks/Xero/two-way sync claims), British spellings, em/en dashes, "Emergent", placeholder or lorem text, inconsistent prices or discount numbers, inconsistent reply-time or trial wording, wrong CTA text (must be exactly "Book a 20-minute discovery call"), missing alt text, and layout issues at 390px and 1440px.
- REQ-1211 [always] Every email template and PDF (quote, invoice, onboarding, reports) shall be checked for the same wording rules.
- REQ-1212 [always] The builder shall report a table of every issue found: page, issue, fix.
- REQ-1213 [always] Prod data impact: none (copy and UI only).

# Journeys
- JRN-300: Open /roi-calculator, pick Quote Generator and Invoice Chaser. expected: setup and monthly match /pricing; payback computed from them.
- JRN-301: Pick 3 tools. expected: monthly fee shows the discount line.
- JRN-302: Pick no tools. expected: "Pick the tools you'd use to see payback".
- JRN-303: Set savings below the fee. expected: the "would cost more than they save" message.
- JRN-304: Copy link, open in a new tab. expected: same sliders and picked tools restored.
- JRN-305: Old share link without tools. expected: loads, no error.
- JRN-306: Full crawl of public pages. expected: no broken links, no console errors, no stale wording.
