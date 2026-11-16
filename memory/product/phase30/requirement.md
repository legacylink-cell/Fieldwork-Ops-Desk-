# Phase 30: Support Triage, guided replies and inbox actions

Phase version: phase-30

## Goal
Clients can tell Support Triage what to say in each reply, answer its "To confirm" points without editing raw text, and save rules it always follows for each email type. From the inbox list they can close or delete messages, one at a time or several at once, without opening them. Automated mail (reports, marketing, Fieldwork's own digests) closes itself under "No reply needed".

See `/app/memory/product/overview.md` (Support Triage, Brand voice, data-safety rules). American English, no em or en dashes in any copy or AI output.

## Functional requirements

Guided reply (message detail page)
- REQ-1900 [always] The system shall show a "What do you want to say?" text box on every open message's detail page.
- REQ-1901 [event] When the client enters notes and clicks "Rewrite reply", the system shall replace the draft with a new draft that carries the client's notes, in the client's Brand voice.
- REQ-1902 [unwanted] If "Rewrite reply" is clicked with an empty notes box, then the system shall show "Tell us what you want to say first." and keep the current draft.
- REQ-1903 [unwanted] If the rewrite fails or times out, then the system shall show "Could not rewrite the reply. Your draft is unchanged. Try again." and keep the current draft.
- REQ-1904 [always] The system shall list every "To confirm" point of the current draft as its own labeled answer box above the draft.
- REQ-1905 [event] When the client fills answer boxes and clicks "Fill in answers", the system shall produce a draft with each answered point written into the reply as natural sentences.
- REQ-1906 [state] While any "To confirm" point is still unanswered, the system shall show the count "N points still to confirm" next to Send reply.
- REQ-1907 [unwanted] If the client clicks "Send reply" while "To confirm" points remain, then the system shall ask "This reply still has N points to confirm. Send anyway?" before sending.
- REQ-1908 [always] The system shall show the hint "You can also type directly in the draft." above the draft box.
- REQ-1909 [always] The system shall keep the draft box directly editable.
- REQ-1910 [event] When the client edits, rewrites or fills a draft, the system shall save that draft on the message so it is still there after leaving and reopening the message (interpreted).

Saved reply rules
- REQ-1911 [always] The system shall provide a "Reply rules" settings area in Support Triage with one rule box per email category (Question, Complaint, Billing, Bug, Sales, Other, and any other category the tool already uses).
- REQ-1912 [event] When the client saves a rule for a category, the system shall apply that rule to every new draft for messages in that category.
- REQ-1913 [event] When the client saves a rule, the system shall show "Rule saved".
- REQ-1914 [unwanted] If saving a rule fails, then the system shall show "Could not save the rule. Try again." and keep the typed text.
- REQ-1915 [event] When the client clicks "Redraft with my rules" on an existing message, the system shall regenerate its draft using the current rule for its category (interpreted).
- REQ-1916 [always] The system shall show on the detail page which saved rule (if any) was used for the draft, with a link to edit it.
- REQ-1917 [always] The system shall limit each rule to 1,000 characters with a visible counter.

Inbox list actions
- REQ-1918 [always] The system shall show a checkbox on every inbox row.
- REQ-1919 [always] The system shall show a "Select all" checkbox that selects every row currently shown by the filters.
- REQ-1920 [state] While one or more rows are selected, the system shall show a bar reading "N selected" with "Close" and "Delete" buttons.
- REQ-1921 [always] The system shall show a Close button and a Delete button on every row, usable without opening the message.
- REQ-1922 [event] When the client closes one or more messages, the system shall set them to Done and show "N closed" with an Undo option for 10 seconds.
- REQ-1923 [event] When the client deletes one or more messages, the system shall ask "Move N messages to trash? You can restore them for 30 days." before acting.
- REQ-1924 [event] When the client confirms delete, the system shall move the messages to a 30-day trash and remove them from the inbox list.
- REQ-1925 [always] The system shall provide a "Trash" view listing deleted messages with their deletion date and a Restore button.
- REQ-1926 [event] When the client clicks Restore, the system shall return the message to the inbox with its previous status.
- REQ-1927 [always] The system shall permanently purge trashed messages only after 30 days.
- REQ-1928 [unwanted] If a close or delete request fails, then the system shall show "Could not update N messages. Try again." and leave those rows unchanged.
- REQ-1929 [always] The system shall show a Reopen action on Done messages.
- REQ-1930 [always] The system shall only let a client close, delete or restore their own messages.

No reply needed
- REQ-1931 [event] When a new message is automated (DMARC or delivery reports, newsletters or marketing, no-reply senders, Fieldwork's own digests such as Renewal desk), the system shall file it as status "No reply needed" without drafting a reply.
- REQ-1932 [always] The system shall offer a "No reply needed" option in the Status filter.
- REQ-1933 [always] The system shall hide "No reply needed" messages from the default inbox view (interpreted).
- REQ-1934 [event] When the client clicks "Needs a reply" on a "No reply needed" message, the system shall reopen it as Open and create a draft.
- REQ-1935 [unwanted] If a message from a real person is ambiguous, then the system shall keep it Open (interpreted).
- REQ-1936 [event] When this phase ships, the system shall offer the client a one-time "Tidy up: close N automated messages" action for existing automated messages instead of changing them silently (interpreted).

## Quality requirements

```
Q-1900  Tag: AI.Fidelity
        Scale: % of rewritten drafts that include every point in the client's notes and contain no invented facts
        Meter: tester, 10 rewrites with varied notes
        Must: 90%
        Plan: 100%
Q-1901  Tag: AI.Rules
        Scale: % of new drafts in a category with a saved rule that follow that rule
        Meter: tester, 5 drafts per 2 categories
        Must: 90%
        Plan: 100%
Q-1902  Tag: Data.Safety
        Scale: messages permanently lost by delete before 30 days, or any existing message changed by deployment without client action
        Meter: tester + code review
        Must: 0
        Plan: 0
Q-1903  Tag: Classification.Accuracy
        Scale: % of real-person messages wrongly filed as No reply needed
        Meter: tester, 10 human + 10 automated samples
        Must: <= 5%
        Plan: 0%
Q-1904  Tag: Speed.Rewrite
        Scale: seconds from Rewrite click to new draft shown
        Meter: tester, 5 trials
        Must: 20
        Plan: 8
Q-1905  Tag: Access.Isolation
        Scale: cross-client close/delete/restore attempts that succeed
        Meter: tester via API
        Must: 0
        Plan: 0
Q-1906  Tag: UX.Mobile
        Scale: list and detail actions usable at 390px without horizontal scroll
        Meter: tester screenshot at 390px
        Must: pass
        Plan: pass
Q-1907  Tag: Copy.Style
        Scale: em/en dashes or British spellings in new UI copy and AI drafts
        Meter: tester scan
        Must: 0
        Plan: 0
```
