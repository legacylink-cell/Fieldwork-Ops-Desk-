# Phase 9: Appointment Reminders, CRM Data Entry, Weekly Ops Report
Version: phase-9
Goal: Ship three more standalone tools on the Phase 8 foundation (per-tool entitlements, trial caps, business profile, brand voice, model choice, mailer + persistent scheduler, test timing override, object storage). Each flips built=true only when complete and joins running trials. See ../overview.md and /app/memory/phase8_handoff.md.

## Catalog
| slug | setup | monthly | paid limit | trial cap |
|---|---|---|---|---|
| appointment-reminders | 900 | 49 | 1,000 reminder emails/mo | 10 reminder emails (interpreted) |
| crm-data-entry | 1800 | 89 | 1,000 records/mo | 10 records (interpreted) |
| weekly-ops-report | 1100 | 49 | 1 report/week + 3 extra recipients | 2 reports (interpreted) |

## Functional requirements
### Shared
- REQ-193 [always] The business profile shall include a timezone (IANA, default America/Chicago) used by all three tools (interpreted).
- REQ-194 [always] Each tool card and page copy shall describe exactly what is built.
### Appointment Reminders
- REQ-195 [event] When the client pastes a private calendar link (ICS/iCal URL from Google, Outlook or Apple), the system shall validate it, show "Connected, N upcoming appointments found" and sync it every 15 minutes.
- REQ-196 [unwanted] If the link is not a readable ICS feed, then the system shall show "That link isn't a calendar feed. Use your calendar's private iCal address." with a help panel on where to find it in Google and Outlook.
- REQ-197 [always] The client shall also be able to add appointments manually (customer name, email, start, duration, location/notes) and import them by CSV.
- REQ-198 [always] For calendar events, the customer email shall be taken from the event attendees (excluding the client's own email) or the first email in the description; events without one are listed as "No customer email" with an inline field to add it.
- REQ-199 [always] Sync shall skip all-day and declined events, and optionally include only events whose title contains a keyword set by the client.
- REQ-200 [event] When a synced event changes time, the system shall reschedule its pending reminders; when it disappears or is cancelled, the system shall set it Cancelled and stop its reminders.
- REQ-201 [always] The default schedule shall be 24 hours and 2 hours before the start, editable to 1 to 3 reminders at chosen offsets.
- REQ-202 [event] When a reminder is due, the system shall email the customer the date and time in the client's timezone, the location, a "Confirm" link and a "Need to reschedule?" link (to the client's booking link if set, otherwise a mailto to the client).
- REQ-203 [event] When the customer clicks Confirm, the system shall set status Confirmed and show "Thanks, you're confirmed. See you then."
- REQ-204 [event] When the customer clicks "Need to reschedule?", the system shall set status "Reschedule requested" and notify the client.
- REQ-205 [unwanted] If an appointment's start is under the first offset away when it's added, then the system shall send only the remaining due reminders and never send for past appointments.
- REQ-206 [always] The upcoming list shall show each appointment with customer, time, status (Scheduled, Reminded, Confirmed, Reschedule requested, Cancelled) and reminder history.
- REQ-207 [always] The reminder email text shall be written in the brand voice (editable, "Write my reminder" button), with placeholders {customer_name}, {date}, {time}, {location}, {business}.
### CRM Data Entry
- REQ-208 [event] When the client pastes an email, notes or a call summary and clicks "Extract", the system shall return editable fields: contact first/last name, email, phone, job title; company name, website; deal name, value, suggested stage; next step and due date; a short notes summary.
- REQ-209 [always] Fields not stated in the text shall be left blank and never invented.
- REQ-210 [event] When the client saves, the system shall store the record in the built-in contact list, matching an existing contact by email and offering "Update existing" or "Save as new".
- REQ-211 [always] The built-in list shall support search, filters (has deal, next step due), editing, deleting and CSV export.
- REQ-212 [event] When the client connects HubSpot (private app access token) or Pipedrive (API token + company domain) and clicks "Test connection", the system shall show "Connected to {account}" or the exact error.
- REQ-213 [always] Connection tokens shall be stored encrypted and never returned to the browser in full.
- REQ-214 [event] When a record is saved with a CRM connected and auto-sync on (or "Send to CRM" is clicked), the system shall create or update the contact by email, the company with an association, the deal if present, and the next step as a task (HubSpot) or activity (Pipedrive).
- REQ-215 [always] Each record shall show sync status: Synced (with a link to the CRM record), Failed (reason, Retry button) or Not connected.
### Weekly Ops Report
- REQ-216 [event] When it is Monday 08:00 in the client's timezone, the system shall email the weekly report for the previous Monday-Sunday to the client and up to 3 extra recipients.
- REQ-217 [always] The report shall include only active tools' metrics: chats and chatbot leads; follow-up emails sent and leads stopped/replied; quotes sent, accepted and accepted value; invoices chased, marked paid (amount) and overdue total; onboarding packs sent and completed; appointment reminders sent and confirmed; CRM records added; drafts and review replies written.
- REQ-218 [always] Each metric shall show the week-over-week change.
- REQ-219 [always] The report shall show estimated hours saved computed from fixed per-action minutes (chat 4, draft 5, review reply 5, follow-up email 3, quote 20, invoice reminder 3, onboarding pack 30, appointment reminder 3, CRM record 6), labeled "estimate" (interpreted).
- REQ-220 [always] All numbers shall be computed by the backend; the model writes only a 3-5 sentence summary and up to 3 "Worth a look" notes based on those numbers.
- REQ-221 [event] When the client uploads a metrics CSV (metric,value) or sets a published CSV link (e.g. a Google Sheet "publish to web" CSV), the system shall include "Your numbers" with week-over-week change.
- REQ-222 [unwanted] If the CSV link can't be read on report day, then the report shall still send with the note "We couldn't read your numbers this week."
- REQ-223 [always] The portal shall show a report archive with a web view of each report, a "Send preview now" button and recipient settings.
- REQ-224 [unwanted] If an extra recipient email is invalid, then the system shall show "Enter a valid email address."
- REQ-225 [always] Customer-facing and report emails shall use the client's branding (logo, color, business name as the sender name) and no em dashes or AI self-references.
- REQ-226 [unwanted] If a client opens another client's appointments, records, connections or reports by ID, then the system shall return 404.

## Quality requirements
Q-39 Tag: Reminders.Timing (trust)
     Scale: reminders sent more than 2 minutes off schedule (test timing) or for past/cancelled appointments
     Meter: tester
     Must: 0  Plan: 0
Q-40 Tag: Reminders.TimezoneCorrectness (trust)
     Scale: emails showing the wrong local time
     Meter: tester, 2 timezones
     Must: 0  Plan: 0
Q-41 Tag: CRM.NoInvention (trust)
     Scale: extracted fields containing values not in the input text
     Meter: tester, 6 samples
     Must: 0  Plan: 0
Q-42 Tag: CRM.SyncReliability
     Scale: % of saved records synced when the connection is valid
     Meter: tester with a HubSpot/Pipedrive sandbox if available, else a mocked-transport unit test plus a human check (interpreted)
     Must: 95  Plan: 100
Q-43 Tag: Report.MathCorrectness (trust)
     Scale: report metrics differing from the underlying data
     Meter: tester, seeded week
     Must: 0  Plan: 0
Q-44 Tag: Isolation (exposure)
     Scale: cross-client records readable
     Meter: tester
     Must: 0  Plan: 0
