# Phase 3: Stripe plans, embeddable chatbot, public demo, model choice
Version: phase-3
Goal: Clients subscribe to a self-serve plan via Stripe, build a website chatbot trained on their own site + FAQs, pick the model that powers it, and embed it with a one-line snippet. Fieldwork keeps full control: the bot runs on our servers, only answers on registered domains, respects plan chat limits, shuts off when unpaid and can be killed by admin. Visitors can try a live demo bot on the public site. See ../overview.md. Builds on phase 2 auth/portal/admin.

## Functional requirements
- REQ-49 [always] The Pricing page and portal shall offer Starter ($49/mo: chatbot, 500 chats, 1 domain), Growth ($149/mo: all self-serve tools, 3,000 chats, 3 domains) and Pro ($399/mo: unlimited chats, 10 domains).
- REQ-50 [event] When a signed-in client clicks "Subscribe" on a plan, the system shall open Stripe Checkout (test mode) for a recurring monthly subscription.
- REQ-51 [event] When Stripe confirms payment, the system shall set the client's plan status to "Active" with the plan name shown in the portal.
- REQ-52 [unwanted] If checkout is cancelled, then the system shall return to the portal with "Checkout cancelled — you haven't been charged".
- REQ-53 [event] When a subscription becomes past-due, unpaid or cancelled (Stripe webhook or status sync), the system shall set the plan status to "Inactive".
- REQ-54 [event] When an active client clicks "Manage billing", the system shall open the Stripe customer portal (interpreted).
- REQ-55 [unwanted] If a client without an active plan opens the chatbot builder, then the system shall show "Pick a plan to switch on your chatbot" with plan buttons.
- REQ-56 [event] When an active client enters their website URL in the chatbot builder, the system shall crawl up to 15 same-domain pages and store the extracted text as the bot's knowledge.
- REQ-57 [unwanted] If the site cannot be read, then the system shall show "We couldn't read that site — add your FAQs below instead".
- REQ-58 [always] The builder shall let the client add/edit/delete FAQ pairs, set the bot name, greeting, accent color and tone (Friendly, Professional, Concise).
- REQ-59 [always] The builder shall let the client pick the model: "Claude Sonnet 5.5", "GPT 5.5" or "Gemini 3.1 Pro" (applies to all their self-serve tools).
- REQ-60 [always] The builder shall show a live preview chat using the current settings.
- REQ-61 [always] The builder shall show a one-line embed snippet with a copy button.
- REQ-62 [always] The client shall manage allowed domains up to the plan limit.
- REQ-63 [unwanted] If the client adds a domain beyond the plan limit, then the system shall show "Your plan allows N domains — upgrade to add more".
- REQ-64 [always] The embed script shall load the widget from our servers and send every message through our backend (no knowledge, prompts or keys shipped to the client site).
- REQ-65 [unwanted] If the widget is loaded on a domain not in the allowed list, then the system shall not render the widget.
- REQ-66 [unwanted] If the client's plan is Inactive, then the widget shall not render and the chat API shall return 402.
- REQ-67 [unwanted] If the monthly chat limit is reached, then the widget shall show "This chat is resting for now — please use the contact details on this site" and the API shall refuse new chats.
- REQ-68 [event] When an admin toggles "Suspend tools" on a client, the system shall stop that client's widget within one page load.
- REQ-69 [always] The bot shall answer only from the client's knowledge + FAQs and say it isn't sure (offering contact details) when the answer isn't there.
- REQ-70 [always] The bot shall never describe itself as an AI or language model unless asked directly (interpreted: persona is "<bot name>, the assistant for <company>").
- REQ-71 [event] When a widget visitor leaves name+email in chat (bot asks when intent to buy/book is detected), the system shall store it as a lead for that client.
- REQ-72 [always] The portal shall show chats used this month vs limit, a conversations list with transcripts and captured leads.
- REQ-73 [event] When a public visitor pastes a URL on the "Try it" demo page, the system shall build a temporary demo bot from that site and open a chat with it.
- REQ-74 [unwanted] If the demo is used more than 5 times per IP per hour, then the system shall show "You've hit the demo limit — book a call and we'll set one up properly".
- REQ-75 [always] Demo bots shall expire after 24 hours and be limited to 10 messages each (interpreted).
- REQ-76 [always] The admin panel shall show each client's plan, status, chats used and a suspend toggle.
- REQ-77 [event] When a client's plan changes, the system shall apply the new chat and domain limits immediately.

## Quality requirements
Q-14 Tag: Billing.Correctness (money)
     Scale: clients whose plan status mismatches Stripe
     Meter: tester, success + cancel + simulated cancellation
     Must: 0  Plan: 0
Q-15 Tag: Chatbot.Control (money)
     Scale: chats answered on unregistered domain / inactive plan / over limit / suspended
     Meter: tester, direct API + widget on a foreign origin
     Must: 0  Plan: 0
Q-16 Tag: Chatbot.Speed
     Scale: seconds from visitor message to first reply text
     Meter: tester, 5 messages per model
     Must: 10  Plan: 4 (estimate)
Q-17 Tag: Chatbot.Accuracy (trust)
     Scale: % of answers to known-site questions that are correct; fabricated facts on unknown questions
     Meter: tester, 5 known + 3 unknown questions
     Must: 80% / 0 fabricated  Plan: 95% / 0
Q-18 Tag: Chatbot.Isolation (exposure)
     Scale: cross-client knowledge/transcripts/leads visible
     Meter: tester, 2 clients
     Must: 0  Plan: 0
Q-19 Tag: Widget.Look (cosmetic)
     Scale: widget breaks host layout / overflows on 390px / ignores the accent color
     Meter: tester screenshots on a test host page
     Must: 0  Plan: 0
Q-20 Tag: Demo.Abuse (money)
     Scale: demo runs allowed per IP per hour
     Meter: tester
     Must: 5  Plan: 5
