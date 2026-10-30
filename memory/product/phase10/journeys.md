# Phase 10 journeys

- JRN-149: With SMTP not configured, use any send.
  expected: Sending works as today (managed fallback). The admin shows mailer "Managed".
- JRN-150: Configure SMTP (human: the app password in env), send a password reset to mzeid80@gmail.com.
  expected: From is hello@fieldworkopsdesk.com with display name "Fieldwork". SPF/DKIM/DMARC pass in Show original. The admin shows mailer "SMTP" and a count of 1.
- JRN-151: Send a quote as Northside via SMTP.
  expected: The display name is "Northside Dental", the address is hello@fieldworkopsdesk.com and Reply-To is the client's email.
- JRN-152: Simulate daily count = 1,800.
  expected: Further non-auth sends are queued for the next day. Auth emails still send up to the hard cap. The admin warning shows from 80%.
- JRN-153: Inject a bounce DSN for a follow-up recipient.
  expected: That send is marked Bounced with the reason. The next steps for that lead stop.
- JRN-154: As Northside with Support Triage, open the setup page.
  expected: The private address support+<tag>@fieldworkopsdesk.com and instructions for Gmail, Outlook and others are shown.
- JRN-155: Inject a Gmail forwarding-confirmation email for that address.
  expected: The setup page shows the confirmation code and link.
- JRN-156: Inject 6 sample support emails (urgent outage, billing question, simple question, angry complaint, sales enquiry, newsletter) via the test endpoint.
  expected: Each appears under Northside with a sensible category/priority, a one-line summary and a brand-voice draft with no invented facts ("[To confirm: ...]" where needed).
- JRN-157: Inject an email with an unknown tag, an auto-reply and a mailer-daemon message.
  expected: Unknown → Unmatched (not shown to any client). The auto-reply and mailer-daemon are ignored.
- JRN-158: Open a message, edit the draft leaving "[To confirm", click Send.
  expected: "Fill in the [To confirm] parts before sending."
- JRN-159: Fix the draft and Send reply (to a delivered+x@resend.dev sender).
  expected: Sent with "Re: <subject>", the client display name and Reply-To. The status is Done.
- JRN-160: Filter by Urgent, search by sender, change a category, Mark done.
  expected: The list updates correctly.
- JRN-161: Urgent alerts on + an urgent email injected; then run the digest.
  expected: An instant alert email to the client. The digest lists counts by category and open urgent items.
- JRN-162: Trial user processes 20 emails, then a 21st arrives.
  expected: The 21st isn't processed and the client sees the trial-cap message on the dashboard.
- JRN-163: As client A, fetch client B's triage message by ID.
  expected: 404.
- JRN-164: View the triage dashboard and message view at 390px.
  expected: No overflow. Usable.
