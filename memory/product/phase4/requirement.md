# Phase 4: Email reply drafter, review reply writer, lead follow-up sequences
Version: phase-4
Goal: Growth and Pro clients get three more self-serve tools that run on Fieldwork's servers with their chosen model: draft replies to customer emails, write on-brand replies to reviews, and automatically send follow-up email sequences to new leads via Resend. See ../overview.md. Builds on phase 3 (plans, model choice, chatbot leads).

## Functional requirements
- REQ-78 [state] While a client is on Starter or has no active plan, the system shall show the three tools locked with "Available on Growth and Pro" and an upgrade button.
- REQ-79 [always] Every tool shall use the client's saved model (Claude Sonnet 5.5 / GPT 5.5 / Gemini 3.1 Pro) and show which model is in use.
- REQ-80 [always] The client shall set a brand voice profile (business description, tone, sign-off name, phrases to avoid) used by all three tools.
- REQ-81 [event] When a client pastes a customer email and clicks "Draft reply", the system shall return an editable reply in the brand voice.
- REQ-82 [always] The drafter shall offer intent options: Answer, Apologise, Decline politely, Ask for details.
- REQ-83 [unwanted] If the pasted email is empty, then the system shall show "Paste the email you want to reply to".
- REQ-84 [unwanted] If a model call fails, then the system shall show "That didn't go through — try again" with the input preserved.
- REQ-85 [always] Each tool shall have Copy and Regenerate buttons on its output.
- REQ-86 [event] When a client pastes a review with a star rating (1–5) and platform (Google, Yelp, Facebook, Other), the system shall return an on-brand reply.
- REQ-87 [always] Replies to 1–2 star reviews shall be apologetic, non-defensive and offer to take it offline (interpreted).
- REQ-88 [always] Generated text shall never invent offers, refunds, prices or facts not in the input or brand profile.
- REQ-89 [always] The last 20 drafts and replies per tool shall be saved in a history list (interpreted).
- REQ-90 [always] The client shall create a follow-up sequence of 1–4 emails, each with subject, body and a delay (minutes, hours or days after the previous one).
- REQ-91 [event] When a client clicks "Write it for me" on a sequence step, the system shall draft that email in the brand voice.
- REQ-92 [always] Email bodies shall support {first_name} and {company} placeholders.
- REQ-93 [event] When a client switches a sequence "On", the system shall enroll every new chatbot lead and every manually added lead.
- REQ-94 [event] When a client adds a lead manually (name, email), the system shall enroll it if a sequence is on.
- REQ-95 [unwanted] If the lead email is invalid or duplicated, then the system shall show "That email is invalid or already enrolled".
- REQ-96 [event] When a step's send time arrives, the system shall send the email via Resend with Reply-To set to the client's email.
- REQ-97 [always] Every follow-up email shall include a working unsubscribe link.
- REQ-98 [event] When a lead clicks unsubscribe, the system shall stop all further emails to that lead and show "You're unsubscribed."
- REQ-99 [event] When a client marks a lead "Replied" or "Stop", the system shall stop further emails to that lead.
- REQ-100 [unwanted] If a send fails, then the system shall mark that step "Failed" with the reason and retry once.
- REQ-101 [unwanted] If the client's plan becomes Inactive or the client is suspended, then the system shall pause all sends.
- REQ-102 [event] When a client clicks "Send test to me", the system shall send step 1 to the client's own email immediately.
- REQ-103 [always] The sequence page shall list enrolled leads with per-step status (Scheduled, Sent, Failed, Stopped) and time.
- REQ-104 [always] Monthly email sends shall be capped (Growth 1,000, Pro 10,000) with "You've reached this month's email limit" when exceeded (interpreted).
- REQ-105 [unwanted] If a client opens another client's sequence, lead or history by ID, then the system shall return 404.

## Quality requirements
Q-21 Tag: Tools.Speed
     Scale: seconds from click to draft shown
     Meter: tester, 3 runs per tool
     Must: 15  Plan: 6
Q-22 Tag: Tools.OutputQuality (trust/cosmetic)
     Scale: drafts that invent facts/offers, contain AI self-references or ignore tone/sign-off
     Meter: tester text checks + human
     Must: 0  Plan: 0
Q-23 Tag: Sequence.Delivery (trust)
     Scale: scheduled emails not sent within 2 minutes of the due time
     Meter: tester with minute-delays, real Resend
     Must: 0  Plan: 0
Q-24 Tag: Sequence.Compliance (exposure/trust)
     Scale: emails sent after unsubscribe/stop/inactive
     Meter: tester
     Must: 0  Plan: 0
Q-25 Tag: Sequence.DoubleSend (trust)
     Scale: duplicate sends of the same step to the same lead
     Meter: tester, scheduler restart during a run
     Must: 0  Plan: 0
Q-26 Tag: Tools.Isolation (exposure)
     Scale: cross-client records readable
     Meter: tester, 2 clients
     Must: 0  Plan: 0
