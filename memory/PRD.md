# Fieldwork — PRD

## Original problem statement
Phase 1 of "Fieldwork" (FARM stack): editorial marketing site (Home, Services ×6, How We Work, Pricing, About, Contact), Instant Automation Audit (stepped questionnaire + optional URL + model picker Claude Sonnet 5.5 / GPT 5.5 / Gemini 3.1 Pro → shareable report with random ID), live ROI calculator and contact form. All submissions are stored as leads in Mongo. Specs: /app/memory/product/overview.md, phase1/requirement.md, phase1/journeys.md.

## Architecture
- Backend: FastAPI (`/app/backend/server.py`), Motor/Mongo (collections: `leads`, `reports`), emergentintegrations LlmChat with EMERGENT_LLM_KEY. Models: anthropic/claude-sonnet-5-5, openai/gpt-5.5, gemini/gemini-3.1-pro-preview. OpenAPI at /api/openapi.json.
- Math is deterministic (Decimal): minutes_saved = volume × minutes × benchmark %; h/wk = /60 (2dp); $/yr = minutes_saved/60 × 52 × cost (rounded). Totals = sum of the lines the model selected. The LLM only ranks and writes (JSON). The output is scrubbed of self-references. There is a 55s total deadline.
- URL reader: httpx, 8s timeout, SSRF guard, bs4 text extraction truncated to 5,000 chars. On failure the report shows the REQ-13 note.
- Frontend: React + Tailwind. Fonts: Fraunces, Schibsted Grotesk and IBM Plex Mono. Paper #F3EEE4, ink, vermilion #E5482B.

## Implemented (2026-10-29)
- All 9 routes, including /report/:id. Mobile menu; no overflow at 390px.
- Audit: 7 steps, 10+ questions, draft saved in localStorage, idempotent lead upsert via attempt_id, error/retry panel.
- Report: big figures labelled estimate, ranked opportunities with math, math table, 30/60/90 roadmap, model used, copy link and print.
- ROI calculator with 5 live sliders. Payback assumes a $4,500 build plus the $149/mo plan.
- Contact form with inline errors. Leads are readable at GET /api/leads.
- Seeded sample report (sample:true), served via GET /api/reports/sample.
- Emergent badge and meta removed; Fieldwork title and meta set.

## Implemented — Phase 2 (2026-10-29)
- Auth (auth.py): JWT email+password (bcrypt; access 15 min + refresh 7 days, httpOnly Secure Lax cookies, plus Bearer). Emergent Google session sign-in with a session_token cookie. Brute-force lockout: 5 failures → 15 min.
- Roles client/admin. Admin seeded from env; demo client Halden & Sons with 2 projects, 3 automations, 6 savings entries, 3 invoices, messages and the sample audit linked. 10-item catalog seeded.
- Portal (/portal, portal.py): summary, totals = Decimal sum of savings, monthly chart, invoices, messages, requests, audits matched by email, profile. Tenant-scoped by-ID routes return 404 across clients.
- Public /automations menu + /automations/:slug/request (logged-out users go to login?next and return).
- Admin (/admin, admin.py): overview, leads, clients (create/patch/detail), CRUD for projects/automations/savings/invoices, request status workflow, catalog CRUD/hide/delete, messages inbox and reply. Router-level require_admin (401/403). GET /api/leads is admin-only.

## Implemented — Phase 3 (2026-10-29)
- Stripe test sandbox (claimable). Products Starter $49 / Growth $149 / Pro $399 are monthly prices, set up by setup_stripe.py at startup. Checkout uses managed payments, falling back to Stripe Tax and then plain checkout. The webhook is POST /api/stripe/webhook. Status also syncs on every billing/chatbot load and on the checkout return. Manage billing opens the Stripe customer portal. Plan switches use prorations and need a confirm click. Admin can cancel or sync.
- Chatbot (chatbot.py):
  - Builder: crawl up to 15 pages, FAQ CRUD, settings, model picker (user.tools_model), preview, domains with plan limit, embed snippet, stats, transcripts and leads.
  - Widget: backend-served JS in a shadow DOM. Every load and message checks domain, suspended, Active plan and chat limit. Test host page at /api/widget-test/{id}.
- Try-it demo: 24h expiry, 10 messages, 5 per IP per hour. The client IP comes from XFF using TRUSTED_PROXY_HOPS.
- Seeded comped clients: Northside Dental (Growth) and Brightline Bikes (Starter, at its chat limit).
- Carry-over fixes: /report/sample redirects; API responses are Cache-Control: no-store.

## Backlog
- P1 (Phase 3): Stripe plans, embeddable chatbot, public demo, per-client model choice.
- P2 (Phase 4): email drafter, review replies, lead follow-up sequences via Resend; lead notification emails.

## Phase 4 — Email drafter, review replies, lead follow-ups (2026-10-29)
- Portal → Tools (Growth/Pro; Starter/no plan locked with "Available on Growth and Pro" + Upgrade): brand voice (description, tone, sign-off, avoid list) + shared model picker.
- Email reply drafter (4 intents) and review reply writer (1–5 stars, 4 platforms): editable output, Copy/Regenerate, last-20 history; prompts forbid AI self-reference/invented facts, avoid-list and sign-off enforced with a post-check retry.
- Follow-up sequences: 1–4 steps, delays relative to previous send, "Write it for me", {first_name}/{company}, On/Off, manual + chatbot auto-enrol, dedupe/invalid copy, Send test to me, per-step status with Resend message id, unsubscribe page, Replied/Stop, pause on Off/Inactive/suspended, Failed + one retry, monthly caps (1,000/10,000) + admin override.
- Persistent Mongo scheduler (15s poll, atomic claim, graceful shutdown, idempotency key) — verified exactly-once across restart.
- Email via Emergent-managed Resend (from_name "Fieldwork", Reply-To = client email, safety gate on every send).
- Seed: Northside voice + "New-patient follow-up" (Off); new Pro client Juniper & Fern (delivered+juniper@resend.dev).

## Backlog
- P1: delivery/bounce events from Resend shown per step; per-client sending name
- P2: shadcn Select for tone; per-tick cap caching in scheduler

## Phase 5: white-label, no long dashes, footer credit, domain + SEO (2026-10-29)
- index.html clean (no third-party scripts), local WebP images, self-hosted fonts, favicon set + site.webmanifest.
- PUBLIC_BASE_URL drives widget snippet/script/test page, email + unsubscribe links, Stripe URLs, Google redirect, canonical/OG/sitemap. Production: https://fieldworkopsdesk.com (see memory/domain_setup.md).
- Optional direct Google OAuth (GOOGLE_CLIENT_ID/SECRET) and direct Resend (RESEND_API_KEY/EMAIL_FROM_ADDRESS); managed fallbacks unchanged.
- No em/en dashes in user-facing copy; NO_DASH_RULE in all prompts + core.undash post-processor; stored content cleaned at startup.
- Footer credit "Designed by Mo Studio" (print-hidden).
- /type hidden noindex specimen (Zodiak, Boska, Gambarino, Clash Display).
- SEO: per-route head from src/seo/routes.json, server-injected (dev middleware) + prerendered at build (scripts/prerender.js); robots.txt, sitemap.xml, JSON-LD (Organization+ProfessionalService, WebSite, BreadcrumbList, Service ItemList); private routes noindex; branded OG images rendered from frontend/og/template.html (python3 frontend/og/render.py).
- Perf: code-split portal/admin/tools, lazy images with width/height, preloaded fonts, /api/auth/session (no 401 console noise).

## Backlog
- P1: fill LEGAL placeholders in frontend/src/lib/config.js; connect fieldworkopsdesk.com
- P1: true SSR/prerendered body content for better mobile LCP
- P2: Resend delivery events per step; per-client sending name

## 2026-10-29 Gambarino live + Phase 6
- Gambarino Regular live headline font (weight 400, font-synthesis none, upright vermilion emphasis since no italic exists); OG images re-rendered; /type marks Gambarino live.
- Booking: CAL_LINK in frontend/src/lib/config.js; BookCall opens BookingModal (Radix dialog) with the Cal.com inline embed, loaded on first click, themed via Cal ui cssVarsPerTheme. Contact page has a CTA block only.
- Legal: /privacy, /terms (copy in src/lib/legalText.js, placeholders in LEGAL in src/lib/config.js), footer + signup links, sitemap. Stripe checkout adds terms consent only on the non-managed-payments path.
- Stripe: product descriptions + statement descriptor FIELDWORK, portal plan switching with fixed quantity (stripe_bootstrap.py idempotent; BYOK via STRIPE_API_KEY, DIY tax, admin Stripe panel with Live/Test badge and re-sync).

## 2026-10-29 Phase 7: email+password only, password reset, headline leading
- Google sign-in removed (frontend button/callback, backend managed exchange + direct OAuth routes, env). 1 legacy Google-only account (design@mozeid.com) kept; admin client detail has "Set temporary password".
- Forgot/reset password: backend/password_reset.py (hashed single-use 1h tokens, newer supersedes older, 5 per email/IP per 15 min, sessions revoked via token_version in JWT), pages /forgot-password and /reset-password (noindex), email "Reset your Fieldwork password" through mailer (managed service now; direct Resend when RESEND_API_KEY + EMAIL_FROM_ADDRESS set).
- Headline line-height raised site-wide (1.07 large / 1.12 others), OG images re-rendered.


## 2026-10-29 Phase 8 Part A: per-tool billing + 14-day free trial
- Plans removed. 12-tool catalog (backend/tool_catalog.py), 4 built and visible: Website Chatbot $900+$79, Email Reply Drafter $300+$29, Review Replies $600+$39, Lead Follow-up $1,200+$79. Stripe product per tool (metadata fieldwork_tool), one subscription per tool, setup on the first invoice, 15% bundle coupon on monthly only with 3+ paid tools, cancel at period end and resume, payment issue locks one tool, admin Comp/Revoke, seed migration to comped entitlements.
- Honest menu: /pricing and /automations show only built tools with "Get started".
- Free trial: email verification starts 14 days of every built tool on one shared clock. Caps per tool, meters, banner, one trial per normalised email, 3-day reminder, expiry lock, admin Extend 7 days and a test "set days left". "Start free trial" CTAs on Home, Pricing, /automations and the header.
- Tested: iterations 14, 15 and 16 (all pass).
- Next: Part B (Quote Generator, Client Onboarding Docs, Invoice Chaser, Business Profile with logo). See /app/memory/phase8_handoff.md.


## 2026-10-30 Phase 8 Part B: Business Profile + 3 new tools
- Business Profile with logo upload (Object Storage), client-branded customer emails and PDFs.
- Quote Generator: rate card, drafts priced only from the rate card (custom lines flagged), exact totals, branded /q page (view, accept with name and IP, decline), PDF, reminders at 3 and 7 days.
- Invoice Chaser: manual or CSV import, a 5-step reminder schedule in the client's voice on the shared scheduler, Paid/Pause/Dispute/"I've already paid" stops, aging dashboard, PDF attach.
- Client Onboarding Docs: generated welcome pack and intake form (blanks never invented, must be filled before sending), templates, branded /onboard page with a validated form, Sent/Opened/Completed, PDF, reminders at 2 and 5 days.
- Admin test timing (days become minutes). An append-only trial usage ledger. Northside seeds. All 7 tools are on the menu and Pricing.
- Tested: iteration 17 (plus fixes).

## 2026-10-30 Phase 9: Appointment Reminders, CRM Data Entry, Weekly Ops Report
- Appointment Reminders: ICS feed sync (recurrence, timezone, EXDATE; moved and removed events handled), manual and CSV entry, 1-3 reminders on the shared scheduler, public Confirm and Reschedule pages, business timezone in the profile, an admin test ICS fixture.
- CRM Data Entry: values the model extracts are checked against the source text, a contact list with search, filters, CSV export and duplicate handling, and HubSpot/Pipedrive sync with encrypted tokens. Sync is tested only against mocked HTTP.
- Weekly Ops Report: deterministic Mon-Sun metrics, week-over-week change and estimated hours saved; the model writes only the summary. Sent Monday 08:00 local, once per week. Preview, archive, recipients, and your own numbers by CSV upload or link.
- Social Scheduler removed (11 tools). Northside Phase 9 seeds. Tested in iteration 18 plus fixes (cancel resurrection, private-address URL blocking, greeting names).

## 2026-10-30 Phase 10: Google Workspace SMTP + IMAP + Support Triage
- SMTP mailer (aiosmtplib, STARTTLS 587) becomes the top-priority mailer once the Secrets are set. Daily cap 1,800, applied by priority (bulk, reminders, auth); over the cap, sends wait until the next day. Admin email status card with an 80% warning; falls back if the login fails.
- IMAP reader (imaplib SSL 993, every 2 minutes, runs each message once): handles bounces, Gmail forwarding confirmations, support+tag routing and Gmail labels.
- Support Triage tool: categories, grounded drafts, dashboard, gated Send reply, urgent alerts, 08:00 digest, admin RFC822 inject.
- Ops report trial usage now recorded only after a successful send.
- /app/memory/email_setup.md written. SMTP/IMAP tested with mocks only until the user adds credentials. Iteration 19: 49/49 backend and full frontend pass.


## Phase 14: Public FAQ (2026-10)
- /faq "Questions, answered": 8 sections, 48 questions, 11 tool entries (what it does, how it connects, what you still do, trial caps, price).
- Copy source: frontend/src/content/faq.json; live tokens filled from GET /api/tools/catalog and new GET /api/tools/pricing-rules (bundle %, min, trial days, trial caps, monthly limits).
- Search with exact empty state, accessible accordion, #slug deep links, FAQPage JSON-LD + SSR meta via plugins/seo/head.js (prices fall back to plain wording in static JSON-LD), sitemap, /og/faq.png.
- Links: header/footer nav, footer FAQ line, pricing note + per-tool "How it connects", portal Billing tool cards, "Questions first? Read the FAQ" beside every BookCall and in booking modal footer.
- Pricing route meta description/title no longer quotes old $49/$149/$399 plans.
- Backlog: /og/pricing.png still shows old plan prices; Pricing RULES copy hardcodes 15%.

## Live checkout incident (2026-10-30)
- www.fieldworkopsdesk.com served the app but CORS rejected it: CORS now accepts www/bare twins; frontend redirects www to the API host.
- Stripe errors in checkout no longer 500: logged with Stripe's reason + request id, stored as last_checkout_error (admin Stripe card), client gets a specific message. Global JSON 500 handler with ref id. Missing/foreign-mode Stripe customer is recreated.
- Admin "Run checkout check" (POST /api/admin/stripe/checkout-check): dry-run of prices, customer, session (+coupon), then expire/delete. Nothing charged.
- Automation menu during trial: "Open the tool" + "Buy it now"; billing card button reads "Buy now" during trial.

## Phase 15: Admin free access (2026-10-30)
- user.free_access {slug: {until|null, by, at}}; tool_active/in_trial honour it (paid limits, no trial caps); legacy comp counted as lifetime.
- Admin endpoints GET/PUT/POST /api/admin/clients/{cid}/free-access[/slug|/all]; free_access_log audit; Stripe never touched; data kept when off.
- Client billing status "included" with "Included, no end date"/"Included until {date}", no button; ToolGate, Automation menu and active-tool counts include free access.

## Phase 16: Unified admin Leads (2026-10-30)
- backend/leads.py: touchpoints collection (source signup/audit_started/audit/demo/contact/booking, email or anonymous browser_id, url, detail) + lead_meta (status, notes) keyed by email. record() never raises.
- Capture: register + admin-created clients, POST /api/audit/attempt on each audit step (and at submit, before generation), audit after report, /api/demo, /api/contact, POST /api/leads/calcom (HMAC if CALCOM_WEBHOOK_SECRET). Calculator mailto intentionally not captured.
- X-Fw-Browser header (localStorage fw-bid) links anonymous attempts to a later email. Idempotent startup backfill of users, leads, demo_runs.
- Admin /api/admin/leads (people, anonymous, export.csv, person/{email} GET/PUT); overview Leads = unique emails; cleanup counts touchpoints/lead_meta.
- Privacy wording change pending orchestrator decision (unfinished audits, demo URLs, browser id).

## Phase 17: Brand kit (2026-10-31)
- scripts/build_brand_kit.py renders 73 files from the real fonts (HarfBuzz-shaped outlines, same geometry in SVG and PNG): logos (wordmark +/- OPS DESK, mark; ink/paper/vermilion; SVG + 1x/2x/4x), icons/favicons/avatars, 5 social banners + safe-area guides, OG copies, colour sheet/JSON/CSS, type sheet + font links, 7-page guidelines PDF, Gmail signature (public logo at /email/fieldwork-signature@2x.png).
- backend/brand.py admin-only manifest/file/zip endpoints + revocable 7-day ZIP share links (brand_shares). Frontend AdminBrand.jsx at /admin/brand.

## Live inbox fix (2026-10-31)
- inbound.py scans INBOX by date (14 days), not UNSEEN; picks unread or plus-tag mail via header-only FETCH; per-message claims in inbound_seen (replica-safe); routes recorded; reprocess retries ignored/unmatched incl. Unmatched label.
- Owner may forward from hello@ into drafts/reviews/leads, and into support when the subject is a manual forward (Fwd:/Fw:); our own outgoing mail carries X-Fieldwork-Mail: 1 and stays ignored.
- Admin email card: Inbox reading status, last check, last error, 24h counts per route, "Check inbox now" (POST /api/admin/inbound/check?reprocess=true).
- Footer credit: "Managed by Mo Studio".

## Data-safety incident and fixes (2026-10-31)
- Cause: live client design@mozeid.com (Demo LLC) was removed when an admin ran Admin > Production cleanup. Most likely the old full reset, which hard-deleted every non-owner user and their data. No in-app copy exists.
- Cleanup now removes only explicitly marked test data (fixed seed-email list, is_test, created_env != production). Real-looking accounts are always kept (verified, signed in, trial, free access, paid tool, payment, lead touchpoint). The dry run lists accounts to remove and accounts kept. The full reset is preview only (403 in production).
- All removals are soft: `trash` collection with a 30-day TTL, a Restore button in the Cleanup panel and Look up account, and `safety_log` entries (admin, time, mode, emails).
- The startup safeguard only disables the fixed seed list. Admin Clients shows DISABLED or PAUSED badges. Login has a distinct disabled-account message.
- Admin: Look up account (status, last login, trash, last reset result, Send password reset with the real result, Restore), Send test email with the last send error, and a Data safety card (append-only `deploy_log` of counts per server start, drops highlighted).
- Users are stamped with created_env and last_login_at.
- Tests: backend/tests/test_cleanup_scratch.py and test_phase20_data_safety.py (30 pass). Test report: iteration_27.

## Backlog

## Phase 18: Admin KPI dashboard (2026-11-01)
- Admin > KPIs (/admin/kpis): period picker (7d, 30d default, 90d, this month, all time) with comparisons vs the previous equal period and sparklines. Sections: Growth (visits, new leads, audits started/completed/rate, demo runs, sign-ups, verified, booked calls, lead sources), Funnel, Sales (Sales strip rules), Tools (11 rows), Operations health (vermilion alert cards with fix links to /admin#email or /admin#stripe).
- Backend kpis.py: GET /api/admin/kpis, GET /api/admin/kpis.csv, public POST /api/visit (cookie-less daily page-load counter, bots, signed-in users and private paths skipped). Aggregates are cached for 5 min (refresh=true rebuilds). Excluded: admin, own-domain, disabled, is_test, and in prod non-production accounts. Production counts livemode payments only.
- New counters: events.py (kpi_events: checkout_error, cap_hit, ai_fail, bounce; mail_stats daily sent/failed). Payments ledger adds kind failed and cancel.
- Tests: backend/tests/test_phase18_kpis.py (39 pass). Test report: iteration_28.
- Privacy: approved visit-count line added under "Basic technical data" in /privacy (effective date unchanged).

## Brand voice everywhere (2026-11-01)
- tools.py now has shared helpers: signoff_of, voice_brief, voiced_json (one retry on avoid-list words or AI mentions, then the words are removed) and scrub_words.
- Support Triage, Onboarding packs, Invoice Chaser writer and Appointment reminder writer all go through voiced_json and keep their own task rules. Sign-off order: signoff, then business name, then first name, then "The {company} team".
- Quotes: new voiced cover note (`message`, editable in the editor, stored on new drafts with `signoff`). It never sees prices, and any digits or currency in it are rejected. Lines, totals and terms stay deterministic, and old quotes keep the old email copy.
- Chatbot: new bots take their tone from brand_voice (Warm/Playful map to Friendly). Bots with no saved tone get a read-time default only. Replies retry once, then avoid-list words are removed. A note sits under the tone select.
- Save toast and "where it applies" line updated. No FAQ answer mentioned brand voice, so none needed changing.
- Prod data impact: none (no migrations, no startup writes, nothing overwritten).
- Tests: backend/tests/test_brand_voice_everywhere.py (9 pass).

## Chatbot leads follow the auto-enroll switch (2026-11-01)
- connect._enroll: chatbot leads obey connect_settings.auto_enroll like the other sources. When it's off, new chatbot leads are saved as "Not enrolled" with the reason "Automatic follow-ups are off". Existing leads are never changed.
- New POST /api/portal/connect/leads/{lid}/enroll for manual enroll from a lead row. It works with the switch off and still refuses duplicates, unsubscribed or stopped people, and leads over the trial cap.
- ConnectOut adds sequence_name and chatbot_leads (on/off/no_sequence). The "Chatbot leads: ..." line shows on the Lead connector panel and the Chatbot page, with links to /portal/tools/follow-ups(#auto-follow-ups).
- Catalog point and Follow-ups page copy updated. Prod data impact: none.
- Tests: backend/tests/test_chatbot_leads_switch.py (6 pass).

## American English sweep (2026-11-02)
- About 75 user-visible copy fixes across public pages, the portal, admin, FAQ, Privacy, Terms, toasts, emails and the brand kit. The kit was rebuilt: the colours/ folder is now colors/, with the color sheet, JSON and CSS. The existing share link serves the new ZIP.
- AI output: core.US_RULE is added to every model call (tools.llm, chatbot.answer, audit), plus core.us_spelling, a safe-list normalizer applied to AI output only.
- Read-compatible values: the Intent value "Apologize" is new and "Apologise" is still accepted. Appointment status "Cancelled" stays stored and is shown as "Canceled" (Ui.statusLabel). Checkout cancel_url now says canceled and Billing accepts both. The FAQ slug after-cancelling is kept so links don't break.
- Pending root approval: the Support Triage catalog summary still says "summarised", because sync_catalog copies tool summaries into db.catalog on every start.
- Tests: backend/tests/test_us_english.py (3 pass). Prod data impact: none.


## Inbound unmatched-mail review (2026-11-02)
- Only support+/leads+/drafts+/reviews+ mail with an unknown or revoked tag (or a known tag whose tool is off) counts as unmatched. Plain hello@/support@ mail, Google system mail, bounces and our own non-forwarded hello@ mail are skipped.
- Admin Overview "Unmatched mail" (/admin#unmatched): Assign to client and route (runs the normal tool path with caps), Dismiss and Dismiss all from tag. Both are logged to safety_log. New items store their body so they can be filed. The KPI alert shows "N forwarded emails need review."
- backend/unmatched.py; tests/test_unmatched_review.py (13). Report iteration_29.

## Truthful-claims review (2026-11-02, preview only, awaiting root approval)
- Services cards (CRM, Automation, Assistants, Strategy, Process, Content), Home hero/quote/benchmarks, About fact 03, How we work rules and step 04, Contact reply time (now two business days everywhere), ROI copy, "Est. saving" labels, SEO descriptions and JSON-LD, audit prompt (Fieldwork offering list, no third-party integration claims), sample report v2 (additive insert).
- Flags pending: team bio, DFY pricing bullets, discovery call, OG image /og/automations.png.

## Phase 19 CRM CSV import (2026-11-02)
- crm_import.py + CrmImport.jsx; iteration_30 at 100%. Fixes: phone dedupe on digits only, PK header, duplicate header names, body limit. Tests: 8.

## Phase 20 Admin deletes (2026-11-02)
- admin_delete.py: client delete preview and delete (typed email, soft delete to the 30-day trash, permanent delete with "PERMANENTLY DELETE" and anonymized payments, blocked while paid Stripe subscriptions are active, owner protected), lead delete single/bulk/anonymous, single timeline entry delete, messages (single, thread, bulk threads, contact form tab), trash batches restore/purge. Restore keeps any conflicts in the trash.
- The deploy drop check subtracts intentional deletions (safety_log watch). UI: AdminDelete.jsx (Confirm, DeleteClient, TrashPanel), AdminLeadsView, Admin Messages. Tests: test_phase20_admin_delete.py (12). Report iteration_31.

## Phase 21 Admin pricing (2026-11-02)
- pricing.py: db.pricing is the source of truth (seeded only where missing, reloaded every 60s), preview/apply/scheduled/cancel. Stripe changes are all or nothing: new Price with the transferred lookup key and the old one archived, a new coupon per discount change, Subscription Schedules for "move at next renewal" (notice 30 to 90 days, to match the Terms). Notice emails, db.price_changes, pricing_history.
- billing.apply_sub records monthly_amount and coupon. Billing shows "Your price" and any scheduled change. MRR uses each client's own amount. Tests: test_phase21_pricing.py (7, test-mode Stripe). Report iteration_32.

## Backlog / next
- Root approval of the truthful-claims table, then publish.
- Outdated early test suites (phase3/phase8 billing, test_stripe_byok, test_sitemap list) need refreshing.

## Truthful-claims approved (2026-11-02)
- Root approved. Strategy and Process Optimization services removed (four service lines now). About page rewritten from the founder's 17 years in operations, with no team claims. OG images for automations and services redrawn (scripts/og_redraw.py). Ready for a single republish of everything.

## Phase 22 ROI calculator and full-site review (2026-11-02)
- ROI tool picker uses live stored prices and multi-tool discount; "monthly fee" wording; empty and cost-more-than-save states; tools kept in share link (tools=) and passed to audit as interest list (interest_tools).
- Site review fixes: FAQ CTA text, FAQ meta length, admin prod-cleanup 404, stale plan wording, stale tests (phase 3/8, sitemap) updated.
- Terms/Privacy per-tool billing wording; "we" instead of "our team"; sample report v3 (additive).

## Phase 23 Pre-rendered HTML, phone, homepage contact (2026-11-02)
- scripts/ssr-lib.js + src/ssr.jsx: esbuild + react-dom/static render of every public route at build (scripts/prerender.js, fails build loudly); preview dev middleware serves the same SSR body and real 404s.
- src/index.js hydrates only when #root data-route matches the path; window.__FW_DATA__ preloads catalog/pricing (src/lib/preload.js).
- Production host: static files behind Cloudflare; route files served; unknown paths fall back to index.html with 200 (404.html shipped, host behavior to verify after Republish).
- Phone (908) 300-7491 in header, hero, footer, Contact, homepage contact form (form "home", company optional), Organization JSON-LD, FAQ.
- Images: unique per page (ledgers.webp About, filing.webp Home closing); team.webp removed.
- Tests: tests/test_phase23_prerender.py; scripts/check-hydration.js (jsdom, production build).

## First-paint fix (2026-11-05)
- Cause 1 (prod + preview): react-dom prerender outlined large Suspense content (progressiveChunkSize ~12KB), so the page body was streamed after the footer and swapped in by script, giving a footer shift (CLS ~0.2). Fixed with progressiveChunkSize max + build fails if out-of-order markup appears.
- Cause 2 (preview only): dev CSS is injected by JS, so pre-rendered markup painted unstyled. Dev middleware now hides #root until index.js runs (4s CSS fallback); production unaffected.
- Also: header auth link space reserved while session loads; metric-matched font fallbacks (Gambarino 104%, Schibsted 103.8%).
- Filmstrips: /app/test_reports/filmstrip (before_*, after_*).

## Phase 24 Invoice Chaser safety and control (2026-11-05)
- Confirmation before chasing (Start chasing / Save without chasing), CSV batch summary before import, resume shows its plan first
- Reminder times at the client's send hour in the business timezone; legacy queued reminders never move earlier
- Rendered step previews and Send me a test (not counted)
- Customer reply via chaser+<tag>@ pauses the invoice, notifies the client and forwards the reply; auto-replies ignored
- Per-address unsubscribe (/stop-reminders/<token>), bounce pause, Pause all / Resume all, FAQ updated
- Tests: backend/tests/test_phase24_chaser_safety.py, test_phase24_ta_public.py (21 passed), report iteration_35.json
- Open: Appointment Reminders and Lead Follow-up gaps reported to the user, not changed

## Phase 25 Reply stop and confirmations for Lead Follow-up and Appointment Reminders (2026-11-05)
- Lead Follow-up: replies via followup+<tag>@ stop the sequence (Replied, reply shown, forwarded, notice); auto-replies ignored; Mark replied kept
- Lead Follow-up: confirm before manual add or Enroll in follow-ups (Start follow-ups / Add without follow-ups, "Not started" leads can start later); auto-enroll label says emails go out on their own; per-step preview and test; times in client timezone
- Appointment Reminders: replies via remind+<tag>@ pause that appointment (Customer replied); confirm before manual add and CSV import (Schedule reminders / Save without reminders); one-time calendar connect confirmation; bounce stop kept
- Shared backend/replies.py used by Invoice Chaser, Lead Follow-up and Appointment Reminders
- FAQ, catalog points and chatbot knowledge updated
- Tests: backend/tests/test_phase25_reply_stop.py and test_phase25_ta_confirm.py (27 passed), report iteration_36.json

## Phase 26 Appointment Reminders automation (2026-11-06)
- Status bar (Reminders on / off / No calendar connected), Needs customer email badge, count and filter, guest tip, per-row reminder plan
- Cal.com and Calendly booking webhooks per client (private URL + signing secret, created/rescheduled/canceled, signature checked, deduped against calendar sync), one-time confirmation, Calendly paid-plan note
- Connect Google Calendar (read-only OAuth, owner's Google Cloud app), hidden until GOOGLE_CALENDAR_CLIENT_ID and GOOGLE_CALENDAR_CLIENT_SECRET are set; tokens encrypted, revoked and deleted on disconnect; guide at /app/memory/google_calendar_setup.md
- Embed/public Google URLs rejected with guidance; Workspace admin steps in help; FAQ and catalog updated
- Tests: backend/tests/test_phase26_appointments_auto.py (+ testing agent's live webhook tests), report iteration_37.json

- 2026-11-06: Privacy "Google Calendar data" section added (approved wording, date unchanged); Google credentials set, button live in preview; scopes openid, userinfo.email, calendar.readonly

## Phase 26b (2026-11-06)
- Calendly easy setup: paste a personal access token; we create the user-scope webhook (invitee.created/canceled), store the token encrypted, and delete the webhook on disconnect. Paid-plan claims removed (webhooks are on all Calendly plans since 2026-11-03)
- Google reconnect: status bar "Needs reconnecting", one email plus at most one reminder after 3 days, single-use same-account reconnect link, KPI health metric google_reconnect
- Tests: backend/tests/test_phase26b_calendly_reconnect.py (mocked Calendly and Google), report iteration_38.json

## Phase 27 Portal Overview reflects enabled tools (2026-11-09)
- New GET /api/portal/overview (backend/overview.py): client-only and client-isolated. It uses the same access check as the tools (paid, free access, trial) and returns per-tool cards (Running or Needs setup, next step, deep link, real numbers for the last 30 days), alerts, and a savings estimate (actions in the last 30 days x the fixed minutes per action also used by the Weekly Ops Report), plus the tools the client does not have.
- The Overview UI (components/app/OverviewTools.jsx) shows a summary line with alerts, the savings estimate with a "How we estimate" panel, Your tools cards, and a More tools row. Legacy totals, chart, custom automations and Projects show only when they have data.
- Stale-logic fixes: header "N tools active" now comes from the backend tools_on, which also counts trial tools. Weekly Ops Report scheduler now includes clients with only free access (it skipped them before). Automation menu copy mentions free access. Catalog cards have anchors. Appointments #appt-calendar deep link scrolls into view.
- Tests: tests/test_phase27_overview.py (8), test_phase27_overview_demo.py (5, by the testing agent). Screenshots: /app/test_reports/phase27.
- Backlog: optional hourly cost in the business profile to turn hours into dollars; an "N tools active" figure in the admin client view that includes trial.

## Phase 28 Prospect pitch decks (2026-11-12)
- Admin > Pitch decks (/admin/decks): prospect inputs, a tool picker with per-tool tasks, minutes and automation share prefilled from industry presets (backend/deck_math.py PRESETS), and a live preview (POST /api/admin/decks/preview).
- Generate (POST /api/admin/decks) builds 13 slides from one layout spec (backend/deck_render.py). The PPTX uses python-pptx with native line and column charts and Georgia/Arial. The PDF uses reportlab with the real brand fonts (TTFs in backend/assets/fonts, converted from the site's woff2). Both files are stored in Emergent object storage, with history, Duplicate and edit, Delete to the 30-day trash, and a 30-day revocable share link (/api/decks/s/{token}/{pdf|pptx}).
- Math: ROI calculator formula per tool, stored prices, bundle discount, setup plus first month in month 1. When savings don't beat the fee the deck warns and makes no payback claim.
- Example decks: POST /api/admin/decks/examples (idempotent; landscaping and dental).
- Tests: tests/test_phase28_decks.py (9), test_phase28_decks_extra.py (12). Slide PNGs in /app/test_reports/phase28/slides.

## Phase 29 + 29b Visitor feedback and free self-setup (2026-11-13)
- Audit validation: shared rules (lib/auditRules.js) give inline errors and block Next. The server's /api/audit 422 returns {fields:[{field,message}]}, and the report step shows a FixPanel with "Fix this on step N". The timeout copy only appears for real timeouts (502/503/504/network). Deck builder inputs show inline errors.
- Report "What it would cost" (report_costs.py, computed at read time from stored prices): self-setup by default (free) or done-for-you, monthly with the bundle discount, payback in weeks, net first year, and honest no-payback copy. Sample report is now version 5.
- Portal Overview: "Your 30-day plan" from the latest audit linked by email (top 3 tools, next step, audit savings, report link), or "Start here" (top 3 paid tools across clients, else a default set) with an audit link. The rest are ordered Running, then Needs setup.
- 29b: self-setup is free. The old setup price is the optional "Done-for-you setup". Checkout offers the choice (billing CheckoutIn.setup self|dfy); dfy, or buying it later (POST /api/billing/tools/{slug}/setup-checkout, one-time payment), creates a setup_requests record (unique by session_id), emails the client the booking link (/contact#book) and emails OWNER_ADMIN_EMAIL. Admin > Setup requests has statuses Not started/Scheduled/Done and notes. Status shows on the tool page (SetupStatusBar), Overview and Billing. The ROI calculator, report, pitch decks (client/fieldwork/both with a comparison slide) and all copy follow the choice.
- Tests: test_phase29_audit_costs_plan.py (15), test_phase29b_setup_choice.py (9, test-mode Stripe), test_phase29_live_review.py (7, by the testing agent).
- 29c: done-for-you scope copy. One source: tool_catalog.DFY_ANALOGY and DFY_STEPS (copied in frontend lib/dfy.js, kept in sync by a test). Shown on Pricing (setup choice), FAQ ("What does done-for-you setup include?" and "Is there an upfront fee?"), the Billing checkout option, the setup confirmation email, and the deck comparison slide. One line added to the Terms billing section, effective date unchanged. Both example decks regenerated on their existing share tokens. Booking link unchanged (/contact#book). Tests: test_phase29c_dfy_copy.py (7).
- Phase 30 (Support Triage guided replies + inbox actions): triage_actions.py (rewrite from notes, fill To confirm answers, needs-reply, reply rules per category, bulk close/undo/reopen/delete, client trash + restore via db.trash TTL 30 days, one-time tidy up). triage.py: auto_reason (No reply needed for DMARC/reports, no-reply/newsletter senders, marketing footers, list headers, Fieldwork digests), rules in classify, confirm_anyway on reply, default list hides No reply needed. Frontend components/app/triage/*. Tests: tests/test_phase30_triage_guided.py (9). Run it separately from test_phase10_triage_api.py, whose cleanup deletes Northside source:test messages.
- Phase 31 (Support Triage threads): triage_thread.py (thread_of incl. legacy "Sent (copy saved before thread view)", marker_of Sent/Not delivered/New reply, reply_headers to the latest customer message, match_thread by In-Reply-To > References > same sender + Re: subject, attach_answer (Open + new draft + forwarded copy, out-of-office joins without reopening, dedupe via triage_answers), bounce_reply with plain reasons and client notice). Replies BCC the client and use Reply-To support+<tag>@. Mailer: bcc support (SMTP recipients, Resend bcc, managed sends a separate copy) and a preview-only capture stub (all recipients @capture.fieldwork.test are stored in db.mail_capture, local part fail* raises). Tests: tests/test_phase31_triage_threads.py (11) + test_phase31_threads_edge_iter43.py (6).
- Chatbot hardening (Nov 19): llm_json.py (first_json takes the first valid object, leaked() detects fences, nested JSON or format talk) used by chatbot, voiced_json, CRM, quotes, ops report, audit, sequence steps. Chatbot answer(): one internal retry, then a safe fallback line, attempts never joined, contradiction check + resolve. Crawl: homepage first, priority paths, sitemap, 30 pages, 12k chars, site order kept; daily refresh (chatbot_loop/recrawl_due, crawl_attempt_at, crawl_error); portal Refresh button + page list + last read. Usage: new conversations are inserted after a good answer with counted True, and fallback-only ones count False; chats_used ignores counted False (old docs still count). Tests: tests/test_chatbot_hardening.py (8), manual eval tests/manual_chatbot_mozeid_eval.py.
- Phase 32 (Support Triage New email): triage_compose.py. Drafts in triage_drafts (autosave). /ai draft (voiced_json, hardened parsing, {first_name}). /preview renders per recipient with statuses ok, invalid or unsubscribed. /drafts/{id}/test sends "[Test] " to the client and is not counted. /drafts/{id}/send is claimed atomically, then a background run paced at 0.4s, idempotent per draft and address via triage_send_log, and resumed on restart. One outbound triage_msgs conversation per recipient (outbound True, thread with the sent entry) so answers and bounces thread. Multi sends get an unsubscribe link and List-Unsubscribe (triage_unsub_links tu_ tokens and per-client triage_unsubs) plus one Copy to the client. One-to-one sends BCC the client. /contacts reads crm_records (CRM Data Entry only). Frontend: components/app/triage/compose/*, TriageDrafts. Tests: tests/test_phase32_triage_compose.py (10).
