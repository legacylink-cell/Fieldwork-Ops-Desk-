# Phase 27: Portal Overview reflects enabled tools
Version: phase-27

Goal: the client portal Overview shows every tool the client can use (paid, trial or free access), what each is doing right now, and what to set up next, so it is accurate and demo-ready. Today it only shows legacy "automations", "projects" and admin-entered savings, so a client with all 11 tools on free access sees "No automations running yet".

## Functional requirements
- REQ-1600 [always] "Your tools" (replaces "Active automations") lists every tool the client has access to via paid, trial or free access, using the same access check the tools use, with a badge: Paid, Trial ({n} days left), Included.
- REQ-1601 [always] Each tool card shows its live state from real data: Set up / Needs setup (with the one next step, e.g. "Connect your calendar", "Add your website", "Write your sequence") / Running, and one or two live numbers (e.g. "8 reminders scheduled, next Tue 9:00 a.m.", "3 drafts this week", "2 invoices being chased", "Chatbot answered 14 chats this month").
- REQ-1602 [always] Each card links straight to the tool; a "Needs setup" card's button goes to the exact setup step.
- REQ-1603 [always] A top summary line: "{n} tools on, {m} running, {k} need setup" and any alerts (customer replied, needs customer email, Google needs reconnecting, unmatched over trial limit).
- REQ-1604 [always] "Monthly savings" shall show an estimate from real tool activity this month (each counted action times a stated minutes-per-action assumption, times the client's hourly cost if set), clearly labeled "Estimate based on this month's activity" with a "How we work this out" note; if there's no activity yet, a helpful empty state naming the first tool to set up. Admin-entered savings, if any, are shown as "Recorded by Fieldwork" (interpreted).
- REQ-1605 [always] "Projects" shows only when the client has done-for-you projects; otherwise hidden (interpreted).
- REQ-1606 [always] Tools the client doesn't have appear in a small "More tools" row linking to the menu, not as empty states.
- REQ-1607 [always] Numbers are computed server-side in one Overview endpoint, client-isolated, fast (<1s).
- REQ-1608 [always] Polished: editorial style, no empty dashed boxes for enabled tools, American English, no em/en dashes, 390px and 1440px clean.
- REQ-1609 [always] Prod data impact none (read-only view changes).

# Journeys
- JRN-340: Client with all 11 tools on free access, nothing set up. expected: 11 cards with Included badge and their next setup step; summary "11 tools on, 0 running, 11 need setup"; no "No automations running yet".
- JRN-341: Set up Appointment Reminders with 3 upcoming. expected: card says Running with "3 reminders scheduled, next ..."; summary updates.
- JRN-342: Trial client. expected: Trial badge with days left; only trial tools listed.
- JRN-343: Client with activity this month. expected: savings estimate with the method note.
- JRN-344: No projects. expected: Projects section hidden.
- JRN-345: Alerts present (customer replied, needs email). expected: shown in the summary with links.
