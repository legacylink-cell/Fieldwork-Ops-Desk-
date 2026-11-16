# Phase 31 journeys: sent copies, threads, delivery status

- id: JRN-387
  steps: Open an Open support message, send a reply.
  expected: The page shows a thread: original email, then the sent reply with a "Sent" badge, the recipient, the date and time sent, and "A copy was sent to <client email>". The list row shows "Sent".

- id: JRN-388
  steps: Inspect the outgoing email for that reply (SMTP capture or stub log).
  expected: BCC is the client's email, Reply-To is support+<tag>@fieldworkopsdesk.com, In-Reply-To matches the original's Message-ID, and the stored body equals the sent body.

- id: JRN-389
  steps: Simulate a sending failure, click Send reply.
  expected: The existing error shows, the message stays Open, no Sent entry appears.

- id: JRN-390
  steps: Open a message that was replied to before this phase.
  expected: Its old reply shows as "Sent (copy saved before thread view)" with the replied time. Status unchanged.

- id: JRN-391
  steps: Simulate a bounce email whose original Message-ID is a triage reply, run Check inbox.
  expected: The reply shows "Not delivered" with a plain reason, the message is Open again, the list row shows "Not delivered", and the client gets an email "Your reply to <customer> was not delivered" with a link.

- id: JRN-392
  steps: Simulate a customer answer to support+<tag>@ with In-Reply-To set to the sent reply's Message-ID, run Check inbox.
  expected: The answer appears in the same thread under the sent reply, the message is Open with a "New reply" marker, a new draft answers it, and the client receives a forwarded copy with the customer as Reply-To.

- id: JRN-393
  steps: Simulate a customer answer with only "Re: <original subject>" from the same sender (no threading headers).
  expected: It is attached to the same thread.

- id: JRN-394
  steps: Simulate an unrelated new email to support+<tag>@.
  expected: It is filed as a new message, not attached to any thread.

- id: JRN-395
  steps: Simulate an out-of-office answer to a sent reply.
  expected: It is added to the thread, the message is not reopened and no draft is made. (interpreted)

- id: JRN-396
  steps: Send a second reply from the reopened thread.
  expected: It shows as a second Sent entry. The email has In-Reply-To set to the customer's latest message.

- id: JRN-397
  steps: Run Check inbox twice on the same customer answer.
  expected: It appears once in the thread.

- id: JRN-398
  steps: As client A, request client B's message thread via API.
  expected: Refused (403 or 404).

- id: JRN-399
  steps: View a thread with 3 entries at 390px.
  expected: All entries readable, badges visible, Send reply usable, no horizontal scroll.
