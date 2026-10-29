# Stripe live setup (your own Fieldwork Stripe account)

Preview keeps using the test sandbox key, so preview stays in test mode. Production uses your own live key.

## 1. Add your live key
1. In the Stripe Dashboard (live mode), open Developers → API keys and copy the **Secret key**. It starts with `sk_live_`.
2. In Emergent, open Manage → Secrets and add:
   - Name: `STRIPE_API_KEY`
   - Value: your `sk_live_...` key (live slot)
3. Do not edit `STRIPE_SECRET_KEY` or `STRIPE_WEBHOOK_SECRET`. Those belong to the old managed sandbox, and the app ignores them as soon as `STRIPE_API_KEY` is set.
4. You don't need a webhook secret. On startup the app creates the live webhook at `https://fieldworkopsdesk.com/api/stripe/webhook` and stores its signing secret itself, encrypted.

## 2. Redeploy
Publish or redeploy the app. On startup it checks your account and, without ever duplicating:
- creates or updates Fieldwork Starter $49, Growth $149 and Pro $399 (monthly) with the FIELDWORK statement descriptor,
- creates or updates the billing portal (cancel, switch between the 3 plans, no quantity changes, returns to /portal/billing),
- creates the webhook endpoint and keeps its secret.

`PUBLIC_BASE_URL` must be `https://fieldworkopsdesk.com` in production so the webhook and the return links point to the real domain.

## 3. Verify
- Sign in as admin. The Overview page shows a **Stripe** panel with a **Live** badge, your masked account id (…last 4) and every item as ok, created or updated. The webhook secret should read `stored`.
- If something is off, click **Re-sync Stripe setup**.
- As a client, click Subscribe. The checkout page URL contains a session id starting with `cs_live_`, and Stripe shows no "Sandbox" or "Test mode" badge.
- In Stripe (live), Developers → Webhooks shows one endpoint for fieldworkopsdesk.com receiving events.

## 4. First real payment, then refund it
1. Sign up on the live site with your own email and subscribe to **Starter ($49)** with a real card.
2. Check the client portal shows Starter as Active, and that the Stripe payment appears in the live Dashboard.
3. Refund it: Stripe Dashboard → Payments → the $49 payment → Refund (full).
4. Cancel the subscription: client portal → Manage billing → Cancel, or admin → Clients → that client → Cancel subscription.

Tax mode is DIY: Stripe only processes payments, with no automatic tax. Register for and handle sales tax yourself where needed.
