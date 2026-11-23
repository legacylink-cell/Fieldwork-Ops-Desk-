# Phase 32 journeys: Support Triage New email

- id: JRN-400
  steps: In Support Triage click "New email", type notes "Let customers know we are closed Thanksgiving Day and reopen Friday at 9 AM", click "Draft with AI".
  expected: A subject and body appear, the body greets with {first_name}, mentions Thanksgiving closure and Friday 9 AM reopening, uses the client's sign-off, no em or en dashes. The body is editable.

- id: JRN-401
  steps: Click "Draft with AI" with empty notes.
  expected: "Tell us what the email should say first." and nothing changes.

- id: JRN-402
  steps: Add Brian (brian@...) and Sam (sam@...) manually with first names, open Preview, switch between them.
  expected: Preview shows the portal's company name as From, and the greeting reads "Brian" for Brian and "Sam" for Sam.

- id: JRN-403
  steps: Click "Send me a test".
  expected: "Test sent to <client email>". Captured test has subject "[Test] ..." and goes only to the client. Allowance unchanged.

- id: JRN-404
  steps: Click Send, confirm "Send this email to 2 people?".
  expected: Two separate emails captured, each To only one person, personalized names, From name = company name, Reply-To support+<tag>@, unsubscribe link present, one BCC copy to the client. "Sent to 2 of 2 people" shows. Allowance drops by 2. Two Support Triage conversations show Sent.

- id: JRN-405
  steps: Add a recipient with no first name and send.
  expected: Their copy greets with "Hi there" and contains no "{" or "}".

- id: JRN-406
  steps: Click "Add from CRM" as a client with CRM Data Entry, search, select 3 contacts.
  expected: They are added with names filled from the CRM; HubSpot/Pipedrive-synced contacts appear in the list.

- id: JRN-407
  steps: Open New email as a client without CRM Data Entry.
  expected: "Add from CRM" disabled with "Turn on CRM Data Entry to pick from your contacts."

- id: JRN-408
  steps: Add "not-an-email", add the same address twice, try adding a 51st recipient.
  expected: "Not a valid email" on the bad one and it is excluded; "1 duplicates removed" (or singular); "Up to 50 recipients per email."

- id: JRN-409
  steps: A recipient clicks unsubscribe from a multi-recipient email; client then starts another multi-recipient email including them.
  expected: Confirmation page with no provider branding; they show "Unsubscribed" and are excluded; another client's sends to that address are unaffected.

- id: JRN-410
  steps: With 1 email left this month, try sending to 3 people.
  expected: Send blocked: "You have 1 emails left this month. Remove some recipients or upgrade." (singular wording acceptable). Nothing sent.

- id: JRN-411
  steps: Recipient answers the sent email.
  expected: Answer joins that recipient's conversation with "New reply" and a draft, plus a copy to the client, as in Phase 31.

- id: JRN-412
  steps: Start an email, leave the screen, come back.
  expected: It is listed under Drafts and reopens with content intact. (interpreted)

- id: JRN-413
  steps: Double-click Send or retry the same send request.
  expected: Each recipient receives exactly one copy.

- id: JRN-414
  steps: As client A, try via API to list client B's CRM contacts or send as client B.
  expected: Refused (403 or 404).

- id: JRN-415
  steps: Compose, add recipients, preview and send at 390px.
  expected: All usable, no horizontal scroll.
