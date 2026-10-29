# Phase 5 journeys (JRN-1..JRN-74 remain valid)

- JRN-75: Load every public page and check the page source and network requests.
  expected: No emergent-main.js, no ap.emergent.sh/PostHog, no images from emergentagent.com, no badge. (The preview hostname itself is exempt until the custom domain exists.)
- JRN-76: Open the chatbot builder and copy the snippet.
  expected: The snippet uses PUBLIC_BASE_URL. Changing that env var changes the snippet origin.
- JRN-77: Send a follow-up test email and inspect the rendered HTML.
  expected: The unsubscribe link and all links use PUBLIC_BASE_URL. The footer has no "Emergent".
- JRN-78: With Google credentials unset, click "Continue with Google".
  expected: The current sign-in still works (regression of JRN-19).
- JRN-79: With Resend credentials unset, use "Send test to me".
  expected: The email is still sent through the managed service.
- JRN-80: Open /type.
  expected: Four labeled specimens (Zodiak, Boska, Gambarino, Clash Display) render in their real fonts with Fieldwork headlines. The page is not linked in the nav and has a noindex meta.
- JRN-81: Sign in, sign up, run an audit, open the portal (regression).
  expected: All still work as before.
