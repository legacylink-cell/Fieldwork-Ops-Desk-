# Connect Google Calendar: owner setup guide

The "Connect Google Calendar" button on the Appointments page stays hidden until both secrets below are set. Pasting a calendar link keeps working the whole time.

## Secret names
- `GOOGLE_CALENDAR_CLIENT_ID`
- `GOOGLE_CALENDAR_CLIENT_SECRET`

Set both through the secrets card, with separate preview (test) and live values if you use different OAuth clients. One OAuth client can hold both redirect URIs.

## Redirect URIs (add every one you use)
Formula: `{PUBLIC_BASE_URL}/api/google-calendar/callback`
- Preview: `https://pine-ridge-preview-1--91glv40b.preview.emergentagent.com/api/google-calendar/callback`
- Production: `https://fieldworkopsdesk.com/api/google-calendar/callback` (the same domain as production `PUBLIC_BASE_URL`)

## 1. Create the Google Cloud project
1. Sign in at https://console.cloud.google.com with the Google account that should own the app (a Mo Studio account, not a client's).
2. Select project, New project, name it "Fieldwork", Create.
3. APIs and Services, Library, search "Google Calendar API", Enable.

## 2. OAuth consent screen (Google Auth Platform)
1. APIs and Services, OAuth consent screen (or "Google Auth Platform", Branding).
2. User type: External.
3. App name: Fieldwork. User support email: your support address. Logo: optional (a logo triggers brand review).
4. App domain: homepage `https://fieldworkopsdesk.com/`, privacy policy `https://fieldworkopsdesk.com/privacy`, terms `https://fieldworkopsdesk.com/terms`.
5. Authorized domains: fieldworkopsdesk.com. Google only accepts domains you can verify, so a preview address on emergentagent.com can't be added. Test the button on production with a test user, or ask Google Cloud to accept the preview redirect URI while the app is in Testing (it may refuse).
6. Developer contact email: yours.

## 3. Scopes (Data access)
Add exactly these:
- `openid`
- `https://www.googleapis.com/auth/userinfo.email` (shows which Google account is connected)
- `https://www.googleapis.com/auth/calendar.readonly` (sensitive scope: read events and the calendar list)

The app never asks for write access.

## 4. Credentials
1. APIs and Services, Credentials, Create credentials, OAuth client ID.
2. Application type: Web application. Name: Fieldwork web.
3. Authorized redirect URIs: the URIs above. No JavaScript origins are needed (the flow runs on the server).
4. Create, then copy the client ID and client secret into the two secrets.

## 5. Test users (before verification)
- Audience (or OAuth consent screen), Test users, Add users: each client's Google address, for example design@mozeid.com. Up to 100.
- While the app is in Testing, only these users can connect, Google shows an "unverified app" notice, and refresh tokens expire after 7 days (clients would have to reconnect weekly). Publishing the app ends the 7-day expiry.

## 6. Verification checklist (to remove the notice and the 100-user limit)
`calendar.readonly` is a sensitive scope, so Google reviews the app. You need:
- Your domain verified in Google Search Console, owned by the same Google account.
- Homepage on that domain describing Fieldwork and what the calendar access is for.
- Privacy policy on the same domain that explains Google data use (see "Privacy wording to add" below).
- A short demo video (unlisted YouTube): sign in on the Appointments page, the consent screen with the scope, picking calendars, synced appointments and reminders, and Disconnect.
- A written justification: "Read-only access to the calendars the user picks, so we can email their customers appointment reminders. We never change events."
- Then: Audience, Publish app, and Verification center, Prepare for verification. Review usually takes a few days to a few weeks.

## How it behaves
- Sync runs every 15 minutes (every minute with admin test timing), with the same rules as the link: customer email from guests, then the description; all-day, canceled and declined events skipped; the keyword filter applies.
- An appointment already in from the calendar link or Cal.com or Calendly isn't added twice (same customer email and start time).
- Tokens are encrypted at rest (Fernet, key derived from `JWT_SECRET`). If `JWT_SECRET` changes, connected clients must connect again.
- Disconnect revokes the token at Google and deletes it. Appointments already created stay, with their reminders.

## Privacy wording (added to /privacy as "Google Calendar data" on 2026-11-06)
The Privacy Policy should add, before publishing the app:
- That with the client's permission Fieldwork reads their Google Calendar events and calendar list (read-only) to schedule reminder emails, and nothing else.
- The Limited Use disclosure: "Fieldwork's use and transfer of information received from Google APIs will adhere to the Google API Services User Data Policy, including the Limited Use requirements."
- That Google data isn't sold, used for ads, or used to train AI models, and humans don't read it except for security, support at the client's request, or legal reasons.
- That access can be removed in the portal (Disconnect) or at https://myaccount.google.com/permissions, and the stored tokens are deleted on disconnect.
