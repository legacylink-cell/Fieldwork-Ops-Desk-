# Go-live checklist (Fieldwork, fieldworkopsdesk.com)

## 1. Production secrets / env (set in the deployment, never in chat)
| Key | Production value |
|---|---|
| APP_ENV | `production` (turns off every test-only route, test UI and all seeders) |
| PUBLIC_BASE_URL | `https://fieldworkopsdesk.com` (links in emails, Stripe redirects, CORS) |
| APP_PUBLIC_URL | `https://fieldworkopsdesk.com` |
| CORS_ORIGINS | `https://fieldworkopsdesk.com,https://www.fieldworkopsdesk.com` (comma list, no `*`) |
| OWNER_ADMIN_EMAIL | `hello@fieldworkopsdesk.com` |
| STRIPE_API_KEY / STRIPE_SECRET_KEY | live secret key (see stripe_live_setup.md) |
| STRIPE_WEBHOOK_SECRET | secret of the live webhook endpoint `https://fieldworkopsdesk.com/api/stripe/webhook` |
| SMTP_HOST / SMTP_PORT | `smtp.gmail.com` / `587` |
| SMTP_USER / SMTP_PASSWORD | `hello@fieldworkopsdesk.com` / Google App Password (see email_setup.md) |
| EMAIL_FROM_ADDRESS | `hello@fieldworkopsdesk.com` |
| IMAP_HOST / IMAP_USER / IMAP_PASSWORD | `imap.gmail.com` / same user / same App Password (Support Triage) |
| REACT_APP_BACKEND_URL | only if the platform does not set it: `https://fieldworkopsdesk.com` |
| MONGO_URL / DB_NAME | provided by the platform for the production database (do not copy the preview values) |

Preview keeps `APP_ENV=preview` (default) so test fixtures, demo clients and the old test admin keep working.

## URGENT: first deploy went out with preview settings
The live site reported {"test_tools": true}, and the old admin and demo logins worked. Fix:
1. Set APP_ENV=production on the deployment, or at minimum ALLOW_PROD_CLEANUP=true, then redeploy.
2. Go to https://fieldworkopsdesk.com/forgot-password, reset hello@fieldworkopsdesk.com and set your own password. This alone disables admin@fieldwork.co, revokes its sessions and stops demo seeding on every later restart, whatever APP_ENV says.
3. Sign in as hello@, open Admin > Production cleanup, check the counts, type DELETE TEST DATA and click Apply cleanup.

## 2. Order of steps
1. Set the secrets above on the deployment (APP_ENV=production first).
2. Deploy. On startup production only syncs the catalog, creates the owner admin `hello@fieldworkopsdesk.com` with a random unknown password, deletes the old test admin, and generates the public sample audit report. No demo data is seeded.
3. Connect the custom domain fieldworkopsdesk.com (see domain_setup.md) and wait for TLS.
4. Go to `https://fieldworkopsdesk.com/forgot-password`, enter hello@fieldworkopsdesk.com, set your own password from the email.
5. Database cleanup (safety net; the production DB is separate and starts clean):
   `cd /app/backend && python scripts/prod_cleanup.py` (dry run, lists counts), then `python scripts/prod_cleanup.py --apply`.
   Before any real customers exist you may add `--all-pre-launch` to also wipe every lead, report, log and checkout record (keeps catalog, sample report, owner admin). Never run `--all-pre-launch` after launch.
6. Stripe: switch to live keys, confirm the live webhook endpoint and secret (stripe_live_setup.md).
7. Google Workspace: App Password, DKIM, SPF, DMARC, IMAP on (email_setup.md).

## 3. Post-launch checks
- `GET https://fieldworkopsdesk.com/api/meta` returns `{"test_tools": false}`.
- `/api/test-feeds/x.ics`, `/api/widget-test/x`, `/api/admin/triage/inject` return 404. `/type` shows Not found.
- Admin > client detail shows no "Test: set days left" input and no "Test timing" checkbox.
- `/privacy` and `/terms` show Le Grand Chevalier LLC, Dallas-Fort Worth, Texas, hello@fieldworkopsdesk.com, effective October 30, 2026, no bracketed placeholders. Footer reads "© 2026 Le Grand Chevalier LLC, DBA Fieldwork".
- Sign in as hello@fieldworkopsdesk.com works after the reset; admin@fieldwork.co cannot sign in.
- "See a sample report" opens the sample audit.
- Admin > Mailer status shows SMTP active, today's count, no last error. Send a password reset to yourself and check DKIM=pass, SPF=pass in Gmail "Show original".
- Support Triage: send a test email to a client's tag address, confirm it appears within a few minutes.
- Stripe live checkout for one tool with a real card, then refund; the terms line names Fieldwork, a DBA of Le Grand Chevalier LLC.
- Embed the chat widget on an outside site and confirm it answers (widget CORS is open, no cookies).
