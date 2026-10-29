# Phase 7 journeys: Google sign-in removed

- JRN-82 (superseded: [JRN-19, JRN-78]): Open the sign-in and sign-up pages.
  expected: There's no "Continue with Google" button and no "or" divider. The heading "Sign in to Fieldwork" and the email+password form remain. Sign up with email+password and sign in still work.
- JRN-83: Call the old Google endpoints (/api/auth/google/session, /api/auth/google/start, /api/auth/google/callback).
  expected: 404 (routes removed). They're not in /api/openapi.json.
- JRN-84: As admin, open a client that was created through Google (no password) and set a temporary password.
  expected: The client can sign in with email + that password.
- JRN-86: On sign-in, click "Forgot password?", enter a registered email.
  expected: "If an account exists for that email, we've sent a reset link. It expires in 1 hour." A branded Fieldwork email arrives with a reset link.
- JRN-87: Enter an unregistered email.
  expected: The same message as JRN-86 (no account enumeration). No email is sent.
- JRN-88: Open the reset link, set a new password (8+ chars), then sign in with it.
  expected: "Your password is updated. Sign in with your new password." The old password no longer works. Other sessions are signed out.
- JRN-89: Reuse the same link, or use a link older than 1 hour.
  expected: "This reset link has expired or was already used." with a button to request a new one.
- JRN-90: Request a reset 6 times in 15 minutes for one email/IP.
  expected: Throttled. The same generic message shows, but no more than 5 emails go out.
- JRN-85: Search the frontend and backend for auth.emergentagent.com and Google auth code.
  expected: 0 user-facing references. The privacy policy no longer mentions Google sign-in.
