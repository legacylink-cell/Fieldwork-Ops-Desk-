# Phase 28: Prospect pitch decks
Version: phase-28

Goal: the owner can hand a prospect a branded deck that shows, with the prospect's own numbers and Fieldwork's real prices, what we fix, what it saves, when it pays for itself and the profit after that, so saying no feels like losing money every month. Honest: every number is an estimate from inputs and real prices; no invented testimonials or results.

## Deck builder (Admin)
- REQ-1700 [always] Admin → "Pitch decks": a form with prospect contact name, company, industry (Home services, Clinics and studios, Professional services, Other), team size, hourly cost, and a tool picker.
- REQ-1701 [always] For each picked tool: tasks per week, minutes per task and automation share, prefilled from an industry preset (shown as editable estimates), so savings are per tool, not one blended guess.
- REQ-1702 [always] A live preview of the numbers before generating: hours saved per week, money saved per month and year, setup total, monthly fee (with the multi-tool discount), payback month, net profit at 12 months and 36 months, ROI multiple, and cost of waiting per month.
- REQ-1703 [always] Prices come from the stored pricing (same as /pricing); savings use the same formulas as the ROI calculator; setup fee and first month are counted in month 1.
- REQ-1704 [event] "Generate deck" produces an editable PowerPoint (.pptx, native editable charts and text) and a PDF, stored in object storage, listed in a history with date, prospect and Download buttons, plus "Duplicate and edit" and Delete (30-day trash like other deletes).
- REQ-1705 [always] Optional share link per deck (unguessable, expires in 30 days, revocable) so the owner can email it.
- REQ-1706 [unwanted] If savings don't exceed the monthly fee, then the builder shall warn the admin and the deck shall not claim a payback; suggest removing tools with the weakest return.

## Deck content (about 12 slides, Fieldwork editorial brand)
- REQ-1710 Cover: "{Company}: getting your week back", prospect name, date, Fieldwork logo.
- REQ-1711 The hidden cost: hours lost per week to the picked tasks, in plain words ("Your team spends about {h} hours a week retyping, chasing and reminding").
- REQ-1712 What it costs you: dollars per month and per year at their hourly cost.
- REQ-1713 Sound familiar?: the problems table rows for the picked tools only.
- REQ-1714 The fix: each picked tool, what it does plainly, and how it connects (truthful methods only).
- REQ-1715 The math, per tool: hours and dollars saved per month.
- REQ-1716 Your investment: setup total, monthly fee, discount line.
- REQ-1717 Payback: a cumulative chart over 12 months (savings vs cost), the break-even month called out ("Paid for itself in month {m}"), and net profit at month 12.
- REQ-1718 Three-year view: total saved, total paid, net profit, ROI multiple ("Every $1 in returns about ${x}").
- REQ-1719 The cost of waiting: "Each month you wait costs about ${w}", and the 12-month cost of doing nothing.
- REQ-1720 No-risk start: 14-day free trial of every tool, no card, cancel any time per the Terms, plus a short honest "What we don't do" line.
- REQ-1721 Next step: "Start your free trial" and "Book a 20-minute discovery call", phone (908) 300-7491, hello@fieldworkopsdesk.com.
- REQ-1722 Appendix: assumptions and method (inputs, minutes, automation share, formulas), labeled "Estimates. Your results will vary."
- REQ-1723 Rules: American English, no em/en dashes, no "Emergent", no invented testimonials, stats or client logos; fonts fall back cleanly in PowerPoint (headline font not installed on the viewer's machine must not break layout); PDF uses the real brand fonts.

## General decks
- REQ-1730 Two ready-made decks from the same builder with worked examples: a home services business (e.g. a 6-person landscaping company) and a clinic or studio (e.g. a 4-chair dental practice), with realistic, clearly labeled example inputs.
- REQ-1731 Both downloadable from Pitch decks and via a temporary preview share link the orchestrator can give the user now.

## Shared
- REQ-1740 Admin-only (401/403). Prod data impact additive only.

# Journeys
- JRN-350: Admin fills the form for a 6-person landscaper with Invoice Chaser, Appointment Reminders and Lead Follow-up. expected: preview numbers match the ROI calculator formulas and /pricing; discount applied at 3 tools.
- JRN-351: Generate. expected: PPTX and PDF download; about 12 slides; payback slide shows the break-even month; numbers match the preview.
- JRN-352: Open the PPTX. expected: text and charts are editable; layout intact without the brand font installed.
- JRN-353: Inputs where savings are below the fee. expected: warning; no payback claim.
- JRN-354: Share link opens the PDF without sign-in; revoked link stops working.
- JRN-355: Two general decks exist and download.
- JRN-356: Client user calls the decks API. expected: 403.
- JRN-357: Full text scan of decks. expected: no em/en dashes, no British spellings, no invented claims.
