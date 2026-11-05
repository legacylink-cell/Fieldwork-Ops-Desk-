# Phase 24: Invoice Chaser safety and control
Version: phase-24

## Functional requirements
- REQ-1400 [event] When a client saves a new invoice (or imports a CSV), the system shall show a confirmation before scheduling: "First reminder goes to {email} on {date and time in the client's timezone}" or "right away, because it's already overdue", listing the remaining steps, with "Start chasing" and "Save without chasing".
- REQ-1401 [always] "Save without chasing" stores the invoice as Paused; the client can resume later (same confirmation on resume).
- REQ-1402 [always] CSV import shall show the same summary for the batch (how many go out right away, how many later) before confirming.
- REQ-1403 [always] Reminder times shall use the client's timezone (default 10:00am local; adjustable in settings), not a fixed 15:00 UTC (interpreted).
- REQ-1404 [always] The settings page shall show a rendered preview of each reminder email exactly as the customer will see it (sample invoice filled in), and "Send me a test" for each step to the client's own email; test sends don't count toward caps.
- REQ-1405 [event] When the customer replies to any reminder, the system shall pause that invoice's chasing, show "Customer replied" with the reply text in the portal, and notify the client by email; the client can resume (interpreted: replies routed via a reply-to plus address on the existing inbound mailbox, then forwarded to the client's own email so they still get the reply).
- REQ-1406 [always] Every reminder email shall include an unsubscribe link; when used, chasing stops for that customer email across all of that client's invoices, the invoice shows "Customer unsubscribed", and the client is notified. Clients cannot re-enable reminders to an unsubscribed address.
- REQ-1407 [unwanted] If a reminder bounces, then chasing for that invoice shall pause with "Email bounced, check the address".
- REQ-1408 [always] A tool-wide "Pause all chasing" / "Resume all chasing" switch shall stop or resume every Open invoice; resume shows the same confirmation summary of what will go out right away.
- REQ-1409 [always] The FAQ Invoice Chaser answer shall be updated to describe the confirmation, preview, reply pause and unsubscribe.
- REQ-1410 [always] Prod data impact: additive only. Existing open invoices keep their schedules; reminder times already queued stay as they are unless the client edits settings or resumes; no existing reminder is sent early. State it.
- REQ-1411 [always] American English, no em/en dashes, 390px.

# Journeys
- JRN-320: Save an invoice due next month. expected: confirmation shows first reminder date/time in client's timezone; Start chasing schedules it.
- JRN-321: Save an overdue invoice. expected: confirmation says it goes right away; "Save without chasing" sends nothing and shows Paused.
- JRN-322: CSV import of 3 invoices (1 overdue). expected: summary says 1 right away, 2 later.
- JRN-323: Open settings. expected: each step previewed as the customer sees it; Send me a test arrives at the client's email.
- JRN-324: Customer replies to a reminder (injected). expected: invoice paused, "Customer replied" with text, client notified, reply forwarded.
- JRN-325: Customer clicks unsubscribe. expected: all chasing to that address stops, shown on invoices, client notified, cannot re-enable.
- JRN-326: Bounce injected. expected: invoice paused with the bounce message.
- JRN-327: Pause all, then Resume all. expected: nothing sends while paused; resume shows summary first.
