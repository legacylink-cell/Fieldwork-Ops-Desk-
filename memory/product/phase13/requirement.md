# Phase 13: Close connection gaps (lead connector, drafter inbox, review forwarding)
Version: phase-13

Goal: a client can get leads, customer emails and new reviews into Fieldwork automatically, without retyping, using only copy-paste setup. See /app/memory/product/overview.md (Phase 13 decisions). Reuses the Phase 10 Workspace IMAP poller and plus-address routing (support+<tag>@ pattern).

## Lead connector (part of Lead Follow-ups; chatbot leads also visible from the Chatbot page)
- REQ-300 [always] The system shall give each client a private lead web address (https URL with an unguessable token) shown in a new "Lead connector" panel in the portal.
- REQ-301 [event] When a POST with JSON or HTML form fields arrives at the lead address, the system shall store a lead with name, email, phone, company, message and source (field aliases like full_name, first_name+last_name, e-mail, tel accepted) (interpreted).
- REQ-302 [event] When the POST is a plain HTML form submit with a "redirect" field or a saved thank-you URL, the system shall redirect the browser there; otherwise it shall return JSON {"ok":true} (interpreted).
- REQ-303 [unwanted] If the lead has neither a valid email nor a phone, then the system shall reject it with 422 and "A lead needs an email or a phone number."
- REQ-304 [unwanted] If the honeypot field "website_url" is filled, then the system shall return success without storing the lead (interpreted).
- REQ-305 [unwanted] If one lead address receives more than 60 submissions per hour per sender IP, then the system shall return 429 (interpreted).
- REQ-306 [event] When the client clicks "Make a new address", the system shall invalidate the old token and show the new one.
- REQ-307 [always] The panel shall show copy-ready setup for: a plain HTML form snippet, Zapier ("Webhooks by Zapier, POST, this URL"), and a generic "any app that can send a webhook" note.
- REQ-308 [always] The system shall give each client a private lead email address leads+<tag>@fieldworkopsdesk.com shown in the panel.
- REQ-309 [event] When an email arrives at the lead email address, the system shall extract name, email, phone, company and message (forwarded-message headers and body parsed; LLM extraction allowed) and store a lead with source "Email".
- REQ-310 [unwanted] If no email or phone can be found in a forwarded lead email, then the system shall store it as "Needs review" instead of enrolling it.
- REQ-311 [event] When a website chatbot visitor gives their name plus an email or phone (the bot may offer "Want someone to follow up? Leave your email."), the system shall store a lead with source "Chatbot" and the conversation linked (interpreted).
- REQ-312 [event] When the client uploads or pastes a CSV of leads, the system shall preview the mapped columns before import and then store the leads with source "CSV".
- REQ-313 [always] The system shall de-duplicate leads per client by email (or phone if no email); a repeat updates the existing lead and adds the new message to its history.
- REQ-314 [always] A portal "Leads" list shall show every lead with source, received time, status and which follow-up sequence it is in.
- REQ-315 [optional] Where the client turned on "Start follow-ups automatically" and picked a sequence, the system shall enroll each new lead with an email into that sequence.
- REQ-316 [optional] Where the client has a connected HubSpot or Pipedrive and turned on "Send new leads to my CRM", the system shall push each new lead to the CRM.
- REQ-317 [unwanted] If enrollment or CRM push fails, then the system shall mark the lead "Not sent to CRM" or "Not enrolled" with the reason, and the lead stays stored.
- REQ-318 [always] Unsubscribed or previously stopped leads shall never be re-enrolled by a repeat submission.
- REQ-319 [state] While on trial, lead intake shall be capped at 50 leads (follow-up email cap of 25 unchanged); over the cap the address returns success but the lead is stored as "Over trial limit" and not enrolled (interpreted).
- REQ-320 [state] While a client has no active or trial access to Lead Follow-ups, the lead address and lead email shall stop accepting leads (410 / ignored) and the panel shows how to turn it on.

## Email Reply Drafter inbox
- REQ-330 [always] The system shall give each client a private drafts+<tag>@fieldworkopsdesk.com address shown in the Email Drafter with setup steps for Gmail and Outlook forwarding (including "forward only some emails with a filter").
- REQ-331 [event] When an email arrives at that address, the system shall show it in a "Drafter inbox" with an auto-written reply in the client's voice and chosen model.
- REQ-332 [always] Each inbox draft shall offer "Copy reply" and "Reply in my email" (mailto to the original sender with subject "Re: ..." and the reply body); Fieldwork does not send it (interpreted).
- REQ-333 [unwanted] If the forwarded email is a Gmail or Outlook forwarding-confirmation message, then the system shall show the confirmation code/link to the client instead of drafting.
- REQ-334 [state] While on trial, auto-drafts shall count against the existing 10-draft cap; over the cap the email is listed with "Trial limit reached, upgrade to draft this."

## Review Replies via forwarding
- REQ-340 [always] The system shall give each client a private reviews+<tag>@fieldworkopsdesk.com address with setup steps for forwarding Google Business Profile, Yelp and Facebook new-review notification emails.
- REQ-341 [event] When a review notification email arrives, the system shall extract platform, reviewer name, star rating, review text and the "view/respond" link, and draft a reply.
- REQ-342 [unwanted] If the notification does not include the full review text, then the system shall show "This notification only had part of the review. Open it, then paste the full text here." with the link and a paste box.
- REQ-343 [always] Each review draft shall offer "Copy reply" and "Open review to post" (the platform link); Fieldwork does not post replies (interpreted).
- REQ-344 [state] While on trial, drafts shall count against the existing 10 review-reply cap.

## Shared
- REQ-350 [always] All three addresses route by plus-tag through the existing single Workspace mailbox poller; mail for an unknown or revoked tag is ignored and labelled.
- REQ-351 [always] One client shall never see another client's leads, emails or reviews.
- REQ-352 [always] All new copy and AI output shall have no em/en dashes and no AI disclosures; editorial style; works at 390px.

## Quality requirements
Q-300 Tag: Correctness.LeadCapture
      Scale: % of valid test submissions (JSON, form, Zapier-style, forward, chatbot, CSV) stored with correct fields
      Meter: backend tests + e2e
      Must: 100
      Plan: 100
Q-301 Tag: Security.Isolation
      Scale: cross-client records visible
      Meter: API tests with two clients
      Must: 0
      Plan: 0
Q-302 Tag: Speed.ForwardToDraft
      Scale: minutes from forwarded email arriving to draft visible
      Meter: human with real Workspace mailbox
      Must: 5
      Plan: 2
Q-303 Tag: Trust.Duplicates
      Scale: duplicate leads or double enrollments from repeat submissions
      Meter: backend tests
      Must: 0
      Plan: 0
