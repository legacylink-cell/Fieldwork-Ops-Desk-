# Phase 16: One admin Leads view, no lost leads
Version: phase-16

Goal: every person who shows interest in Fieldwork appears in Admin → Leads, whatever way they came in, so no lead is lost. Today trial sign-ups (e.g. design@mozeid.com) appear only as clients, not leads.

## Functional requirements
- REQ-600 [always] Admin → Leads shall list one row per person (deduped by email, case-insensitive) combining every touchpoint, newest activity first.
- REQ-601 [always] Sources captured shall include: "Sign-up" (any account created, verified or not), "Audit" (completed), "Audit started" (website scan or questionnaire begun where an email was given or the URL was entered), "Try it demo" (public chatbot demo run), "Contact form", "Booked call" (Cal.com booking, if the webhook is set up), "Calculator share" (Email it from the ROI calculator is client-side mailto, so NOT capturable; do not fake it).
- REQ-602 [event] When a visitor starts the audit, the system shall save the attempt immediately (website URL, answers so far, model, time) before the report is generated, so a failed or abandoned audit is never lost.
- REQ-603 [event] When a visitor runs the public "Try it" chatbot demo, the system shall save the attempt (website URL, time, IP-derived rough location if already available, no new tracking).
- REQ-604 [state] While an attempt has no email, the system shall show it in an "Anonymous attempts" tab with the website URL, so the admin can still see interest (interpreted).
- REQ-605 [event] When a person later gives an email (sign-up, audit email capture, contact), the system shall link earlier anonymous attempts from the same browser to that lead (first-party browser id cookie/localStorage only) (interpreted).
- REQ-606 [always] Existing records (users, audits, contact leads, demo runs) shall be backfilled into the view so nothing already captured is missing, including design@mozeid.com.
- REQ-607 [always] Each lead row shall show name, email, company, website, sources, first seen, last activity, account status (No account, Trial, Paying, Free access), and a timeline of touchpoints.
- REQ-608 [always] The admin shall be able to set a status (New, Contacted, Qualified, Won, Lost) and add notes per lead.
- REQ-609 [always] The admin shall be able to search, filter by source and status, and export the list to CSV.
- REQ-610 [optional] Where the admin adds the Cal.com webhook URL shown on the Leads page, the system shall store each booking as a "Booked call" touchpoint (signature verified if a secret is set) (interpreted).
- REQ-611 [unwanted] If saving a touchpoint fails, then the user-facing flow shall still continue and the error shall be logged.
- REQ-612 [always] Leads data shall be admin-only (403 for others) and the Production cleanup panel shall treat these as operational data.
- REQ-613 [always] Privacy Policy shall be checked to cover storing audit/demo attempts and website URLs; flag to orchestrator if wording needs a change rather than silently editing legal text.

# Journeys
- JRN-240: Open Admin → Leads. expected: design@mozeid.com is listed with source "Sign-up" and status Trial (or Free access).
- JRN-241: Visitor starts an audit with a URL and closes the tab before finishing. expected: an "Audit started" attempt appears with the URL.
- JRN-242: Visitor completes an audit and gives an email. expected: one lead with "Audit" plus the earlier "Audit started" in its timeline.
- JRN-243: Visitor runs the Try it demo anonymously. expected: appears under Anonymous attempts with the URL; after they sign up in the same browser, it moves to their lead timeline.
- JRN-244: Same email signs up and submits contact form. expected: one row, two sources, no duplicate.
- JRN-245: Set status Contacted and add a note. expected: saved and shown after reload.
- JRN-246: Filter by "Try it demo", search an email, export CSV. expected: filtered list; CSV matches visible rows.
- JRN-247: Client user calls the leads API. expected: 403.
- JRN-248: Leads page at 390px. expected: usable, no sideways scroll, no em/en dashes.
