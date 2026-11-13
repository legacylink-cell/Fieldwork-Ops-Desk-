# Phase 29: Setup fee only when Fieldwork does the setup
Version: phase-29

Decision (user): tools are self-serve, so self-setup is free. The current per-tool setup price becomes an optional "Done-for-you setup" that Fieldwork performs. Monthly prices unchanged.

## Requirements
- REQ-1800 [always] At checkout for each tool the client chooses "I'll set it up myself (free)" (default) or "Set it up for me: ${setup}". Only the second adds the one-time charge.
- REQ-1801 [event] When done-for-you setup is bought, the system shall create a Setup request (client, tool, paid date, status Not started / Scheduled / Done, notes) in Admin → Setup requests, email hello@ and the client with next steps and the "Book a 20-minute discovery call" style booking link for a setup call, and show the status on the client's tool page and Overview.
- REQ-1802 [always] A client who chose self-setup can buy done-for-you setup later from the tool page or Billing.
- REQ-1803 [always] Admin Pricing renames the field to "Done-for-you setup price" (same stored values).
- REQ-1804 [always] Every surface updated: /pricing, Automations, tool cards, FAQ (pricing, trial, "what does setup cover", "is there an upfront fee"), Home, problems table CTA, ROI calculator, audit report cost section, sample report (new version), sale alert email, catalog copy, OG/meta text, chatbot answers, brand kit text if any. No page may imply a mandatory upfront fee.
- REQ-1805 [always] ROI calculator, audit report and pitch decks show payback for the chosen setup option; default self-setup (payback from the first month); done-for-you adds the setup to month 1.
- REQ-1806 [always] Pitch deck builder asks "Who sets it up? Client / Fieldwork / Show both" and generates numbers and wording to match; "Show both" adds a comparison slide.
- REQ-1807 [always] Multi-tool discount still applies to monthly fees only; done-for-you setup never counts toward it.
- REQ-1808 [always] Terms wording about setup fees is checked and any needed change flagged to the orchestrator, not edited.
- REQ-1809 [always] Prod data impact additive only; existing paid tools and stored setup prices unchanged.

# Journeys
- JRN-360: Buy a tool with self-setup. expected: Stripe charges monthly only.
- JRN-361: Buy with done-for-you. expected: setup plus first month charged; Setup request in Admin; emails sent; status visible to client.
- JRN-362: Buy done-for-you later from the tool page. expected: one-time charge and Setup request.
- JRN-363: /pricing, FAQ, Home, Automations. expected: "Setup is free if you do it yourself" and the optional done-for-you price; no mandatory upfront fee anywhere.
- JRN-364: ROI calculator and audit report. expected: payback per setup choice.
- JRN-365: Deck with "Client" vs "Fieldwork" vs "Show both". expected: numbers match the choice; comparison slide for both.
