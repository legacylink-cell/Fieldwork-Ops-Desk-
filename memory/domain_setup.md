# Fieldwork domain + white-label setup

## Production domain
- Domain: fieldworkopsdesk.com
- Production value: `PUBLIC_BASE_URL=https://fieldworkopsdesk.com` (backend env). The preview env keeps the preview URL until the domain is connected.
- Everything derives from PUBLIC_BASE_URL: canonical URLs, og:url/og:image, sitemap.xml, robots.txt Sitemap line, JSON-LD urls, the widget embed snippet + widget API base + widget test page, unsubscribe links and all email links, Stripe Checkout success/cancel + billing-portal return URLs, and the direct Google OAuth redirect URI.
- The SPA itself calls REACT_APP_BACKEND_URL (frontend env). For the custom domain, set it to https://fieldworkopsdesk.com as well.

## Google OAuth (direct mode, optional)
Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET (backend env). Register in Google Cloud Console > APIs & Services > Credentials > OAuth client (Web application):
- Authorized JavaScript origin: https://fieldworkopsdesk.com
- Authorized redirect URI: https://fieldworkopsdesk.com/api/auth/google/callback
Flow: GET /api/auth/google/start?next=/portal -> Google -> GET /api/auth/google/callback. Without both vars, the managed Google sign-in is used unchanged.

## Resend (direct mode, optional)
Set RESEND_API_KEY and EMAIL_FROM_ADDRESS (an address on a domain verified in Resend, e.g. hello@fieldworkopsdesk.com). Sends from "Fieldwork <EMAIL_FROM_ADDRESS>" with reply_to = the client's email. Same 5s throttle, 429/5xx backoff and Idempotency-Key. Without both vars, the managed proxy is used.

## SEO / link previews
- Per-route head (title, description, canonical, robots, Open Graph, Twitter, JSON-LD) comes from frontend/src/seo/routes.json via frontend/plugins/seo/head.js.
  - Dev/preview server: injected server-side by frontend/plugins/seo/middleware.js (also serves /robots.txt and /sitemap.xml).
  - Production build: `yarn build` runs scripts/prerender.js, which writes build/<route>/index.html and build/<route>.html per public route, plus robots.txt, sitemap.xml and 200.html (SPA fallback, noindex).
- OG images: frontend/public/og/{default,home,services,pricing,audit,roi-calculator,try,automations}.png (1200x630). Re-render after a headline font is picked: edit frontend/og/config.json (headline_font.family/css/weight) and run `python3 frontend/og/render.py`.
- Favicons: favicon.ico, favicon.svg, favicon-16x16.png, favicon-32x32.png, apple-touch-icon.png (180), icon-192.png, logo-512.png, site.webmanifest.
- Fonts are self-hosted in frontend/public/fonts (font-display: swap; Fraunces and Schibsted Grotesk preloaded). Asset script: scripts/build_assets.py.
