# Phase 12: Sales summary on admin Overview
Version: phase-12

Goal: the owner opens Admin → Overview and instantly sees how much live money Fieldwork has made and how much recurring revenue it has each month. See /app/memory/product/overview.md for billing model (per-tool setup fee + monthly, 15% off monthly at 3+ paid tools).

## Functional requirements
- REQ-260 [always] The system shall show a "Sales" summary strip at the top of Admin → Overview, above the existing counters.
- REQ-261 [always] The strip shall show "Total sales": the all-time count of completed live tool checkouts (interpreted).
- REQ-262 [always] The strip shall show "Revenue collected": all-time live money collected (setup fees, first months and renewal payments) net of refunds, in USD (interpreted).
- REQ-263 [always] The strip shall show "This month": live money collected since the 1st of the current month in America/Chicago time, net of refunds (interpreted).
- REQ-264 [always] The strip shall show "Monthly recurring revenue": the sum of monthly prices, after the 3+ tool discount, of all live paid tools currently set to renew (interpreted).
- REQ-265 [always] MRR shall exclude trial, comped/included, failed/past-due and cancellation-pending tools (interpreted).
- REQ-266 [always] All four numbers shall count only Stripe live-mode activity; test-mode checkouts shall never be counted (interpreted).
- REQ-267 [always] Numbers shall be computed server-side from stored billing records fed by Stripe webhooks (checkout completed, invoice paid, charge refunded, subscription updated/deleted); the page shall not call Stripe on load (interpreted).
- REQ-268 [state] While there are no live sales yet, the strip shall show $0 values with the line "No live sales yet. Your first one will show up here." (interpreted).
- REQ-269 [unwanted] If the summary cannot be loaded, then the strip shall show "Sales numbers are unavailable right now." and the rest of Overview shall still load.
- REQ-270 [always] The summary endpoint shall be admin-only; non-admins get 403.
- REQ-271 [always] Under the strip, a small line "Preview shows test sales only" shall appear only when APP_ENV is not production, and in non-production the strip shall count test-mode records instead so it can be checked (interpreted).

## Quality requirements
Q-60  Tag: Correctness.Money
      Scale: cents difference between strip and sum of underlying live records
      Meter: backend test with seeded records incl. refund, discount, comp, trial, test-mode
      Must: 0
      Plan: 0
Q-61  Tag: Security.Access
      Scale: non-admin requests returning sales data
      Meter: API test as client user and anonymous
      Must: 0
      Plan: 0
Q-62  Tag: Layout.Mobile
      Scale: horizontal overflow px at 390px
      Meter: browser
      Must: 0
      Plan: 0
Style: editorial Fieldwork design, money formatted like $1,234, no em/en dashes.
