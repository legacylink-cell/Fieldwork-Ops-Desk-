# Phase 11: Sale alerts, calculator to audit, share my savings
Version: phase-11

## Functional requirements
- REQ-250 [event] When a live Stripe checkout for a tool completes, the system shall email OWNER_ADMIN_EMAIL "New sale: {tool} for {company}" with the customer name, email, company, tools bought, amount charged, discount applied and a link to that client in admin.
- REQ-251 [event] When the very first live sale ever completes, the system shall use the subject "Your first Fieldwork sale: {tool} for {company}" (interpreted).
- REQ-252 [always] Sale alerts shall be sent once per checkout (idempotent on the Stripe session/invoice id), never for comped tools or test mode, and with "[TEST]" in the subject in preview (interpreted).
- REQ-253 [always] The calculator shall carry its five values in the URL (?team=6&rate=38&tasks=60&mins=8&pct=50) and restore them on load, clamped to the slider ranges.
- REQ-254 [always] Under the calculator there shall be a button "Get the full audit with these numbers" that opens /audit with team size and hourly cost prefilled, plus a visible note "We've filled in your team size and hourly cost from the calculator. Next, tell us which tasks make up your {tasks} tasks a week."
- REQ-255 [always] The audit shall never invent per-task volumes from the calculator totals; only directly matching fields are prefilled.
- REQ-256 [always] The calculator shall offer "Copy sentence", "Copy link" and "Email it" (mailto with subject "Our automation estimate" and a body of the live sentence plus the restore link), plus "Share" via the device share sheet where supported.
- REQ-257 [event] When copy succeeds, the system shall show "Copied" for 2 seconds.
- REQ-258 [always] No em dashes. Editorial style. Works at 390px. Accessibility stays at 100.

# Journeys
- JRN-165: In preview, complete a test checkout. expected: hello@ (OWNER_ADMIN_EMAIL) gets one "[TEST] New sale..." email with the right details. Re-delivering the webhook sends no duplicate. Comping a tool sends nothing.
- JRN-166: Move the sliders, click "Copy link", open it in a new tab. expected: The same five values and sentence are restored.
- JRN-167: Click "Get the full audit with these numbers". expected: The audit opens with team size and hourly cost filled in and the note shown. The per-task fields are empty.
- JRN-168: Click "Copy sentence" and "Email it". expected: "Copied" appears. The mailto opens with the subject and a body containing the sentence and the link.
- JRN-169: Open /roi-calculator?team=999&pct=-5. expected: Values are clamped to the slider limits with no crash.
