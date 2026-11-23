# Requirements: Fieldwork

## Core Value
Fieldwork is an operations-automation firm for small and mid-sized businesses that productizes what consultancies (e.g. pineywoods.co) sell by the hour. A prospect gets a free, instant, numbers-backed automation audit and live ROI calculator. Clients get a portal that proves value monthly. Self-serve tools (embeddable website chatbot, email reply drafter, review reply writer, lead follow-up emails) are switched on by subscription. Done-for-you custom work is requested from a menu and delivered by the Fieldwork team.

Brand voice: human, plain-spoken and confident. **Nothing on the site may say or imply that the site was built or written by AI or by Emergent.** No "Made with Emergent" badge. The product talks about "automation", "assistants" and "tools". Generic "AI-powered ✨" marketing language is banned.

**Production data rule (user, standing):** no code change, migration, startup task, backfill, cleanup or republish may delete, remove, overwrite or reset production data. Startup/migrations are additive only. Any unavoidable data change is flagged to the user first, with a dry run and a 30-day restore. Every builder report states "Prod data impact".

## Personas & Roles
- **Visitor / Prospect**: an SMB owner or ops lead. Runs the audit, uses the ROI calculator, tries the chatbot demo, books a consultation. No login.
- **Client**: a logged-in business account. Sees the portal (projects, automations, savings, invoices, messages), requests done-for-you automations, subscribes to and configures self-serve tools, and picks which model powers its tools.
- **Admin (Fieldwork team)**: manages leads, audits, clients, projects, savings figures, automation requests, the automation catalog and messages. Can suspend any client's tools.

## Features
| id | feature | persona | phase |
|---|---|---|---|
| F-1 | Editorial marketing site: home, services (6 service lines mirroring and improving the competitor: strategy, automation, assistants/agents, process optimization, content, CRM integration), how we work, pricing, about, contact | Visitor | 1 |
| F-2 | Instant Automation Audit: optional website URL + 8–10 question operations questionnaire → generated report with opportunities, hours/week saved, $/year saved (math shown), prioritized roadmap | Visitor | 1 |
| F-3 | Audit model picker: Claude Sonnet 5.5, GPT 5.5 or Gemini 3.1 Pro | Visitor/Client | 1 |
| F-4 | Shareable audit report page + email capture to view/save it | Visitor | 1 |
| F-5 | Live ROI calculator (sliders: team size, hourly cost, task volume, minutes per task, automation %), showing hours/week, $/year and payback months | Visitor | 1 |
| F-6 | Book a consultation / contact form → lead stored | Visitor | 1 |
| F-7 | Accounts: email+password only (Google sign-in removed at user request) | Client/Admin | 2 |
| F-8 | Client portal: projects + status, active automations, hours/$ saved counter, invoices list, messages with team | Client | 2 |
| F-9 | Done-for-you automation menu (catalog cards with setup + monthly price, expected savings, "Request this") | Client/Visitor | 2 |
| F-10 | Admin panel: leads, audits, clients, projects, savings entries, automation requests, catalog editor, messages | Admin | 2 |
| F-11 | Stripe subscriptions for self-serve plans (Starter/Growth/Pro) | Client | 3 |
| F-12 | Embeddable website chatbot: trained from the client's site URL + custom FAQs, one-line snippet, served from our servers | Client | 3 |
| F-13 | Chatbot control: domain lock, monthly chat limits per plan, auto-disable on unpaid/cancelled, admin kill switch | Client/Admin | 3 |
| F-14 | Try-it-now chatbot demo on the public site (paste URL → a live bot that answers about that business) | Visitor | 3 |
| F-15 | Email reply drafter (paste customer email → reply in brand voice) | Client | 4 |
| F-16 | Review reply writer (paste review → on-brand reply) | Client | 4 |
| F-17 | Automated lead follow-up email sequences (chatbot/website leads → scheduled emails via Resend) | Client | 4 |
| F-18 | Per-client model choice (Claude Sonnet 5.5 / GPT 5.5 / Gemini 3.1 Pro) for all self-serve tools | Client | 3 |
| F-19 | Cal.com booking (https://cal.com/mo-zeid-v74v2w/20min), opened only from "Book a 20-minute discovery call" CTAs in a themed modal | Visitor | 6 |
| F-20 | Privacy Policy + Terms of Service pages (standard, user-reviewed, business details as placeholders until provided) | Visitor | 6 |

## Phases
- **Phase 1**: Public site + lead engine → F-1, F-2, F-3, F-4, F-5, F-6. [requirement](phase1/requirement.md) · [journeys](phase1/journeys.md)
- **Phase 2**: Accounts, client portal, automation menu, admin panel → F-7, F-8, F-9, F-10. [requirement](phase2/requirement.md) · [journeys](phase2/journeys.md)
- **Phase 3**: Stripe plans + embeddable chatbot + public demo + model choice → F-11, F-12, F-13, F-14, F-18. [requirement](phase3/requirement.md) · [journeys](phase3/journeys.md)
- **Phase 4**: Email drafter, review replies, lead follow-up sequences → F-15, F-16, F-17. [requirement](phase4/requirement.md) · [journeys](phase4/journeys.md)
- **Phase 5-7**: White-label, SEO, fonts, Cal.com, legal, direct Stripe, email-only auth + password reset.
- **Phase 8**: Plans replaced by 12 standalone tools (setup + monthly, 15% off monthly at 3+ active tools); honest menu; Quote Generator, Client Onboarding Docs, Invoice Chaser. [requirement](phase8/requirement.md) · [journeys](phase8/journeys.md)
- **Phase 9**: Appointment Reminders (email; calendar via private ICS link or manual), CRM Data Entry (built-in + HubSpot/Pipedrive via client's own token), Weekly Ops Report.
- **Phase 10**: Own-domain email via Google Workspace SMTP (send as hello@fieldworkopsdesk.com, app password in Secrets), and Support Triage reading one Workspace mailbox over IMAP with per-client plus-addresses (support@fieldworkopsdesk.com is a FREE ALIAS on the hello@ mailbox; clients forward to support+<client>@fieldworkopsdesk.com; processed mail is filed under a "Fieldwork Triage" label). Social Scheduler REMOVED from the catalog (user decision: Ayrshare too costly), so the catalog has 11 tools.
- **Phase 11**: First sale alert email, calculator to audit prefill, share my savings. [requirement](phase11/requirement.md)
- **Phase 12**: Admin Overview sales strip (total sales, revenue, this month, MRR). [requirement](phase12/requirement.md) · [journeys](phase12/journeys.md)
- **Phase 13**: Close connection gaps. Lead connector (private web address for forms/Zapier, email forward, chatbot leads, CSV upload) feeding Lead Follow-ups and CRM; Email Drafter inbox via forwarding; Review Replies via forwarded review notification emails. User decided: NO QuickBooks/Xero (Invoice Chaser stays CSV/manual, stated in FAQ); NO Gmail/Outlook OAuth; NO Google Business Profile API. [requirement](phase13/requirement.md) · [journeys](phase13/journeys.md)
- **Phase 14**: Public FAQ page, own page linked from menu, pricing and next to booking CTAs; fully transparent about what each tool does, how it connects, and what it does not do.
- Phases 15 to 29: see each phase{N}/requirement.md.
- **Phase 30**: Support Triage guided replies (notes + Rewrite, answer boxes for "To confirm" points, saved reply rules per category) and inbox list actions (checkboxes, row Close/Delete, 30-day trash with Restore, auto "No reply needed" for automated mail). [requirement](phase30/requirement.md) · [journeys](phase30/journeys.md)
- **Phase 31**: Support Triage sent copies in a portal thread with Sent badge and time, BCC copy to the client, bounce marked "Not delivered" + reopen + client email, customer answers return into the thread (Reply-To support+<tag>@) with a new draft plus a forwarded copy to the client's inbox. [requirement](phase31/requirement.md) · [journeys](phase31/journeys.md)
- **Phase 32**: Support Triage "New email": AI draft from notes in Brand voice, editable, per-recipient preview, test send to self, 1 to 50 recipients each getting their own personalized copy, manual or from CRM Data Entry contacts, unsubscribe link on multi-recipient sends, each recipient counts toward the Triage allowance, From name = portal company name. [requirement](phase32/requirement.md) · [journeys](phase32/journeys.md)

## UI/UX Rules
- Editorial, magazine-style. Big bold serif display headlines (e.g. a high-contrast serif like Fraunces, GT Sectra-style or Instrument Serif), a clean grotesk for body text and a mono font for figures. Warm paper background (off-white/cream ~#F3EEE4), ink near-black text and ONE sharp accent color (e.g. signal vermilion ~#E5482B). Asymmetric grid, generous whitespace, rules/hairlines, numbered sections, pull quotes, large figures.
- Banned: purple/blue gradients, glassmorphism, glowing orbs, sparkle icons, robot/brain imagery, "AI-powered" badges, generic SaaS hero with a dashboard mockup, emoji.
- Copy is written like a seasoned human operator wrote it: specific, concrete, a little wry. No reference to AI writing the copy or building the site.
- Photography/illustration: human, documentary-style (workshops, desks, real teams), black & white or warm-toned.
- NO em dashes (—) or en dashes (–) anywhere: site copy, UI messages, emails, widget, PDFs/print, meta tags or AI-generated output (prompts forbid them and output is post-processed). Use commas, periods, colons or parentheses instead. This supersedes the dash in every quoted copy string in phases 1–5 (e.g. "Checkout cancelled, you haven't been charged").
- Fully responsive (desktop and mobile).
- Remove the "Made with Emergent" badge from frontend/public/index.html. Page titles and meta use the Fieldwork brand only.

## Integrations
- LLMs via Emergent Universal Key (emergentintegrations): **Claude Sonnet 5.5, GPT 5.5, Gemini 3.1 Pro**, selectable.
- Website reading: backend fetches and extracts the text of the given URL (server-side fetch + HTML parse).
- Auth (phase 2): JWT email+password AND Emergent-managed Google sign-in.
- Payments (phase 3): Stripe (test key from environment).
- Email (phase 4, and lead notifications): Emergent-managed Resend.

## Edge Cases
- URL unreachable, blocks bots or has little text → audit continues on the questionnaire alone with a visible note.
- LLM call fails or times out → friendly retry message. Answers are never lost.
- Savings math is always computed deterministically from the user's answers + stated benchmark percentages. The model chooses opportunities and writes narrative but never invents the numbers. Figures are labeled "estimate".
- Chatbot on an unregistered domain, over its limit or on an unpaid account → widget does not answer (phase 3).

## Seed Data
- Phase 1: none required beyond service and pricing copy. One sample audit report may be seeded for the "see a sample report" link.
- Phase 2: an admin account, a demo client with 2 projects, 3 automations and savings history, plus a catalog of ~10 done-for-you automations (lead follow-up, invoice chasing, review replies, appointment reminders, CRM data entry, onboarding docs, quote generation, support triage, weekly reporting, social scheduling).
- Default plan pricing (editable later): Starter $49/mo (chatbot, 500 chats, 1 domain), Growth $149/mo (all self-serve tools, 3,000 chats, 3 domains), Pro $399/mo (unlimited chats, 10 domains).
