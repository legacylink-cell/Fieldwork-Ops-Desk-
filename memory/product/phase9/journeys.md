# Phase 9 journeys

- JRN-129: Open /automations and Pricing.
  expected: Each Phase 9 tool appears only once it's built, with accurate copy and its price (Appointment Reminders $900+$49, CRM Data Entry $1,800+$89, Weekly Ops Report $1,100+$49).
- JRN-130: Set the business timezone to America/New_York.
  expected: Saved. Used in the reminder and report times.
- JRN-131: Paste a valid public test ICS URL (the builder hosts a test feed) in Appointment Reminders.
  expected: "Connected, N upcoming appointments found". The events are listed with customer emails taken from attendees. Events with no email show "No customer email" with an add field.
- JRN-132: Paste a non-calendar URL.
  expected: "That link isn't a calendar feed. Use your calendar's private iCal address." and the help panel.
- JRN-133: Add a manual appointment 3 hours ahead with the default schedule, with test timing on.
  expected: The 24h reminder is skipped (in the past). The 2h reminder sends on schedule with the correct New York time and the Confirm/Reschedule links.
- JRN-134: Click Confirm in the reminder.
  expected: "Thanks, you're confirmed. See you then." The status becomes Confirmed.
- JRN-135: Click "Need to reschedule?".
  expected: The status becomes "Reschedule requested". The client is notified. The link goes to the booking link if set.
- JRN-136: Change an event's time in the test feed, then remove another one, then resync.
  expected: The changed one has its reminders rescheduled. The removed one becomes Cancelled and no reminders are sent.
- JRN-137: Paste "Hi, this is Dana Ortiz, ops manager at Brightwater Cafe (brightwatercafe.com). We'd like a quote for monthly bookkeeping, budget around $800 a month. Can you call me Thursday? 555-0142, dana@brightwatercafe.com" and click Extract.
  expected: The fields are filled from the text (name, title, company, website, phone, email, deal ~$800/mo, next step "Call Thursday" with a date). Nothing invented (e.g. no last-name guesses for missing data).
- JRN-138: Extract from text missing phone and value.
  expected: Those fields stay blank.
- JRN-139: Save a record, then save another with the same email.
  expected: The second offers "Update existing" or "Save as new".
- JRN-140: Search, filter and export the CSV.
  expected: The list filters correctly. The CSV contains the saved records.
- JRN-141: Connect HubSpot with an invalid token and Test connection.
  expected: The exact error is shown. The token is never shown in full after saving.
- JRN-142: With a valid CRM token (human check, or a sandbox if available), save a record.
  expected: Synced with a link. The contact, company, deal and task exist in the CRM.
- JRN-143: Open Weekly Ops Report and click "Send preview now" for a seeded week.
  expected: A branded email/web view shows only the active tools' metrics with week-over-week change, hours saved labeled "estimate", a short summary and up to 3 notes. The numbers match the data.
- JRN-144: Upload a metrics CSV, then set an unreadable CSV link.
  expected: "Your numbers" with week-over-week change. With the bad link, the report still sends with "We couldn't read your numbers this week."
- JRN-145: Add an invalid extra recipient.
  expected: "Enter a valid email address."
- JRN-146: Trial user uses 10 reminder emails / 10 CRM records / 2 reports.
  expected: The next one is refused with the trial-cap message.
- JRN-147: As client A, fetch client B's appointments/records/connections/reports.
  expected: 404.
- JRN-148: View all three tools at 390px.
  expected: No overflow. Forms are usable.
