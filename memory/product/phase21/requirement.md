# Phase 21: Admin pricing that updates everywhere
Version: phase-21

Goal: when the owner changes a tool's setup fee or monthly price, or the multi-tool discount, in Admin, the change reaches Stripe, every future checkout, the public site, the FAQ and all client portals, and existing subscribers are handled the way the owner chooses for that change.

Today (verified in code): Admin Catalog price edits only change db.catalog display, are overwritten on every start by seed.sync_catalog, and never reach Stripe; real prices live in backend/tool_catalog.py.

## Functional requirements
- REQ-1100 [always] Prices (setup fee and monthly per tool), the multi-tool discount percent and the tool-count threshold shall be stored in the database as the single source of truth, seeded from tool_catalog.py only where no stored value exists (additive; never overwrite a stored value on start or republish).
- REQ-1101 [always] seed.sync_catalog shall stop writing setup_price and monthly_price (and any admin-editable field) over stored values.
- REQ-1102 [always] Every surface shall read the stored values: public pricing, FAQ, Automation menu, portal Tools & billing, portal Catalog, checkout amount records, Sales strip, KPIs, bundle discount, emails that mention prices, sale alerts.
- REQ-1103 [always] Admin shall have a "Pricing" page: per tool setup fee and monthly price, plus discount percent and threshold, each with the current value and an edit field. The old price fields in the Catalog editor are removed or point here.
- REQ-1104 [event] Before saving, the system shall show a preview: old vs new values, which Stripe prices will be created and retired, number of clients currently paying for that tool, and the monthly revenue effect for each choice.
- REQ-1105 [always] For each change to a monthly price or the discount, the admin shall choose: "Keep current price for existing clients" (default) or "Move existing clients at their next renewal after notice". (User answer named both, so the choice is per change.) (interpreted)
- REQ-1106 [event] When "Move at next renewal" is chosen, the system shall email each affected client a notice (old price, new price, the date it starts, how to cancel) and switch their Stripe subscription at the first renewal on or after the notice period ends; notice period default 30 days, adjustable 7 to 60 (interpreted).
- REQ-1107 [always] Setup fee changes apply to new purchases only.
- REQ-1108 [event] When saved, the system shall create the new Stripe Price under the same lookup key (transfer lookup key), archive the old Price, and for a discount change create a new coupon; every new checkout uses the new values right away. Works in live mode and test mode.
- REQ-1109 [unwanted] If any Stripe step fails, then nothing shall change on the site, the admin sees Stripe's exact reason, and no client is emailed.
- REQ-1110 [always] Sales strip, MRR and KPIs shall use what each client actually pays (the price on their Stripe subscription), so grandfathered clients are counted correctly.
- REQ-1111 [always] Each client's Billing page shall show their own price; a client with a scheduled change shows "Your price changes to $X on {date}".
- REQ-1112 [always] Every pricing change shall be logged (admin, time, old, new, choice, clients affected) and shown on the Pricing page history.
- REQ-1113 [always] Validation: amounts in whole dollars, monthly at least $1, setup at least $0, discount 0 to 50 percent, threshold 2 to 11; typed confirmation "UPDATE PRICES" for live mode.
- REQ-1114 [always] Check the Terms of Service wording on price changes; flag to the orchestrator if it needs an update rather than editing legal text.
- REQ-1115 [always] Prod data impact: additive only (stored price records created from current code values; no client, subscription or payment record changed until an admin saves a price change with "Move at next renewal"). American English, no em/en dashes, 390px.

# Journeys
- JRN-290: After deploy, with no admin edits. expected: every surface shows exactly the same prices as before; a restart does not change them.
- JRN-291: Admin changes Quote Generator monthly price, keeps current price for existing clients. expected: preview shown; new Stripe price created and old archived; pricing page, FAQ, menu, portal and a new test checkout show the new price; existing subscriber still billed the old price; MRR counts each correctly.
- JRN-292: Admin changes a monthly price with "Move at next renewal", 30-day notice. expected: affected clients emailed; their Billing shows "Your price changes to $X on {date}"; Stripe subscription scheduled to switch at that renewal.
- JRN-293: Admin changes the setup fee. expected: new checkouts charge the new setup fee; nobody existing is affected.
- JRN-294: Admin changes the discount to 20% and threshold to 4. expected: pricing page, FAQ and checkout reflect it; new coupon used for new checkouts; existing handled per the chosen option.
- JRN-295: Stripe rejects the change (e.g. missing permission). expected: nothing changes anywhere; exact reason shown; no emails.
- JRN-296: Restart and republish after a change. expected: admin values stay.
- JRN-297: Client user calls pricing admin API. expected: 403.
