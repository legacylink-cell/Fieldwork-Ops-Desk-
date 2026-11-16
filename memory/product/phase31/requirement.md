# Phase 31: Support Triage sent copies, threads and delivery status

Phase version: phase-31

## Goal
After a client sends a reply from Support Triage they can see exactly what was sent and when, inside the portal, as a thread. They also get a hidden copy in their own inbox and are told if the reply bounced. When the customer answers, the answer comes back into the same thread in Support Triage with a new draft, and a copy still reaches the client's own inbox.

See `/app/memory/product/overview.md` and Phase 10 and Phase 30 docs. User is on the live site (production). American English, no em or en dashes.

Current facts (from code read): replies go out via Google Workspace SMTP from hello@fieldworkopsdesk.com with the client's business name as display name, To = original sender, Reply-To = client's own email, no CC or BCC, In-Reply-To/References set when the original has a Message-ID. Only `replied_at`, `reply_message_id`, `draft` are stored. Bounces are not linked back to triage messages.

## Functional requirements

Sent copy and thread
- REQ-1937 [event] When a reply is sent, the system shall store the exact sent subject, body, recipient, BCC address, Message-ID and sent time as a thread entry on the message.
- REQ-1938 [always] The system shall show each message as a thread: original email, then every sent reply and every customer answer in time order.
- REQ-1939 [always] The system shall show each sent reply with a "Sent" badge, the recipient and the sent date and time in the client's timezone.
- REQ-1940 [state] While a reply has been accepted by the mail server and no bounce has arrived, the system shall show "Sent" on it.
- REQ-1941 [always] The system shall show a "Sent" or "Not delivered" marker on the inbox list row of a message that has a reply.
- REQ-1942 [unwanted] If sending fails, then the system shall show the existing error, keep the message Open and add no Sent entry.
- REQ-1943 [event] When a message replied to before this phase is opened, the system shall show its stored draft as the sent reply labeled "Sent (copy saved before thread view)" with its replied time (interpreted).

Copy to client
- REQ-1944 [event] When a reply is sent, the system shall BCC the client's own email (profile email, else account email).
- REQ-1945 [always] The system shall show "A copy was sent to <client email>" on each sent reply.
- REQ-1946 [unwanted] If the client's email equals the recipient, then the system shall skip the BCC (no failure mode otherwise).

Bounces
- REQ-1947 [event] When a bounce for a triage reply's Message-ID arrives, the system shall mark that reply "Not delivered" with the bounce reason in plain words.
- REQ-1948 [event] When a triage reply bounces, the system shall set the message back to Open.
- REQ-1949 [event] When a triage reply bounces, the system shall email the client "Your reply to <customer> was not delivered" with the reason and a link to the message.
- REQ-1950 [unwanted] If a bounce cannot be matched to a reply, then the system shall keep the current behavior (logged as unmatched bounce).

Customer answers
- REQ-1951 [always] The system shall set Reply-To on triage replies to the client's support address support+<tag>@fieldworkopsdesk.com so customer answers return to Fieldwork.
- REQ-1952 [event] When a customer answer arrives that references a sent reply (In-Reply-To, References, or the support+<tag> address with a matching "Re:" subject from the same sender), the system shall add it to that message's thread.
- REQ-1953 [event] When a customer answer is added to a thread, the system shall set the message to Open with an "New reply" marker on its list row.
- REQ-1954 [event] When a customer answer is added to a thread, the system shall create a new draft that answers it, following Brand voice and the category's reply rule.
- REQ-1955 [event] When a customer answer is added to a thread, the system shall forward a copy to the client's own email, with the customer's address as Reply-To so the client can also answer from their inbox.
- REQ-1956 [unwanted] If a customer answer cannot be matched to an existing thread, then the system shall file it as a new message in that client's Support Triage.
- REQ-1957 [unwanted] If a customer answer is an out-of-office or auto-reply, then the system shall add it to the thread without reopening the message or creating a draft (interpreted).
- REQ-1958 [always] The system shall send each follow-up reply in a thread with In-Reply-To and References to the latest message, so the customer sees one email thread.
- REQ-1959 [always] The system shall never process the same inbound email twice (existing processed-mail tracking).

Safety
- REQ-1960 [always] The system shall only show a client their own threads.
- REQ-1961 [always] The system shall leave every existing message, reply and status unchanged on deploy (additive fields only).

## Quality requirements

```
Q-1908  Tag: Trust.SentCopy
        Scale: % of sent replies whose stored body matches what was sent byte for byte
        Meter: tester, 5 sends via SMTP capture or stub
        Must: 100%
        Plan: 100%
Q-1909  Tag: Threading.Accuracy
        Scale: % of customer answers attached to the correct thread
        Meter: tester, 6 simulated inbound answers (In-Reply-To, References only, subject+sender only, unrelated)
        Must: 100% for header matches, 0 wrong attachments
        Plan: 100%
Q-1910  Tag: Bounce.Visibility
        Scale: minutes from bounce arrival in mailbox to "Not delivered" shown
        Meter: tester, simulated bounce + inbox poll
        Must: one poll cycle
        Plan: one poll cycle
Q-1911  Tag: Data.Safety
        Scale: existing messages changed by deployment
        Meter: code review + tester
        Must: 0
        Plan: 0
Q-1912  Tag: Access.Isolation
        Scale: cross-client thread reads that succeed
        Meter: tester via API
        Must: 0
        Plan: 0
Q-1913  Tag: UX.Mobile
        Scale: thread readable and actions usable at 390px with no horizontal scroll
        Meter: tester screenshot
        Must: pass
        Plan: pass
```
