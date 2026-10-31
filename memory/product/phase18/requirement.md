# Phase 18: Admin KPI dashboard
Version: phase-18

Goal: the owner opens Admin → KPIs and sees, at a glance, how the business and the platform are running: growth, sales, tool usage and operational health, with trends.

## Functional requirements
- REQ-800 [always] Admin shall have a "KPIs" page with a period picker (Last 7 days, Last 30 days, Last 90 days, This month, All time); default Last 30 days.
- REQ-801 [always] Every number shall show the change against the previous equal period (e.g. "+12% vs previous 30 days"), and key ones a small trend chart by day or week.
- REQ-802 [always] Growth section: site visits (interpreted: first-party, cookie-less count of public page loads, bots filtered, no personal data), new leads by source, audits started, audits completed, audit completion rate, Try it demo runs, sign-ups, email-verified sign-ups, booked calls.
- REQ-803 [always] Funnel section: visits → leads → sign-ups → trials started → paid clients, with conversion % between each step for the period.
- REQ-804 [always] Sales section: new paying clients, trial-to-paid conversion %, revenue collected, MRR (same rules as the Sales strip), average monthly revenue per paying client, cancellations, churn % of MRR, refunds, failed payments.
- REQ-805 [always] Tools section: a table of all 11 tools with clients on trial, paying, free access, and actions in the period (e.g. chats, drafts, review replies, follow-up emails sent, quotes sent, onboarding packs sent, invoices chased, reminders sent, CRM records, reports sent, support messages triaged), plus trial cap hits.
- REQ-806 [always] Operations health section: emails sent, failed sends, bounces, inbound mail processed by route (support, leads, drafts, reviews, unmatched), last inbox check time and status, checkout failures, AI generation failures, follow-up queue backlog, support messages awaiting reply.
- REQ-807 [unwanted] If a health number crosses a threshold (any failed checkout, inbox not checked in 15 minutes, failed sends over 5% of sends, unmatched mail over 0), then the card shall turn vermilion with a one-line explanation and a link to where to fix it (interpreted).
- REQ-808 [always] All KPIs shall be computed server-side from stored records; production counts live data only, preview counts test data and says "Preview data".
- REQ-809 [always] Numbers shall exclude the owner/admin and team accounts and disabled test accounts (interpreted).
- REQ-810 [always] The page shall be admin-only (401/403 otherwise) and load in under 2 seconds with cached aggregates refreshed at most every 5 minutes, showing "Updated {time}" (interpreted).
- REQ-811 [always] The admin shall be able to export the current period's KPIs to CSV.
- REQ-812 [always] Every KPI shall have a short plain-English "what this means" tooltip.
- REQ-813 [always] Privacy Policy: confirm the cookie-less visit count is covered by existing request-log wording; flag to orchestrator if not, rather than editing.

## Quality
- Correctness: KPI totals match the underlying records exactly in seeded tests (Must 0 mismatches).
- Layout: no sideways scroll at 390px; editorial style; no em/en dashes.

# Journeys
- JRN-260: Admin opens KPIs. expected: Growth, Funnel, Sales, Tools, Operations health sections with Last 30 days selected and "Updated {time}".
- JRN-261: Switch to Last 7 days. expected: all numbers and comparisons recompute for 7 days.
- JRN-262: Seeded data (leads by source, audits, sign-ups, trials, paid, refund, cancellation). expected: every number matches the seed exactly.
- JRN-263: Funnel. expected: conversion % between each step correct, no divide-by-zero (shows "n/a").
- JRN-264: Tools table. expected: 11 rows with trial/paying/free counts and period action counts.
- JRN-265: Seeded failed checkout and stale inbox check. expected: those cards turn vermilion with an explanation and a fix link.
- JRN-266: Export CSV. expected: matches on-screen numbers.
- JRN-267: Client user or signed-out calls KPI API. expected: 403 / 401.
- JRN-268: KPIs at 390px. expected: readable, no sideways scroll.
