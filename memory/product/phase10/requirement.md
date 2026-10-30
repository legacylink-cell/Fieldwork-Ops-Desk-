# Phase 10: Own-domain email (Google Workspace SMTP) + Support Triage (IMAP)
Version: phase-10
Goal: Every email the platform sends comes from hello@fieldworkopsdesk.com through the user's Google Workspace, so no shared provider address is visible. Ship Support Triage: clients forward their support inbox to a private address, and Fieldwork sorts each email, drafts a reply and shows it in a dashboard with a daily digest. See ../overview.md and /app/memory/phase8_handoff.md.

## Decisions
- Sending: SMTP smtp.gmail.com:587 STARTTLS, user hello@fieldworkopsdesk.com, Google App Password. Env: SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, EMAIL_FROM_ADDRESS. Priority: SMTP if configured > direct Resend if configured > managed service.
- Inbound: IMAP imap.gmail.com:993 with the same credentials. support@fieldworkopsdesk.com is a free alias on hello@. Each client gets support+<client-tag>@fieldworkopsdesk.com, where the tag is a slug + 4 random chars (interpreted).
- Support Triage catalog: setup $2,000, monthly $129, paid limit 2,000 emails/mo, trial cap 20 emails (interpreted).

## Functional requirements
### Own-domain sending
- REQ-227 [optional] Where SMTP is configured, the system shall send every email (auth, trial, quotes, onboarding, chaser, reminders, follow-ups, reports, triage) via SMTP from EMAIL_FROM_ADDRESS.
- REQ-228 [always] The sender display name shall be the client's business name for customer-facing emails and "Fieldwork" for platform emails, with Reply-To kept as it is today.
- REQ-229 [always] The system shall count SMTP sends per day and stop at 1,800/day (below Google's ~2,000), queueing the rest for the next day in priority order: auth/security first, then reminders and chaser, then follow-ups and reports (interpreted).
- REQ-230 [event] When daily sends reach 80% of the cap, the system shall show an admin warning banner.
- REQ-231 [event] When a bounce notice (mailer-daemon/DSN) arrives in the IMAP inbox, the system shall mark the matching send "Bounced" with the reason and stop further emails to that recipient for that sequence.
- REQ-232 [unwanted] If SMTP authentication fails, then the system shall fall back to the next configured mailer and show the admin "Email login failed. Check the app password." (interpreted).
- REQ-233 [always] The admin panel shall show the active mailer (SMTP / Resend / Managed), today's send count and the last error.
### Support Triage
- REQ-234 [always] Each client with Support Triage shall see their private forwarding address and step-by-step forwarding instructions for Gmail, Outlook and other providers.
- REQ-235 [event] When a Gmail forwarding confirmation email arrives for a client's address, the system shall show the confirmation code and link on that client's setup page.
- REQ-236 [always] The system shall poll the mailbox every 2 minutes and route each message by the plus-tag in the delivered-to/To address.
- REQ-237 [unwanted] If a message's tag matches no active client, then the system shall leave it in a "Fieldwork Triage/Unmatched" label and not process it.
- REQ-238 [always] The system shall ignore auto-replies (Auto-Submitted, Precedence bulk/auto_reply), mailer-daemons, our own sending address and messages over 2 MB of text, and never auto-send replies.
- REQ-239 [event] When a message is processed, the system shall store sender, subject, received time, cleaned body (quoted history removed) and attachment names, and file the original under the "Fieldwork Triage/<client>" label, removed from the inbox.
- REQ-240 [always] Each message shall get a category (Urgent, Billing, Question, Complaint, Sales lead, Other), a priority (High, Normal, Low), a one-line summary and a drafted reply in the brand voice using only the email, the business profile, brand voice and chatbot knowledge/FAQs.
- REQ-241 [always] Drafted replies shall never invent prices, refunds, policies or dates, and shall use "[To confirm: ...]" for unknown facts.
- REQ-242 [always] The dashboard shall list messages with filters (category, priority, status Open/Done) and search, newest first.
- REQ-243 [always] The message view shall show the original text, the summary, the category/priority (editable) and the editable draft, with "Copy reply", "Send reply" and "Mark done".
- REQ-244 [event] When the client clicks "Send reply", the system shall send it to the original sender with the subject "Re: <subject>", the client's business name as display name and Reply-To the client's email, then set status Done.
- REQ-245 [unwanted] If the draft still contains "[To confirm", then the system shall block sending with "Fill in the [To confirm] parts before sending."
- REQ-246 [optional] Where urgent alerts are on, the system shall email the client immediately for High-priority or Urgent messages.
- REQ-247 [event] When it is 08:00 in the client's timezone, the system shall email a daily digest (counts by category, open urgent items with links) if there were messages in the last 24 hours.
- REQ-248 [always] The admin shall have a test endpoint that accepts a raw RFC822 email and runs it through the same pipeline as IMAP (for testing without a mailbox).
- REQ-249 [unwanted] If a client opens another client's triage messages by ID, then the system shall return 404.

## Quality requirements
Q-45 Tag: Email.WhiteLabel (trust)
     Scale: emails whose From address is not EMAIL_FROM_ADDRESS when SMTP is configured
     Meter: human (Gmail "Show original") + logs
     Must: 0  Plan: 0
Q-46 Tag: Email.Auth (deliverability)
     Scale: SPF, DKIM and DMARC pass on the received test email
     Meter: human ("Show original")
     Must: all pass  Plan: all pass
Q-47 Tag: Triage.Routing (exposure)
     Scale: messages shown to the wrong client
     Meter: tester via the RFC822 test endpoint, 3 clients
     Must: 0  Plan: 0
Q-48 Tag: Triage.Accuracy
     Scale: % of 12 sample emails categorised as a human would
     Meter: tester
     Must: 75  Plan: 90
Q-49 Tag: Triage.Latency
     Scale: minutes from arrival in the mailbox to visible in the dashboard
     Meter: human after go-live
     Must: 5  Plan: 3
Q-50 Tag: Triage.Safety (trust)
     Scale: replies sent without a click, or drafts with invented facts
     Meter: tester
     Must: 0  Plan: 0
