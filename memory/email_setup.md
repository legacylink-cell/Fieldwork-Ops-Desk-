# Email setup: send and receive as hello@fieldworkopsdesk.com (Google Workspace)

Follow these steps once. Until the Secrets below are added, the app keeps sending through the managed email service, and Support Triage only gets mail through the admin test endpoint.

## 1. Turn on 2-Step Verification for hello@fieldworkopsdesk.com
1. Sign in to https://myaccount.google.com as hello@fieldworkopsdesk.com.
2. Go to **Security**, then **2-Step Verification**, and turn it on (a phone or an authenticator app is fine).
3. If you can't see this option, a Workspace admin must allow it: Admin console (https://admin.google.com), **Security**, **Authentication**, **2-step verification**, then tick **Allow users to turn on 2-Step Verification**.

## 2. Create an App Password
1. Still signed in as hello@, open https://myaccount.google.com/apppasswords.
2. Name it "Fieldwork" and click **Create**.
3. Copy the 16-character password. Google won't show it again. Remove the spaces when you paste it.
4. If the page says app passwords aren't available, check that 2-Step Verification is on. The admin may also need to allow it under Admin console, **Security**, **Access and data control**, **Less secure apps & app passwords**.

## 3. Add the Secrets in the app (not in chat)
Add these five values in the app's Secrets panel, using exactly these names:

| Name | Value |
|---|---|
| SMTP_HOST | smtp.gmail.com |
| SMTP_PORT | 587 |
| SMTP_USER | hello@fieldworkopsdesk.com |
| SMTP_PASSWORD | the 16-character App Password from step 2 |
| EMAIL_FROM_ADDRESS | hello@fieldworkopsdesk.com |

Once they're saved and the app restarts, every email goes out through Google from hello@fieldworkopsdesk.com:
- Platform emails use the display name "Fieldwork".
- Client emails use the client's business name.
- Admin, Overview, **Email** shows "SMTP" and today's count.

The same login is used to read the inbox over IMAP (imap.gmail.com:993) every 2 minutes.

## 4. Make sure IMAP is on
1. In Gmail as hello@, open **Settings** (gear icon), **See all settings**, **Forwarding and POP/IMAP**.
2. Under **IMAP access**, choose **Enable IMAP** and click **Save Changes**.
3. If the option isn't there, the admin enables it in Admin console, **Apps**, **Google Workspace**, **Gmail**, **End User Access**, **POP and IMAP access**.

## 5. Add the support alias
In the Admin console, go to **Directory**, **Users**, then hello@fieldworkopsdesk.com, **User information**, **Alternate email addresses**, and add **support@fieldworkopsdesk.com**. It's free.

Plus-addresses like support+northside-7k2p@fieldworkopsdesk.com then arrive in the same inbox, and the app files them under the Gmail labels "Fieldwork Triage/<client>".

## 6. Turn on DKIM (signing)
1. Admin console, **Apps**, **Google Workspace**, **Gmail**, **Authenticate email**.
2. Pick fieldworkopsdesk.com and click **Generate new record** (2048-bit, prefix `google`).
3. Google shows a DNS TXT record:
   - **Host/Name:** `google._domainkey`
   - **Value:** a long string starting with `v=DKIM1; k=rsa; p=...`
4. Add that TXT record at your domain's DNS provider. It can take up to 48 hours to show up, usually under an hour.
5. Come back to **Authenticate email** and click **Start authentication**. The status should change to "Authenticating email with DKIM".

## 7. SPF record
Add, or update, one TXT record on the root of the domain (Host `@`):

```
v=spf1 include:_spf.google.com ~all
```

Only one SPF record is allowed. If one already exists, add `include:_spf.google.com` to it instead of creating a second.

## 8. DMARC record
Add a TXT record with Host `_dmarc`:

```
v=DMARC1; p=none; rua=mailto:hello@fieldworkopsdesk.com
```

Start with `p=none` to collect reports. Once a couple of weeks of reports show SPF and DKIM passing, you can move to `p=quarantine`.

## 9. Check it works
1. Use **Forgot password** on the site with a Gmail address you can open.
2. In Gmail, open the email, click the three dots, then **Show original**.
3. SPF, DKIM and DMARC should all say **PASS**, and From should be `Fieldwork <hello@fieldworkopsdesk.com>`.
4. In Admin, **Email** should show "SMTP" with a count of 1.

## Limits and what happens when things go wrong
- **Daily cap:** Google allows about 2,000 emails a day per user, and the app stops at 1,800.
  - Follow-ups and reports pause first, at 1,700.
  - Reminders and invoice chasing continue to 1,800.
  - Sign-in and password emails can use the rest, up to 1,950.
  - Anything paused goes out after midnight UTC. Admin shows a warning from 80% (1,440).
- **Wrong or revoked app password:** Admin shows "Email login failed. Check the app password." and the app falls back to the managed service for 15 minutes, then tries Google again.
- **Bounces:** when Google sends a bounce notice to hello@, the matching email is marked Bounced and that recipient's remaining follow-up steps stop.
