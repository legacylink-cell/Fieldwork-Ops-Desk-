# Phase 23: Pre-rendered HTML, real H1s, phone and homepage contact
Version: phase-23

Goal: every public route serves complete, real HTML on the first request (content, its own title, meta description and exactly one H1), so crawlers, link previews and diagnosis tools see the page without running JavaScript. Visitors can call or contact Fieldwork straight from the homepage.

## Pre-rendering
- REQ-1300 [always] At build time, a static HTML generator that does not depend on Chrome or a headless browser (e.g. React server rendering with a static router in Node) shall write one HTML file per public route containing the full page body, not an empty root.
- REQ-1301 [always] Public routes covered: /, /services, /automations and every /automations/{slug}, /pricing, /faq, /about, /how-we-work (or the actual path), /contact, /audit, /roi-calculator, /reports/sample, /try, /privacy, /terms, and any other public route in the sitemap.
- REQ-1302 [always] Each file shall have its own unique title, meta description, canonical, Open Graph and Twitter tags and structured data (already defined per route), and exactly one H1 that states what the page is about.
- REQ-1303 [always] Prices, discount and trial numbers in pre-rendered HTML shall come from the stored pricing at build time, and the page shall refresh them after load so a later admin price change shows without waiting for a rebuild (interpreted).
- REQ-1304 [always] The browser shall take over the pre-rendered page without a visible flash or layout shift and without hydration errors in the console.
- REQ-1305 [always] Interactive parts (calculator, audit form, booking modal, FAQ search, accordion) shall still work after load; the FAQ HTML shall contain every question and answer.
- REQ-1306 [always] Portal, admin and other private routes are not pre-rendered and keep noindex.
- REQ-1307 [always] The deployed server shall return the route's own HTML file for a direct request (e.g. curl /pricing returns the pricing HTML with status 200), unknown routes return a real 404 page with status 404, and the sitemap lists only real routes.
- REQ-1308 [always] The generator shall run automatically as part of the normal build so a normal Republish ships it; if it fails, the build fails loudly rather than shipping empty pages.

## H1
- REQ-1310 [always] Every public page shall have exactly one H1 in the served HTML; other headings use H2/H3 in order. Visual design stays the same.

## Phone and contact
- REQ-1320 [always] The phone number (908) 300-7491 shall appear as a tappable link (tel:+19083007491) in the site header (visible on mobile as a call icon or short label) and in the homepage hero, plus the footer and Contact page.
- REQ-1321 [always] The email hello@fieldworkopsdesk.com shall appear as a mailto link in the footer and Contact page (already present: confirm).
- REQ-1322 [always] The homepage shall include a short contact section near the end: a small form (name, email, optional phone, message) that saves as a Contact form lead exactly like the Contact page, plus the phone link, email link and the "Book a 20-minute discovery call" button.
- REQ-1323 [always] Structured data (Organization/LocalBusiness) shall include the telephone and email; the FAQ "Who do I contact?" answer shall include the phone number.
- REQ-1324 [always] American English, no em/en dashes, works at 390px, Prod data impact none.

# Journeys
- JRN-310: curl / and curl each public route without JavaScript. expected: full page text, unique title and description, exactly one H1, status 200.
- JRN-311: curl /faq. expected: every question and answer present in the HTML.
- JRN-312: curl a made-up route. expected: 404 status with the 404 page.
- JRN-313: Open / in a browser. expected: no flash, no hydration errors in the console, calculator and booking still work.
- JRN-314: Admin changes a price after deploy. expected: /pricing shows the new price after load.
- JRN-315: On a phone, tap the phone link in the header and in the hero. expected: opens the dialer with 908 300 7491.
- JRN-316: Submit the homepage contact form. expected: confirmation shown; lead appears in Admin Leads with source Contact form.
- JRN-317: Link preview check (OG tags in served HTML) for /, /pricing, /faq. expected: correct title, description and image.
