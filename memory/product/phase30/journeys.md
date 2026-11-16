# Phase 30 journeys: Support Triage guided replies and inbox actions

- id: JRN-366
  steps: Open an open support message, type "Thanks, the sample is close. Send 50 more leads in the Dallas area and we will review by Friday." in "What do you want to say?", click "Rewrite reply".
  expected: The draft is replaced with a reply that mentions 50 more leads, Dallas and Friday, uses the client's sign-off, has no em or en dashes and invents no other commitments.

- id: JRN-367
  steps: Click "Rewrite reply" with an empty notes box.
  expected: "Tell us what you want to say first." shows and the draft is unchanged.

- id: JRN-368
  steps: Open a message whose draft has "[To confirm: ...]" points.
  expected: Each point appears as its own labeled answer box above the draft, the hint "You can also type directly in the draft." is shown, and "N points still to confirm" shows next to Send reply.

- id: JRN-369
  steps: Fill both answer boxes and click "Fill in answers".
  expected: The draft has no "[To confirm" text left, the answers are written in as normal sentences, and the "points still to confirm" count disappears.

- id: JRN-370
  steps: With one point unanswered, click "Send reply".
  expected: "This reply still has 1 points to confirm. Send anyway?" (or the singular "1 point") asks before anything sends. Cancel sends nothing.

- id: JRN-371
  steps: Rewrite a draft, leave the page, reopen the message.
  expected: The rewritten draft is still shown.

- id: JRN-372
  steps: Open Support Triage "Reply rules", type "Politely decline vendor pitches and say we are not taking new suppliers right now." for Sales (or the vendor category), click Save.
  expected: "Rule saved" shows and the rule stays after a reload. A counter shows characters used out of 1,000.

- id: JRN-373
  steps: Receive a new message in that category (forward a test email to the client's support address or use the test path), open it.
  expected: The draft follows the rule (polite decline) and the page names the rule used with a link to edit it.

- id: JRN-374
  steps: On an older message in that category, click "Redraft with my rules".
  expected: The draft is regenerated following the saved rule.

- id: JRN-375
  steps: In the inbox list, click Close on one row without opening it.
  expected: The row moves to Done, "1 closed" shows with Undo; clicking Undo within 10 seconds returns it to Open.

- id: JRN-376
  steps: Tick 3 rows, click Close in the "3 selected" bar.
  expected: All 3 become Done and "3 closed" shows.

- id: JRN-377
  steps: Tick 2 rows, click Delete, confirm.
  expected: The prompt reads "Move 2 messages to trash? You can restore them for 30 days.", after confirming both rows leave the inbox and appear in Trash with today's date.

- id: JRN-378
  steps: In Trash, click Restore on a message.
  expected: It returns to the inbox with the status it had before deletion and leaves Trash.

- id: JRN-379
  steps: Click Delete on a row, then Cancel in the prompt.
  expected: Nothing is deleted.

- id: JRN-380
  steps: Use "Select all" with the Status filter set to Open.
  expected: Only the rows currently shown are selected and the bar shows the matching count.

- id: JRN-381
  steps: As client A, try via API to close, delete or restore a message owned by client B.
  expected: Request is refused (403 or 404) and client B's message is unchanged.

- id: JRN-382
  steps: Receive a Google DMARC report, a marketing newsletter from a no-reply sender, and a Renewal desk digest.
  expected: Each is filed as "No reply needed" with no draft, is hidden from the default inbox view, and appears when Status is set to "No reply needed".

- id: JRN-383
  steps: Receive a short real-person email such as subject "norway" from a named sender with no body.
  expected: It stays Open and gets a draft.

- id: JRN-384
  steps: On a "No reply needed" message, click "Needs a reply".
  expected: It becomes Open and a draft appears.

- id: JRN-385
  steps: Open the inbox for a client that has existing automated messages from before this phase.
  expected: Those messages are unchanged until the client clicks "Tidy up: close N automated messages", which moves them to No reply needed. Nothing was changed by the deployment itself.

- id: JRN-386
  steps: View the inbox list and a message detail at 390px wide.
  expected: Checkboxes, row Close/Delete buttons, the selection bar, notes box, answer boxes and Send reply are all usable with no horizontal scroll.
