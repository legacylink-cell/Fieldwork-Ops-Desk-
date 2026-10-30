# Phase 8: Standalone tools billing + Quote Generator, Onboarding Docs, Invoice Chaser
Version: phase-8
Goal: Replace plans with 12 standalone tools, each sold with a one-time setup fee plus a monthly price, and 15% off monthly once a client has 3+ active tools. Make the menu honest (only built tools shown, copy describes exactly what each does). Ship three new working tools: Quote Generator, Client Onboarding Docs, Invoice Chaser. See ../overview.md. Builds on phases 1-7 (direct Stripe on own key, mailer + scheduler, brand voice, model choice).

## Tool catalog (prices editable in admin)
| slug | tool | setup | monthly | phase visible |
|---|---|---|---|---|
| website-chatbot | Website Chatbot (2,000 chats/mo, 3 websites) | 900 | 79 | 8 |
| email-reply-drafter | Email Reply Drafter | 300 | 29 | 8 |
| review-replies | Review Replies | 600 | 39 | 8 |
| lead-follow-up | Lead Follow-up (2,000 emails/mo) | 1200 | 79 | 8 |
| quote-generator | Quote Generator | 2200 | 99 | 8 |
| client-onboarding-docs | Client Onboarding Docs | 1400 | 49 | 8 |
| invoice-chaser | Invoice Chaser (1,000 reminders/mo) | 1500 | 59 | 8 |
| appointment-reminders | Appointment Reminders | 900 | 49 | hidden until 9 |
| crm-data-entry | CRM Data Entry | 1800 | 89 | hidden until 9 |
| weekly-ops-report | Weekly Ops Report | 1100 | 49 | hidden until 9 |
| support-triage | Support Triage | 2000 | 129 | hidden until 10 |
| social-scheduler | Social Scheduler | 700 | 39 | hidden until 10 |

## Functional requirements
### Billing model
- REQ-116 [always] The system shall sell each tool individually with a one-time setup fee plus a monthly price, and shall have no plans (Starter/Growth/Pro removed everywhere: pricing page, portal, admin, gating, copy, Stripe products archived).
- REQ-117 [event] When a signed-in client clicks "Get started" on a tool, the system shall open Stripe Checkout charging the setup fee and the first month together.
- REQ-118 [unwanted] If checkout is cancelled, then the system shall show "Checkout cancelled, you haven't been charged." with the tool still inactive.
- REQ-119 [event] When payment succeeds, the system shall mark that tool "Active" for that client and unlock it in the portal.
- REQ-120 [state] While a client has 3 or more active tools, the system shall apply 15% off every monthly price (never the setup fee).
- REQ-121 [event] When the active tool count drops below 3, the system shall remove the 15% discount from the next billing cycle.
- REQ-122 [event] When a client cancels a tool, the system shall keep it active until the end of the paid period, then lock it.
- REQ-123 [unwanted] If a tool's payment fails or becomes unpaid, then the system shall lock only that tool and show "Payment issue, update your billing to keep this tool running."
- REQ-124 [always] Each locked tool page shall show its price and a "Get started" button.
- REQ-125 [always] The portal Billing page shall list each tool with status, monthly price (with any discount shown), next renewal date and a Cancel button, plus "Manage billing" for the Stripe portal.
- REQ-126 [always] The admin shall be able to grant or revoke a tool for a client without payment ("Comp") for seeding and support.
- REQ-127 [always] Existing seeded clients shall be migrated: Northside Dental gets Website Chatbot, Email Reply Drafter, Review Replies and Lead Follow-up (comped); Brightline Bikes gets Website Chatbot (comped, at its chat limit) (interpreted).
- REQ-128 [always] Each tool's usage limits shall be fixed per tool: chatbot 2,000 chats/mo and 3 websites; Lead Follow-up 2,000 emails/mo; Invoice Chaser 1,000 reminders/mo; Quote Generator 500 quote emails/mo (interpreted).
### Honest menu
- REQ-129 [always] The public menu, the pricing page and the portal shall only show tools marked built (the phase 9/10 tools stay hidden).
- REQ-130 [always] Each tool card shall describe only what the tool actually does in this build.
- REQ-131 [always] The "Request this" done-for-you flow shall be replaced by "Get started" (past requests remain visible in admin history) (interpreted).
- REQ-132 [always] The pricing page shall explain "Pick only the tools you need. One setup fee, then monthly. 15% off every monthly price once you run 3 or more."
### Business profile (shared)
- REQ-133 [always] The client shall set a business profile: logo (uploaded to object storage), brand color, business name, address, phone, email, currency, tax rate %, payment terms text, used by quotes, onboarding and invoices.
- REQ-134 [unwanted] If the logo is not PNG/JPG/SVG/WebP or over 5 MB, then the system shall show "Use a PNG, JPG, SVG or WebP under 5 MB."
### Quote Generator
- REQ-135 [always] The client shall manage a rate card of items (name, unit, unit price, optional description).
- REQ-136 [event] When the client enters customer details and a job description and clicks "Draft quote", the system shall propose line items using only rate card items with quantities.
- REQ-137 [always] Any work not covered by the rate card shall be added as a line flagged "Custom, set a price" with no price invented.
- REQ-138 [always] Quote subtotal, tax and total shall be computed by the backend from the line items, never by the model.
- REQ-139 [always] The client shall be able to edit, add, remove and reorder lines before sending.
- REQ-140 [unwanted] If any line still has no price, then the system shall block sending with "Set a price for every line before sending."
- REQ-141 [always] Quotes shall be numbered per client (Q-0001, Q-0002 ...) with a validity date from the profile default.
- REQ-142 [event] When the client clicks "Send quote", the system shall email the customer a link to a branded online quote page with a PDF download.
- REQ-143 [always] The online quote page shall show the client's logo, brand color, line items, totals, validity date and terms, with no Fieldwork branding beyond a small footer credit (interpreted).
- REQ-144 [event] When the customer accepts by typing their full name and clicking "Accept quote", the system shall record name, timestamp and IP and set status "Accepted".
- REQ-145 [event] When the customer declines (optional reason), the system shall set status "Declined".
- REQ-146 [event] When a quote is accepted or declined, the system shall notify the client by email and in the portal.
- REQ-147 [unwanted] If a quote is past its validity date, then the online page shall show "This quote has expired. Contact {business} for an updated quote." with accept disabled.
- REQ-148 [always] Quote statuses shall be Draft, Sent, Viewed, Accepted, Declined, Expired.
- REQ-149 [optional] Where quote reminders are on, the system shall email the customer at 3 and 7 days after sending while the quote is Sent or Viewed.
### Client Onboarding Docs
- REQ-150 [event] When the client describes a service and clicks "Generate onboarding pack", the system shall create an editable pack: welcome letter, what-to-expect timeline, checklist, FAQs and contact block.
- REQ-151 [always] The generated pack shall use only facts from the business profile, brand voice and the description, and leave clearly marked blanks for unknown facts.
- REQ-152 [event] When generating, the system shall also propose an intake form whose fields the client can edit (types: short text, long text, email, phone, date, single choice, multiple choice, checkbox, required flag).
- REQ-153 [always] Packs shall be saved as reusable templates.
- REQ-154 [event] When the client sends a template to a new customer (name, email), the system shall email them a link to a branded onboarding page with the pack, the intake form and a PDF download.
- REQ-155 [unwanted] If required intake fields are empty, then the system shall show inline errors and not submit.
- REQ-156 [event] When the customer submits the intake form, the system shall store the answers, set status "Completed" and notify the client.
- REQ-157 [always] Onboarding statuses shall be Sent, Opened, Completed.
- REQ-158 [optional] Where onboarding reminders are on, the system shall email the customer at 2 and 5 days while not Completed.
### Invoice Chaser
- REQ-159 [always] The client shall add invoices manually: customer name, customer email, invoice number, amount, currency, issue date, due date, optional pay link URL and optional invoice PDF.
- REQ-160 [event] When the client uploads a CSV, the system shall map columns, validate rows and import valid invoices with a report "Imported N, skipped M" listing the reasons.
- REQ-161 [unwanted] If an invoice number already exists for that client, then the system shall skip it as "Duplicate invoice number".
- REQ-162 [always] The default reminder schedule shall be 3 days before due, on the due date, then 3, 10 and 21 days after, editable per client.
- REQ-163 [event] When the client clicks "Write my reminders", the system shall draft each step in the brand voice with a firmer tone at later steps, never threatening legal action or adding fees not in the terms.
- REQ-164 [always] Templates shall support {customer_name}, {invoice_number}, {amount}, {due_date}, {days_overdue} and {pay_link}.
- REQ-165 [event] When a reminder step comes due, the system shall send it via the mailer with Reply-To set to the client's email.
- REQ-166 [event] When the client marks an invoice Paid, the system shall stop all remaining reminders for it.
- REQ-167 [event] When the customer clicks "I've already paid" in a reminder, the system shall pause reminders, set "Payment claimed" and notify the client to confirm.
- REQ-168 [always] The client shall be able to Pause, Resume, mark Disputed (stops reminders) or Delete an invoice.
- REQ-169 [always] The dashboard shall show outstanding total, overdue total, collected this month and aging buckets (Not due, 1-30, 31-60, 61+ days).
- REQ-170 [always] Reminder sending shall use the existing persistent, ordered, idempotent, rate-limited scheduler (interpreted).
### Shared
- REQ-171 [always] All three new tools shall use the client's saved model and brand voice, with no AI self-references and no em dashes in output.
- REQ-172 [always] Customer-facing emails for quotes, onboarding and invoices shall show the client's business name as the sender name where the mailer supports it, with Reply-To set to the client's email (interpreted).
- REQ-173 [unwanted] If a client opens another client's quote, invoice, template or submission by ID, then the system shall return 404.
- REQ-174 [always] Public quote and onboarding links shall use random unguessable tokens and be noindex.

## Quality requirements
Q-29 Tag: Billing.Correctness (money)
     Scale: clients charged the wrong setup/monthly amount or discount
     Meter: tester, 1, 2, 3 and 4 tools plus cancel back to 2
     Must: 0  Plan: 0
Q-30 Tag: Quote.MathCorrectness (money/trust)
     Scale: quotes where totals differ from the sum of lines + tax
     Meter: tester, 5 quotes
     Must: 0  Plan: 0
Q-31 Tag: Quote.NoInventedPrices (trust)
     Scale: drafted lines priced with a value not on the rate card
     Meter: tester, 5 job descriptions
     Must: 0  Plan: 0
Q-32 Tag: Docs.Look (cosmetic)
     Scale: PDFs/pages with broken layout, a stretched or blurry logo, overflow or default-looking styling
     Meter: human + tester screenshots
     Must: 0  Plan: 0
Q-33 Tag: Chaser.Stops (trust)
     Scale: reminders sent after Paid/Disputed/Paused/Payment claimed
     Meter: tester
     Must: 0  Plan: 0
Q-34 Tag: Tools.Speed
     Scale: seconds to a drafted quote / onboarding pack / reminder set
     Meter: tester, 3 runs
     Must: 30  Plan: 12
Q-35 Tag: Isolation (exposure)
     Scale: cross-client records readable
     Meter: tester, 2 clients
     Must: 0  Plan: 0
