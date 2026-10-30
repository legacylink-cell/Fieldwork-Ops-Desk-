# Phase 8 trial journeys

- JRN-118: Sign up with delivered+trial1@resend.dev.
  expected: "Check your inbox to verify your email and start your free trial." Tools show "Verify your email to start your free trial" with a Resend button.
- JRN-119: Open the verification link.
  expected: The portal shows "Free trial: 14 days left". Every built tool is unlocked with usage meters.
- JRN-120: Open a used or expired verification link.
  expected: An unverified user sees "This link has expired. We've sent you a new one." and gets a new link. An already-verified user sees "Your email is already verified. Sign in to continue." with no email sent.
- JRN-121: Sign up again with delivered+trial1+x@resend.dev, or with the same address in different case.
  expected: The account can be created, but no second trial starts (interpreted: it shows the trial as already used, with "Get started" options).
- JRN-122: In the trial, use the Email Reply Drafter 10 times, then try an 11th.
  expected: The meter shows "10 of 10 drafts used". The 11th is refused with "You've used your trial allowance for Email Reply Drafter. Get started to keep going."
- JRN-123: Set up the trial chatbot, add a 2nd website.
  expected: Refused (the trial allows 1 website). Chats stop at 50 with the limit message.
- JRN-124: Shorten the trial with the test override so 3 days remain.
  expected: A reminder email is sent once, listing the tools used.
- JRN-125: Expire the trial.
  expected: All unpurchased tools lock. The widget stops rendering. Previously created data is still visible.
- JRN-126: During the trial, buy Review Replies with 4242.
  expected: Checkout charges $600 + $39. Review Replies becomes Active (paid) with paid limits. The other tools stay in trial. No 15% discount from trial tools.
- JRN-127: As admin, extend a client's trial by 7 days.
  expected: The banner shows 7 more days. The tools stay unlocked.
- JRN-128: Logged out, open Home, Pricing and the menu.
  expected: "Start free trial" and "Try every tool free for 14 days. No card needed." are shown. Northside/Brightline seeded accounts are unchanged.
