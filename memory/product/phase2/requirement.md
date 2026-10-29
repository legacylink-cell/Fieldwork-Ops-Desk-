# Phase 2: Accounts, client portal, automation menu, admin
Version: phase-2
Goal: Clients log in (email+password or Google) to a portal that proves Fieldwork's value: projects, active automations, a running hours/$ saved counter, invoices and messages. Clients request done-for-you automations from a menu. The Fieldwork team runs everything from an admin panel. See ../overview.md. Builds on phase 1 (leads + audit reports already stored).

## Functional requirements
- REQ-20 [event] When a visitor signs up with name, company, email and password, the system shall create a client account and open the portal.
- REQ-21 [unwanted] If the email is already registered, then the system shall show "An account with this email already exists".
- REQ-22 [unwanted] If the password is under 8 characters, then the system shall block signup with "Use at least 8 characters".
- REQ-23 [event] When a user signs in with valid email+password, the system shall open their portal (client) or admin panel (admin).
- REQ-24 [unwanted] If credentials are wrong, then the system shall show "Email or password is incorrect".
- REQ-25 [event] When a user chooses "Continue with Google", the system shall sign them in via Emergent-managed Google auth, creating a client account on first use.
- REQ-26 [unwanted] If Google sign-in is cancelled or fails, then the system shall return to the login page with "Google sign-in didn't complete — try again".
- REQ-27 [event] When a client signs up with an email that has prior audit reports, the system shall attach those reports to the account's portal (interpreted).
- REQ-28 [always] The portal shall show the client's projects with status (Scoping, Building, Live, Paused).
- REQ-29 [always] The portal shall show the client's active automations with name, status and hours saved/week.
- REQ-30 [always] The portal shall show a total hours saved and $ saved to date, computed from admin-entered savings entries.
- REQ-31 [always] The portal shall show a monthly savings chart from savings entries.
- REQ-32 [always] The portal shall list invoices (number, date, amount, status Paid/Due) entered by admin (interpreted: display-only, no payment in this phase).
- REQ-33 [event] When a client sends a message, the system shall show it in the thread for that client and in the admin inbox.
- REQ-34 [event] When an admin replies, the system shall show the reply in that client's thread.
- REQ-35 [always] The automation menu shall show catalog cards with name, description, setup price, monthly price, expected hours saved/week and a "Request this" button.
- REQ-36 [always] The automation menu shall be visible publicly at /automations and inside the portal (interpreted).
- REQ-37 [event] When a logged-out visitor clicks "Request this", the system shall send them to sign up/sign in and then return them to the request.
- REQ-38 [event] When a client requests an automation with a note, the system shall create a request with status "Requested" visible in the portal and admin.
- REQ-39 [event] When an admin changes a request's status (Requested, Scoping, Quoted, In progress, Live, Declined), the system shall show the new status to the client.
- REQ-40 [always] The admin panel shall list leads (audit + contact) with source, date and a link to the audit report.
- REQ-41 [always] The admin panel shall let admins create/edit clients' projects, automations, savings entries and invoices.
- REQ-42 [always] The admin panel shall let admins create, edit, hide and delete catalog items.
- REQ-43 [unwanted] If a non-admin calls any admin endpoint, then the system shall return 403.
- REQ-44 [unwanted] If a client requests another client's data by ID, then the system shall return 404.
- REQ-45 [always] GET /api/leads shall require admin auth.
- REQ-46 [event] When a user clicks "Sign out", the system shall end the session and return to the home page.
- REQ-47 [always] The header shall show "Sign in" when logged out and "Portal" (or "Admin") when logged in.
- REQ-48 [always] Portal and admin shall keep the phase-1 editorial design language.

## Quality requirements
Q-8  Tag: Security.TenantIsolation (exposure)
     Scale: cross-client records readable
     Meter: tester, 2 clients + direct ID calls
     Must: 0  Plan: 0
Q-9  Tag: Security.AdminGate (exposure)
     Scale: admin endpoints reachable by client/anon
     Meter: tester, all admin routes
     Must: 0  Plan: 0
Q-10 Tag: Portal.Speed
     Scale: seconds from login to portal rendered
     Meter: tester, 3 runs
     Must: 3  Plan: 1.5
Q-11 Tag: Portal.Accuracy (trust)
     Scale: mismatch between the savings total shown and the sum of entries
     Meter: tester
     Must: 0  Plan: 0
Q-12 Tag: Portal.Usability
     Scale: minutes for a first-time client to find savings + request an automation unaided
     Meter: human
     Must: 3  Plan: 1 (estimate)
Q-13 Tag: Responsive.Mobile
     Scale: portal/admin pages with horizontal overflow at 390px
     Meter: tester
     Must: 0  Plan: 0
