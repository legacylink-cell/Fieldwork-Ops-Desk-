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
