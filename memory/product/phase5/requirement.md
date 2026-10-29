# Phase 5: White-label hardening + typography
Version: phase-5
Goal: No client or client's customer can tell what tools power Fieldwork. Clear out every Emergent trace a user can see, prepare direct Google OAuth and direct Resend (both switch on via env vars), and let the user choose a distinctive headline font from a specimen page. See ../overview.md.

## Functional requirements
- REQ-106 [always] frontend/public/index.html shall not load emergent-main.js or the PostHog snippet pointing to ap.emergent.sh.
- REQ-107 [always] All site images shall be served from the app's own origin (no static.prod-images.emergentagent.com URLs).
- REQ-108 [always] The chatbot embed snippet, widget script origin, unsubscribe links and every link in outgoing emails shall use a single configurable PUBLIC_BASE_URL (interpreted).
- REQ-109 [always] No user-visible page, email, widget, Stripe product name or generated text shall contain "Emergent" or "emergentagent".
- REQ-110 [optional] Where GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are set, the system shall sign in with Google directly (Google's screen shows the user's own app name) without visiting auth.emergentagent.com.
- REQ-111 [state] While Google credentials are not set, the system shall keep the current Emergent-managed Google sign-in working.
- REQ-112 [optional] Where RESEND_API_KEY and EMAIL_FROM_ADDRESS are set, the system shall send all email directly through Resend from that address.
- REQ-113 [state] While Resend credentials are not set, the system shall keep sending through the current managed email service.
- REQ-114 [always] A hidden, noindex specimen page at /type shall show the four candidate headline fonts (Zodiak, Boska, Gambarino, Clash Display) on real Fieldwork headlines, figures and a mini hero.
- REQ-115 [event] When the user picks a font, the system shall apply it to all headlines site-wide, replacing Fraunces (follow-up step).

## Quality requirements
Q-27 Tag: WhiteLabel.Leakage (trust)
     Scale: occurrences of "emergent" in rendered HTML, network requests from public pages, email HTML/headers we control, the widget snippet
     Meter: tester (DOM + network scan of all public routes, rendered email HTML)
     Must: 0 (excluding the preview hostname until the custom domain exists and the managed-auth/email fallbacks)  Plan: 0
Q-28 Tag: Fallback.Safety (lockout)
     Scale: sign-in or email sends broken by the new optional code paths with env vars unset
     Meter: tester
     Must: 0  Plan: 0
