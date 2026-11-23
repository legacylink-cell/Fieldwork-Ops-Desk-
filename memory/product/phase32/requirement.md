# Phase 32: Support Triage "New email" (compose, AI draft, preview, test, personalized sends)

Phase version: phase-32

## Goal
From Support Triage, a client can write a new email to one person or up to 50 people. AI drafts it from a subject and notes in their Brand voice, and they can edit it. Each recipient gets their own copy addressed to them by name. The client previews the email per recipient and sends themselves a test before anything goes out. Recipients are typed in or picked from the client's Fieldwork CRM contacts. Every email goes out under that portal's company name, and answers come back into Support Triage.

Builds on Phase 30 and Phase 31 (thread, BCC copy, bounce, answers via support+<tag>@). See `/app/memory/product/overview.md`. American English, no em or en dashes.

## Functional requirements

Compose
- REQ-1962 [always] The system shall show a "New email" button in Support Triage that opens a compose screen.
- REQ-1963 [always] The system shall provide Subject, "What should this email say?" notes, and an editable Body on the compose screen.
- REQ-1964 [event] When the client clicks "Draft with AI", the system shall write a subject (if empty) and a body from the notes in the client's Brand voice, using {first_name} where the greeting goes.
- REQ-1965 [unwanted] If "Draft with AI" is clicked with empty notes, then the system shall show "Tell us what the email should say first." and change nothing.
- REQ-1966 [unwanted] If the AI draft fails, then the system shall show "Could not draft the email. Your text is unchanged. Try again." and keep the current text.
- REQ-1967 [always] The system shall keep the Body fully editable after drafting.
- REQ-1968 [always] The system shall offer insertable personal fields {first_name}, {last_name}, {full_name} and {company} with a hint explaining them.
- REQ-1969 [event] When the client leaves the compose screen with content, the system shall keep it as a draft listed under "Drafts" (interpreted).

Recipients
- REQ-1970 [always] The system shall let the client add recipients manually with email plus optional first name, last name and company.
- REQ-1971 [where] Where the client has CRM Data Entry access, the system shall offer "Add from CRM" listing their CRM contacts (including those synced from HubSpot or Pipedrive) with search and multi-select.
- REQ-1972 [unwanted] If the client has no CRM Data Entry access, then the system shall show "Add from CRM" disabled with "Turn on CRM Data Entry to pick from your contacts."
- REQ-1973 [unwanted] If an email address is invalid, then the system shall mark it "Not a valid email" and exclude it from sending.
- REQ-1974 [always] The system shall remove duplicate email addresses and show "N duplicates removed".
- REQ-1975 [unwanted] If more than 50 recipients are added, then the system shall block adding more and show "Up to 50 recipients per email."
- REQ-1976 [unwanted] If a recipient has unsubscribed from this client's emails, then the system shall show them as "Unsubscribed" and exclude them from multi-recipient sends.
- REQ-1977 [always] The system shall show the count "Sending to N people" above Send.

Personalization
- REQ-1978 [always] The system shall send each recipient a separate email whose To contains only that recipient.
- REQ-1979 [always] The system shall fill personal fields per recipient so Brian's copy says "Brian" and Sam's copy says "Sam".
- REQ-1980 [unwanted] If a recipient has no first name, then the system shall replace the greeting name with a neutral fallback ("Hi there") with no leftover braces.
- REQ-1981 [always] The system shall never show one recipient's address to another recipient.

Preview and test
- REQ-1982 [always] The system shall show a Preview with a recipient picker that renders the exact subject, From name and body each chosen recipient will get.
- REQ-1983 [event] When the client clicks "Send me a test", the system shall send the email (rendered for the first recipient, or sample values if none) to the client's own email with subject prefixed "[Test] ".
- REQ-1984 [event] When the test is sent, the system shall show "Test sent to <client email>".
- REQ-1985 [unwanted] If the test fails, then the system shall show "Could not send the test. Try again."
- REQ-1986 [always] The system shall not count test sends toward the allowance (interpreted).

Sending
- REQ-1987 [always] The system shall send from the portal's company name as the From display name, from hello@fieldworkopsdesk.com, with Reply-To support+<tag>@fieldworkopsdesk.com.
- REQ-1988 [event] When the client clicks Send, the system shall confirm "Send this email to N people?" before sending.
- REQ-1989 [where] Where an email has 2 or more recipients, the system shall add an unsubscribe link and List-Unsubscribe header to each copy (interpreted).
- REQ-1990 [event] When a recipient clicks unsubscribe, the system shall record them as unsubscribed for that client only and show a plain confirmation page with no provider branding.
- REQ-1991 [always] The system shall count each recipient as one email against the client's monthly Support Triage allowance.
- REQ-1992 [unwanted] If the recipients exceed the remaining allowance, then the system shall block Send and show "You have N emails left this month. Remove some recipients or upgrade."
- REQ-1993 [always] The system shall BCC the client a single copy of a multi-recipient send (not one per recipient) and BCC every one-to-one send (interpreted).
- REQ-1994 [event] When sending finishes, the system shall show "Sent to N of M people" with any failures listed by address and reason.
- REQ-1995 [always] The system shall create one Support Triage conversation per recipient with the sent copy, Sent badge and time, so answers and bounces thread exactly as in Phase 31.
- REQ-1996 [always] The system shall never send the same email to the same recipient twice from one Send (idempotent).
- REQ-1997 [always] The system shall respect sending pace so a 50-recipient send stays within Google Workspace limits (interpreted).

Safety
- REQ-1998 [always] The system shall only let a client send from, see and pick contacts in their own portal.
- REQ-1999 [always] The system shall leave all existing messages, contacts and usage unchanged on deploy (additive only).

## Quality requirements

```
Q-1914  Tag: Personalization.Correctness
        Scale: copies where the name or company belongs to another recipient, or braces remain
        Meter: tester, 3-recipient send via mail capture
        Must: 0
        Plan: 0
Q-1915  Tag: Privacy.Exposure
        Scale: copies whose To/Cc shows another recipient's address
        Meter: tester, mail capture headers
        Must: 0
        Plan: 0
Q-1916  Tag: Preview.Fidelity
        Scale: % of sent copies matching the preview for that recipient exactly
        Meter: tester, 3 recipients
        Must: 100%
        Plan: 100%
Q-1917  Tag: Billing.Accuracy
        Scale: allowance change per send vs recipients sent (tests excluded)
        Meter: tester
        Must: exact
        Plan: exact
Q-1918  Tag: AI.Quality
        Scale: drafts covering every note, in Brand voice sign-off, no dashes, no invented facts
        Meter: tester, 5 drafts
        Must: 4 of 5
        Plan: 5 of 5
Q-1919  Tag: Speed.Send
        Scale: seconds until "Sent to N of M" for 10 recipients
        Meter: tester, capture
        Must: 60
        Plan: 20
Q-1920  Tag: UX.Mobile
        Scale: compose, recipients, preview and send usable at 390px without horizontal scroll
        Meter: tester screenshot
        Must: pass
        Plan: pass
```
