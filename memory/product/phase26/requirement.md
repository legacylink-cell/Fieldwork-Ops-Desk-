# Phase 26: Appointment Reminders worth paying for
Version: phase-26

## A. Make the automation obvious
- REQ-1500 [always] The Appointments page shall show a status bar at the top: "Reminders on: {n} upcoming, next one {weekday} {time}" (client timezone), or "Reminders off" / "No calendar connected" with the next action.
- REQ-1501 [always] Appointments with no customer email shall show a "Needs customer email" badge; the status bar shows "{n} need a customer email" linking to a filter of those rows.
- REQ-1502 [always] A tip shall explain: "Add your customer as a guest on the calendar event (or put their email in the description) and reminders go out on their own."
- REQ-1503 [always] Each appointment row shall show its reminder plan (e.g. "Reminder Mon 9:00 AM, then Tue 7:00 AM") or why none will go out.

## B. Booking tools
- REQ-1510 [always] Cal.com: each client gets a private webhook URL and signing secret shown on the Appointments page with steps (Cal.com Settings, Developer, Webhooks, events Booking Created, Rescheduled, Cancelled).
- REQ-1511 [event] When Cal.com sends Booking Created, the system shall create an appointment with the attendee name, email, start time and title and schedule reminders automatically; Rescheduled moves it; Cancelled cancels it and stops reminders. Signature verified; duplicates ignored by booking id.
- REQ-1512 [always] Calendly: same, via the client's Calendly webhook. Calendly only offers webhooks on its paid plans, so the page shall say so plainly and explain that free Calendly bookings still come in through the client's connected calendar (interpreted).
- REQ-1513 [unwanted] If a booking also appears in the connected calendar feed, then it shall not create a second appointment or duplicate reminders (match by start time plus customer email, or booking uid).
- REQ-1514 [always] Booking-tool appointments follow the client's reminder settings and the existing pause-on-reply and bounce rules; the client confirmed automatic reminders when they connected the booking tool (one-time confirmation like the calendar link).

## C. Connect Google Calendar (sign-in button)
- REQ-1520 [always] A "Connect Google Calendar" button shall let a client sign in with Google and pick which calendar(s) to read, using read-only calendar access only.
- REQ-1521 [always] Built against Fieldwork's own Google Cloud OAuth app (owner's account), with credentials stored as secrets; until Google approves the app, the button works only for test users added in Google Cloud and shows Google's "unverified app" notice; the button is hidden unless the credentials are configured (interpreted).
- REQ-1522 [always] Synced events use the same rules as the link sync (customer email from guests, then description; all-day and declined skipped), every 15 minutes or via Google push notifications if simple.
- REQ-1523 [always] Clients can disconnect at any time; tokens are stored encrypted and deleted on disconnect; the Privacy Policy is checked for Google API data use wording (flag, don't edit).
- REQ-1524 [always] A setup guide for the owner at /app/memory/google_calendar_setup.md: create the Google Cloud project, consent screen, scopes, redirect URL, test users, verification checklist (domain, privacy policy link, homepage, demo video).
- REQ-1525 [always] Link pasting keeps working.

## Shared
- REQ-1530 [always] FAQ answers for Appointment Reminders and "How do Appointment Reminders see my calendar?" updated, and "What we don't do" updated so "Do you connect to my calendar account?" is true at every stage (e.g. "Google sign-in is coming; today you paste a private calendar link").
- REQ-1531 [always] Prod data impact additive only; American English; no em/en dashes; 390px.

# Journeys
- JRN-330: Appointments page with 3 upcoming, 1 without email. expected: status bar counts, badge, filter, tip.
- JRN-331: Cal.com Booking Created webhook (signed sample). expected: appointment created and reminders scheduled; Rescheduled moves; Cancelled stops.
- JRN-332: Bad signature. expected: rejected, nothing created.
- JRN-333: Same booking via webhook and calendar feed. expected: one appointment only.
- JRN-334: Calendly webhook sample. expected: same as Cal.com.
- JRN-335: Google button with no credentials configured. expected: hidden; link pasting shown.
- JRN-336: Google OAuth flow with mocked Google. expected: calendar picked, events synced, disconnect removes tokens.
