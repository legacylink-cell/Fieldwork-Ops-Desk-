# Phase 4 journeys (JRN-1..JRN-55 remain valid)

- JRN-56: As a Starter client (Brightline), open Tools.
  expected: Email drafter, Review replies and Follow-ups are shown locked with "Available on Growth and Pro" and an upgrade button.
- JRN-57: As a Growth client (Northside), set the brand voice (description, tone Friendly, sign-off "Maya", avoid "cheap").
  expected: Saved. Shown on the tools pages.
- JRN-58: Paste a customer email asking to reschedule, pick "Answer", click Draft reply.
  expected: An editable reply in a friendly tone, signed "Maya", with no "cheap" and no invented facts. The model name is shown. Copy and Regenerate work.
- JRN-59: Click Draft reply with an empty email.
  expected: "Paste the email you want to reply to".
- JRN-60: Paste a 1-star Google review about a long wait, generate.
  expected: An apologetic, non-defensive reply offering to take it offline. No invented refund or discount.
- JRN-61: Paste a 5-star Yelp review, generate.
  expected: A warm thank-you reply in the brand voice.
- JRN-62: Change the model to each of Claude Sonnet 5.5, GPT 5.5 and Gemini 3.1 Pro and generate once per tool.
  expected: All succeed. The shown model matches the setting.
- JRN-63: Open the history of each tool.
  expected: The latest drafts are listed, newest first.
- JRN-64: Create a 2-step sequence (step 1 after 1 minute, step 2 after 2 minutes) using "Write it for me" for step 1, with {first_name} in the body. Switch it On.
  expected: Saved. Step 1 is drafted in the brand voice. The sequence shows "On".
- JRN-65: Click "Send test to me".
  expected: A real email arrives (Resend accepted; status shown as sent).
- JRN-66: Add a lead manually with a valid email the tester controls/inspects.
  expected: The lead is enrolled. Step 1 is "Scheduled", then becomes "Sent" within about 2 minutes of the due time with {first_name} filled in. Then step 2 is sent.
- JRN-67: Add the same lead again, then an invalid email.
  expected: "That email is invalid or already enrolled" for both.
- JRN-68: Trigger a chatbot lead (booking intent + name/email in the widget) while the sequence is On.
  expected: That lead appears enrolled in the sequence.
- JRN-69: Open the unsubscribe link from a sent email.
  expected: "You're unsubscribed." The remaining steps show "Stopped" and are never sent.
- JRN-70: Mark an enrolled lead "Stop".
  expected: The remaining steps show "Stopped".
- JRN-71: As admin, suspend the client while steps are scheduled.
  expected: No sends happen while suspended.
- JRN-72: As client A, fetch client B's sequence/lead/history by ID.
  expected: 404.
- JRN-73: Restart the backend while steps are scheduled.
  expected: Each step is sent exactly once after the restart.
- JRN-74: Exceed the monthly email cap (lowered for a test client).
  expected: "You've reached this month's email limit". No further sends.
