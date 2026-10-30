# Phase 14: Public FAQ page
Version: phase-14

Goal: a prospect can get every common question answered online before booking a discovery call, with honest, specific answers that match exactly what is built today (including what we do not do). See /app/memory/product/overview.md.

## Functional requirements
- REQ-400 [always] The system shall serve a public page at /faq titled "Questions, answered" (interpreted) with server-rendered title, description, canonical and FAQPage structured data.
- REQ-401 [always] The FAQ shall be grouped into sections: Getting started, Pricing and trial, Each tool (one entry per catalog tool), Connecting your systems, What we don't do, Data, privacy and security, Account and cancelling, Working with us.
- REQ-402 [always] Each of the 11 tools shall have an entry answering: what it does, how you connect it (exact method as built: snippet, calendar link, forwarding address, web address, token, CSV, manual), what you still do yourself, and its trial limit.
- REQ-403 [always] Prices shown (setup fee, monthly, 15% off monthly at 3+ paid tools) shall be read from the live catalog, never hardcoded.
- REQ-404 [always] "What we don't do" shall state plainly: no QuickBooks or Xero connection (Invoice Chaser uses CSV or manual entry), no direct Gmail or Outlook login (forwarding instead), we draft review replies but do not post them, we draft email replies but do not send them from your inbox, CRM sync is HubSpot and Pipedrive only and one way, no Zapier app (use Webhooks by Zapier with your lead address), calendar via private calendar link only, no social media posting.
- REQ-405 [always] Pricing and trial answers shall cover: 14-day trial, no card, email verification, all tools unlock together with per-tool caps, what happens when the trial ends, setup fee plus first month charged at checkout, buying tools separately, the 3+ tool discount and what does not count toward it.
- REQ-406 [always] Data answers shall cover where data is stored, that client data is not sold, which AI models can be chosen (Claude Sonnet 5.5, GPT 5.5, Gemini 3.1 Pro), that providers process text under their business API terms, deleting your data, and link to Privacy and Terms; every claim must match the Privacy/Terms pages (interpreted).
- REQ-407 [always] Account answers shall cover cancelling any tool any time from the billing portal, what happens to data and the chatbot after cancelling, refunds exactly as the Terms state, and password reset.
- REQ-408 [always] Working with us answers shall cover: no tech skills needed, what the 20-minute discovery call covers, who to contact (hello@fieldworkopsdesk.com), and support response expectations (interpreted, keep modest).
- REQ-409 [always] Every answer shall be accurate to the current code; the builder shall verify each against the implementation and omit or correct anything not true.
- REQ-410 [always] The page shall have a search box that filters questions live and shows "No questions match that. Ask us at hello@fieldworkopsdesk.com." when empty.
- REQ-411 [always] Questions shall be accordion items, keyboard accessible, each with a deep link (#slug) that opens it on load.
- REQ-412 [always] The page shall end with "Still have a question?" and the "Book a 20-minute discovery call" button.
- REQ-413 [always] The FAQ shall be linked in the main menu, footer, pricing page, and as "Questions first? Read the FAQ" next to every "Book a 20-minute discovery call" button, including inside the booking modal area where appropriate (interpreted).
- REQ-414 [always] Each tool's menu card or tool page shall link to that tool's FAQ entry (interpreted).
- REQ-415 [always] /faq shall be added to the sitemap with its own OG image.
- REQ-416 [always] Copy shall be human, plain-English, editorial Fieldwork voice, no em/en dashes, no AI disclosures, no mention of Emergent or internal provider names except the selectable AI models.

## Quality requirements
Q-400 Tag: Trust.Accuracy
      Scale: FAQ claims contradicting the code, Privacy or Terms
      Meter: tester cross-check of each tool entry against portal behaviour + human read
      Must: 0
      Plan: 0
Q-401 Tag: SEO.Lighthouse
      Scale: SEO and Accessibility score for /faq
      Meter: Lighthouse desktop
      Must: 95
      Plan: 100
Q-402 Tag: Layout.Mobile
      Scale: horizontal overflow px at 390px
      Meter: browser
      Must: 0
      Plan: 0
