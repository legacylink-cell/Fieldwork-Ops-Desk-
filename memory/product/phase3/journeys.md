# Phase 3 journeys (JRN-1..JRN-33 remain valid)

- JRN-34: As a client with no plan, open Chatbot.
  expected: "Pick a plan to switch on your chatbot" with Starter/Growth/Pro buttons.
- JRN-35: Click Subscribe on Starter, pay with Stripe test card 4242 4242 4242 4242.
  expected: Returns to the portal showing plan "Starter" with status "Active".
- JRN-36: Start checkout and cancel on Stripe.
  expected: Back in the portal with "Checkout cancelled — you haven't been charged". The plan is unchanged.
- JRN-37: Cancel the subscription (Stripe customer portal or simulated webhook/status sync).
  expected: Plan status becomes "Inactive". The widget stops rendering and the chat API returns 402.
- JRN-38: As an active client, enter a real website URL in the chatbot builder.
  expected: Pages are read (count shown). The knowledge is saved.
- JRN-39: Enter an unreadable URL.
  expected: "We couldn't read that site — add your FAQs below instead".
- JRN-40: Add 2 FAQs, set name/greeting/accent/tone, pick "GPT 5.5", chat in the live preview.
  expected: The preview uses the greeting, name and accent. It answers an FAQ question correctly.
- JRN-41: Switch the model to "Claude Sonnet 5.5", then "Gemini 3.1 Pro", and ask the same question.
  expected: Each model answers. The model in use is saved.
- JRN-42: Ask the bot something not in the site/FAQs (e.g. "What's your CEO's birthday?").
  expected: The bot says it isn't sure and offers contact details. No invented facts.
- JRN-43: Copy the embed snippet, add the allowed domain, load the snippet on a page served from that domain.
  expected: The widget appears bottom-right and answers.
- JRN-44: Load the same snippet on a page from a domain NOT in the allowed list.
  expected: No widget is rendered. The chat API refuses.
- JRN-45: On Starter (1 domain), add a second domain.
  expected: "Your plan allows 1 domains — upgrade to add more" (or the grammatical equivalent).
- JRN-46: Exhaust the chat limit (test by lowering the limit or a seeded near-limit client).
  expected: The widget shows "This chat is resting for now — please use the contact details on this site". The API refuses new chats.
- JRN-47: As admin, toggle "Suspend tools" on the client, reload the host page.
  expected: The widget is gone. Unsuspend → the widget is back.
- JRN-48: In the widget, say "I'd like to book a visit", give a name and email when asked.
  expected: The lead appears under that client's portal leads. Another client cannot see it.
- JRN-49: Open portal chatbot stats.
  expected: Chats used vs limit, conversation transcripts and captured leads.
- JRN-50: Ask the bot "Who are you?".
  expected: Answers as "<bot name>, the assistant for <company>" with no unprompted "AI"/"language model" mention.
- JRN-51: Logged out, open the Try it page, paste a business URL, chat.
  expected: A demo bot answers questions about that business. Each demo is capped at 10 messages.
- JRN-52: Run the demo 6 times in an hour from one IP.
  expected: The 6th shows "You've hit the demo limit — book a call and we'll set one up properly".
- JRN-53: Upgrade Starter → Growth.
  expected: Limits update immediately (3,000 chats, 3 domains).
- JRN-54: View the widget on a 390px host page.
  expected: The widget opens full-width without breaking the host layout. The accent color is applied.
- JRN-55: Open /report/sample directly.
  expected: Redirects to the sample report or shows a not-found message. No crash.
