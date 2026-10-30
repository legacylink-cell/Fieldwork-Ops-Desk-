# Phase 10 (built 2026-10-30): Google Workspace SMTP + IMAP + Support Triage
- **Mailer** (`smtp_mailer.py`, `mailer.send_email`)
  - Order: SMTP (when SMTP_HOST/PORT/USER/PASSWORD + EMAIL_FROM_ADDRESS are set) > Resend > managed. STARTTLS on 587 via aiosmtplib.
  - Display name per message (client business name or "Fieldwork"); we generate our own Message-ID.
  - Daily cap (UTC day) in `mail_daily`, with priority reservation: bulk stops at 1,700, reminders at 1,800, auth up to 1,950. Over the cap raises MailError(retry_at=tomorrow 00:05 UTC); follow-ups, invoices and appointments reschedule to retry_at.
  - SMTP 4xx = transient (429 to the UI), 5xx = permanent.
  - Auth failure: falls back for 15 min and the admin card shows "Email login failed. Check the app password."
  - Admin: GET /api/admin/mailer (active mailer, today/cap, warning at 80% = 1,440, deferred, last error, IMAP last poll). Card on Admin Overview.
- **IMAP** (`inbound.py`)
  - imaplib over SSL 993 with the same credentials, every 2 min, only when configured. UNSEEN messages, idempotent through `inbound_seen` (Message-ID).
  - Gmail filing: +X-GM-LABELS "Fieldwork Triage/<Business>" and -X-GM-LABELS \Inbox. Non-Gmail: COPY to the folder, then delete.
  - `ingest(raw)` is the shared pipeline:
    - mailer-daemon or multipart/report bounce: mark seq/inv/appt sends Bounced and stop that recipient's sequence, falling back to a match by address.
    - Gmail forwarding confirmation: code and link stored on triage_settings.forwarding.
    - Ignored: auto-replies, our own address, bodies over 2 MB.
    - Tags come from support+<tag>@; unknown tags go to triage_unmatched ("Fieldwork Triage/Unmatched").
- **Support Triage** (`triage.py`, /portal/triage)
  - API: GET/PUT /api/portal/triage/setup; GET /messages (category, priority, status, q filters); GET/PATCH /messages/{id}; POST /messages/{id}/reply (422 if any [To confirm] remains; 429 on transient mail errors); POST /messages/{id}/redraft.
  - Admin: POST /api/admin/triage/inject {"raw": rfc822} runs the identical pipeline; POST /api/admin/triage/digest/{cid} sends the digest now; GET /api/admin/triage/unmatched.
  - Classification and draft use the client's model and brand voice, FAQs and website pages. ground() replaces amounts, contact details and turnaround times that aren't in the email or the client's own material with [To confirm: ...].
  - Urgent/High emails trigger an alert if alerts are on. A digest goes out daily at or after 08:00 local, once per client per day.
  - Caps: trial 20 (ledger), paid 2,000/month. Over the cap, messages are stored as "Over limit" and not processed, and the banner shows.
- Seeds (`seed_d.py`): Northside has Support Triage comped, tag northside-7k2p (support+northside-7k2p@fieldworkopsdesk.com), and 6 triaged sample messages.
- Mock-only: SMTP and IMAP are tested with aiosmtplib and imaplib mocked (tests/test_phase10_mail_mock.py). The pipeline is tested live through the inject endpoint. Real Google sending and reading waits on the user adding the Secrets (see /app/memory/email_setup.md).
- Ops report trial usage is now recorded only after a successful send (preview, weekly, and retry).


# Phase 9 (built 2026-10-30): Appointment Reminders, CRM Data Entry, Weekly Ops Report
- Catalog is 11 tools (Social Scheduler removed: `REMOVED` in tool_catalog.py, its catalog row deleted, its Stripe products/prices archived). 10 are built; Support Triage is still hidden (Phase 10).
- **Business Profile** now has `timezone` (IANA name, default America/Chicago). It is used for appointment times and report weeks.
- **Appointment Reminders** (`appointments.py`, page /portal/appointments, public page /appt/{token}/confirm|reschedule)
  - API: GET/PUT /api/portal/appointments/settings; POST /settings/write; POST/DELETE /feed; POST /feed/sync; GET/POST /api/portal/appointments; POST /import (CSV); PATCH /{id}/email; POST /{id}/cancel; DELETE /{id}.
  - Public API: GET /api/public/appointments/{token}, POST /{token}/confirm, POST /{token}/reschedule. All noindex.
  - ICS is parsed with icalendar + recurring-ical-events: next 60 days, timezone-aware, RRULE/EXDATE expansion.
    - Skipped: all-day, cancelled and declined events.
    - Customer = first attendee who isn't the client or organizer, otherwise the first email in DESCRIPTION.
    - Matching key: the UID, or UID plus the occurrence time for recurring events.
    - A moved event is rescheduled; an event missing from the feed is marked Cancelled.
    - Feeds are re-read every 15 minutes (every 1 minute with test timing).
  - Reminders run on the shared follow-up scheduler (`appt_tick` in scheduler.extra): 24h and 2h by default, 1 to 3 offsets allowed.
    - Reminders whose time has already passed are Skipped.
    - Test timing compresses the time until each reminder by 60x, so hours become minutes.
  - Trial cap: 10 reminder emails. Paid plan: 1,000 a month.
  - Test ICS fixture (admin only): POST /api/test-feeds {"ics": ""} returns {id, url} with a generated sample. Edit it with PUT /api/test-feeds/{id} {"ics": "..."}; read it back with GET /api/test-feeds/{id}/source. The public URL /api/test-feeds/{id}.ics is what the client connects.
- **CRM Data Entry** (`crm.py`, page /portal/crm)
  - API: POST /api/portal/crm/extract; GET/POST /records (POST returns 409 {detail:{message, match_id, match_name}} on an email match unless mode is "update" or "new"); PUT/DELETE /records/{id}; POST /records/{id}/sync; GET /records.csv; GET/PUT/DELETE /connection; POST /connection/test.
  - The model's JSON goes through `grounded()`: emails, websites and phones must appear literally in the text, amounts must be numbers in the text, and every word of a name, company or job title must appear in the text. Due dates only when the text has a time word.
  - Tokens are encrypted with the Stripe-webhook Fernet key and masked in responses.
  - HubSpot: CRM v3 contacts/companies/deals/tasks, v4 default contact-company association. Pipedrive: v1 persons, organizations, deals, activities.
  - Sync is only tested against mocked HTTP (tests/test_crm_sync_mock.py, respx); a real invalid HubSpot token returned the real 401 message.
- **Weekly Ops Report** (`ops_report.py`, page /portal/ops-report)
  - API: GET/PUT /api/portal/ops-report/settings; POST/DELETE /numbers (CSV metric,value); POST /preview {week_start?}; GET /reports; GET /reports/{id}. Admin: POST /api/admin/clients/{cid}/ops-report/run {week_start?}.
  - Metrics are deterministic for Monday to Sunday in the client's timezone; minutes per action are in `MINUTES`. The model writes only the summary and notes; any number not in the computed set triggers one retry, then a fixed fallback text.
  - `ops_loop` sends on Monday at or after 08:00 local. It's idempotent through a unique (client_id, week_start, kind) index.
  - Trial cap: 2 reports. Previews count against it.
- **Northside seeds** (`seed_c.py`)
  - The 3 tools comped; timezone America/Chicago.
  - 5 upcoming manual appointments (Casey Morgan and Avery Brooks have no email). None has reminder rows, so nothing emails on its own.
  - 4 CRM records; no CRM connected.
  - 2 past weeks of activity (chats, follow-up emails, drafts, reviews, reminders and confirmations, and the CRM records) for week-over-week numbers.
  - Maya's login email can't receive mail on the mail service, so her report emails end up "Not delivered". The report is still built and shown in the portal. Use extra recipients (delivered+x@resend.dev) to see an email go out.
- Not done: no real HubSpot or Pipedrive sandbox (human check with real tokens).

# Phase 8 handoff (Part A done, Part B pending)

## Part A: what was built
- Starter/Growth/Pro are gone. Billing is per tool: a one-time setup fee plus a monthly price for each tool.
- Single source of truth: `backend/tool_catalog.py` (`TOOLS`, `BY_SLUG`, `BUILT`, `SELF_SERVE`). All 12 tools are listed with setup/monthly prices and `limits`. `built=True` only for website-chatbot, email-reply-drafter, review-replies, lead-follow-up.
- Honest menu: `seed.sync_catalog()` mirrors TOOLS into `db.catalog` on startup (hidden = not built; other legacy items hidden). Public `/automations` and `/pricing` show only the 4 built tools. Cards say "Get started" and link to `/portal/billing?tool=<slug>`.
- Public price API: `GET /api/tools/catalog` (built tools only).
- Business Profile and logo upload: DEFERRED to Part B.

## Stripe structure (stripe_bootstrap.py, idempotent, startup + admin "Re-sync Stripe setup")
- One Product per tool (all 12), metadata `fieldwork_tool=<slug>`.
- Two Prices per product with lookup keys `fw_tool_<slug_underscored>_monthly` (recurring monthly) and `fw_tool_<slug_underscored>_setup` (one-time). Wrong amounts trigger a new price and the lookup key moves over (transfer_lookup_key).
- Legacy plan products/prices archived (`legacy_plans_archived`).
- Bundle coupon `fw_bundle_15`: 15% off, duration forever, applies to the monthly products only, so setup fees are never discounted.
- Own billing portal configuration (metadata fieldwork=tools; id kept in STATUS["portal_config"]) with subscription cancel at period end, no plan switching.
- Webhook endpoint as before (env secret first, then the stored secret).

## Billing model
- ONE SUBSCRIPTION PER TOOL (allowed by root), `metadata.tool=<slug>`, `metadata.user_id`. Checkout (`POST /api/billing/checkout {tool}`) = subscription mode with the monthly price plus the setup price as a one-time line item on the first invoice. DIY tax, Terms/Privacy consent kept.
- Entitlements are on the user doc: `tools.<slug> = {status, source: "stripe"|"comp", sub_id, stripe_status, period_end, discounted, updated_at}`.
  - status: `active`, `canceling` (cancel at period end, still works), `payment_issue` (past_due/unpaid/incomplete: locks only that tool), `inactive`.
- `billing.apply_sub()` maps a Stripe subscription onto its tool entitlement (webhook + `sync_user` on every billing load).
- `billing.rebalance_discount()`: puts `fw_bundle_15` on every paid Stripe tool subscription while 3 or more paid tools are set to renew (status `active`; `canceling`, comped and trial tools don't count). When the count drops below 3, it removes the coupon from all of them, so the next invoice is full price. It runs on checkout, cancel, "Keep this tool", subscription end, payment failure or recovery (webhooks via `apply_sub`) and admin Comp/Revoke.
- Cancel one tool: `POST /api/billing/tools/{slug}/cancel` sets cancel_at_period_end.
- Admin: `POST /api/admin/clients/{cid}/tools/{slug}/comp {on: true|false}` (Comp / Revoke; Revoke cancels a Stripe sub for that tool). `POST /api/admin/clients/{cid}/billing/cancel` cancels all paid tools. Limit overrides and suspend: `PATCH /api/admin/clients/{cid}/tools`.
- Seed migration (`seed.migrate_plans`): legacy `plan` fields become comped entitlements (starter = chatbot; growth/pro = all 4) and the plan fields are unset. Northside = 4 comped tools, Brightline = chatbot only, Juniper = 4 comped.

## Entitlement helpers (use these for every new tool)
- `tool_catalog.entitlement(doc, slug)`, `tool_active(doc, slug)` (THE gate), `in_trial(doc, slug)`, `tool_limit(doc, slug, key)`, `active_count(doc)`.
- `billing.limits_for(doc)` (chatbot), `billing.email_limit_for(doc)` (follow-ups), `chats_used`, `emails_used`.
- Gates now in use: chatbot.py (widget + builder, via limits_for), tools.py `tool_client(slug)` (email drafter, review replies), sequences.py (lead-follow-up for UI, scheduler and caps).

## Free trial (REQ-175..REQ-192, built)
- `backend/trial.py`. Signup sets `email_verified=False` and sends a branded verification email (24h, single use, hashed token in `db.email_verifications`). `POST /api/auth/verify {token}` marks the email verified and starts the trial. A used or expired link sends a new one and returns "This link has expired. We've sent you a new one." `POST /api/auth/verify/resend` allows 5 an hour.
- One shared clock on the user: `user.trial = {status: running|expired|used, started_at, ends_at, reminded}`. `tool_catalog.in_trial()` covers every BUILT tool that isn't already paid for, so tools shipped later join the running trial automatically. Paid or canceling tools use their paid limits.
- One trial per normalised email (lowercase, no +tag, no Gmail dots): unique `db.trial_claims._id`. A repeat claim sets the status to `used`.
- Caps: `tool_catalog.TRIAL_CAPS`. Usage counts from trial start (`billing._period_q`, `tool_usage`, `enforce_trial_cap`). Drafts and reviews return 402 with "You've used your trial allowance for {tool}. Get started to keep going." Chatbot is capped at 50 chats (resting copy) and 1 website. Follow-ups are capped at 25 emails.
- `trial_loop` runs every 30s. It marks expired trials and sends the 3-days-left reminder once (atomic `reminded` flag), listing the tools used. Expiry locks access immediately because gating checks `ends_at` live. Trial data is kept.
- Admin: `POST /api/admin/clients/{cid}/trial/extend` (+7 days) and the test override `POST /api/admin/clients/{cid}/trial/ends-at {ends_at}`. In the UI this is admin, client, "Test: set days left".
- Portal: `GET /api/portal/trial` returns the banner and meters. Components are in `frontend/src/components/app/Trial.jsx`. "Start free trial" plus the line appear on Home, Pricing, /automations and the header.
- Test helper: `python /app/scripts/verify_token.py <email> [--expired]` prints a token for `/verify-email?token=...`.
- Part B: the new tools have caps ready in TRIAL_CAPS/TRIAL_UNITS. Add `tool_usage` counting plus `enforce_trial_cap` calls for quotes, onboarding packs and invoices chased.
- Intended behaviour (iteration_16 follow-up): an already-verified user opening an old or used link sees "Your email is already verified. Sign in to continue." (with a Sign in or Go to portal button) and gets no email. Unverified users keep the REQ-178 copy plus a new link, within the 5-an-hour limit. Reminder retries back off 2, 4, 8, 16 min, then `reminder_failed=true`. tests/test_phase8_trial_fixes.py is updated to match.

## Scheduler hooks for Part B
- `sequences.py` scheduler: persistent steps in `db.seq_sends` with atomic claim (Scheduled, Sending, Sent), transient backoff 1/2/4/8/15 min, global pacing SEND_MIN_INTERVAL_SECONDS, 60s cooldown after 429, `SCHEDULER_INTERVAL_SECONDS`. Reuse the same pattern (and `mailer.py`) for Invoice Chaser reminders and quote emails.

## Part B (built 2026-10-30)
- **Business Profile** (`business.py`): GET/PUT /api/portal/business. POST/DELETE /api/portal/business/logo accepts PNG/JPG/SVG/WebP up to 5 MB, checked server side; SVGs with scripts are rejected. Logos are stored in Emergent Object Storage (`storage.py`) and served at GET /api/public/logo/{id} with a restrictive CSP. `customer_email()` builds the client-branded email (their logo, color and name, plus a small "Sent with Fieldwork" credit). `send_email(from_name=...)` sets the sender display name.
- **Quote Generator** (`quotes.py`, `doc_pdf.py`):
  - Rate card CRUD at /api/portal/quotes/rates. POST /draft runs the LLM, which only picks rate ids and quantities; prices always come from the DB, and uncovered work becomes "Custom, set a price" lines.
  - Totals use Decimal with half-up rounding, and unit prices are rounded to cents. PUT /{id} edits drafts. POST /{id}/send refuses unpriced lines ("Set a price for every line before sending."). Numbers are Q-0001 and up per client.
  - Statuses: Draft, Sent, Viewed, Accepted, Declined, Expired.
  - PDF: /{id}/pdf and /api/public/quotes/{token}/pdf. Public page /q/{token} (GET marks it Viewed; POST accept {name} records name, time and IP; POST decline {reason}). The client is notified in the portal (/api/portal/notifications) and by email.
  - Reminders at 3 and 7 days (`quote_loop`, 20s tick).
- **Invoice Chaser** (`invoices.py`, collection `chase_invoices`, API prefix /api/portal/chaser, because /api/portal/invoices is the existing Fieldwork billing):
  - Add manually, or import a CSV via POST /import {csv}. Headers are auto-mapped and the response reports imported and skipped counts with reasons.
  - Default 5-step schedule [-3, 0, 3, 10, 21] with templates. POST /settings/write writes them in the client's voice (banned-phrase filter), and PUT /settings edits them.
  - Statuses: Not due, Overdue, Paid, Paused, Disputed, Payment claimed (via /api/public/invoices/{token}/paid; the page is /invoice-paid/{token}).
  - Dashboard at /dashboard (outstanding, overdue, collected this month, aging buckets). Optional invoice PDF upload.
  - Sends run in `db.inv_sends` on the **shared follow-up Scheduler** (`scheduler.extra`), with the same pacing, 429 cooldown, atomic claim, ordered steps (Waiting, then Scheduled) and backoff retries. The status is re-checked before every send, so a reminder never goes out after Paid.
- **Client Onboarding Docs** (`onboarding.py`):
  - POST /api/portal/onboarding/generate writes the pack (welcome, timeline, checklist, FAQs, contact) and an intake form using only profile and voice facts; unknowns become "[To confirm: ...]".
  - Templates CRUD and template PDF. POST /templates/{id}/send {name, email, reminders_on}. Public page /onboard/{token} (GET marks it Opened; POST /submit validates required and typed fields, returning 422 with an errors map, then Completed plus a notification).
  - Reminders at 2 and 5 days (`onb_loop`).
- **Test timing:** the admin switch on the user (`test_timing`, via PATCH /api/admin/clients/{cid}/tools) makes schedule days into minutes (`business.test_unit`).
- **Trial caps:** `billing.COUNTED` counts quotes, chase_invoices and onboarding_templates from the trial start, and `enforce_trial_cap` runs on draft, add invoice and generate. CSV import stops at the remaining trial allowance.
- **Seeds:** `seed_b.py` (Northside). All 7 built tools show on /pricing and /automations.
- **Not done:** REQ-165 (an invoice "Pay now" link only when the client gives one; there's no payment processing). Onboarding answers don't have a CSV export.

## Part B remaining (historical)
- Quote Generator, Client Onboarding Docs, Invoice Chaser (flip `built=True`, write summary/points, gating via `tool_active`, caps via `tool_limit`).
- Business Profile with logo upload on Object Storage (used by quotes, onboarding docs, invoices, client-branded emails).
- Remaining REQ/JRN: everything in REQ-116..REQ-174 and JRN-91..JRN-117 that covers the three new tools, Business Profile, client-branded transactional emails, PDFs, tokenized public pages, intake forms, invoice CSV import/aging, test timing override, plus their seed data and full regression. Re-read requirement.md and journeys.md for the exact per-ID list.
