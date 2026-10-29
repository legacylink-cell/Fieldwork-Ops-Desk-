# Phase 2 journeys (phase-1 journeys JRN-1..JRN-14 remain valid)

- JRN-15: Sign up with name, company, email, password (8+ chars).
  expected: The portal opens with the client's company name. The header shows "Portal".
- JRN-16: Sign up again with the same email.
  expected: "An account with this email already exists".
- JRN-17: Sign up with a 5-character password.
  expected: "Use at least 8 characters". No account is created.
- JRN-18: Sign out, then sign in with a wrong password, then with the correct one.
  expected: Wrong → "Email or password is incorrect". Correct → the portal opens. Sign out returns home and the header shows "Sign in".
- JRN-19: Click "Continue with Google".
  expected: Redirects to the Emergent Google auth flow. On return the user is in the portal (human-verify the full Google round trip).
- JRN-20: Run an audit with email X, then sign up with email X.
  expected: That audit report appears in the portal under "Your audits". (interpreted)
- JRN-21: Log in as the seeded demo client.
  expected: The portal shows 2 projects with statuses, 3 active automations with hours/week, totals for hours and $ saved equal to the sum of the savings entries, a monthly chart and an invoice list with Paid/Due.
- JRN-22: As the demo client, send a message "Can we add SMS reminders?"; then as admin reply "Yes — scoping this week".
  expected: The admin inbox shows the client message. The client thread shows the admin reply.
- JRN-23: Logged out, open /automations, click "Request this" on Invoice Chaser.
  expected: Sent to sign in. After sign-in the user returns to the request for Invoice Chaser.
- JRN-24: As a client, request "Invoice Chaser" with a note.
  expected: The request appears in the portal with status "Requested" and in the admin requests list.
- JRN-25: As admin, change that request to "Quoted".
  expected: The client portal shows "Quoted".
- JRN-26: As admin, add a savings entry of 10 hours / $300 to the demo client.
  expected: The client's totals increase by exactly 10 h and $300.
- JRN-27: As admin, add a project, an automation and an invoice to a client.
  expected: Each appears in that client's portal.
- JRN-28: As admin, create a catalog item, edit its price, hide it, then delete another.
  expected: Edits show on /automations. The hidden item is not shown publicly. The deleted item is gone.
- JRN-29: As admin, open Leads.
  expected: Audit and contact leads are listed with source and date. Audit leads link to their report.
- JRN-30: Call GET /api/leads and any admin endpoint as anonymous and as a client.
  expected: 401/403 respectively.
- JRN-31: As client A, request client B's project/message/invoice by ID.
  expected: 404. Nothing of B's is visible.
- JRN-32: As a new client with no data, open the portal.
  expected: Friendly empty states (e.g. "No projects yet — request an automation to get started") with a link to the menu.
- JRN-33: View the portal and admin at 390px.
  expected: No horizontal overflow. Navigation is usable.
