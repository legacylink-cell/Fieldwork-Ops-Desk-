# Phase 8 add-on: 14-day free trial of every built tool
Version: phase-8 (trial add-on). Builds on the Part A entitlements (status "trial", trial_caps, tool_active(), tool_limit()).

## Functional requirements
- REQ-175 [event] When a new user signs up, the system shall send a verification email with a link that is valid for 24 hours, and show "Check your inbox to verify your email and start your free trial."
- REQ-176 [state] While the email is unverified, tool pages shall show "Verify your email to start your free trial" with a "Resend email" button (max 5 per hour).
- REQ-177 [event] When the user verifies their email, the system shall start a 14-day trial of every built tool at once with one shared clock.
- REQ-178 [unwanted] If the verification link is expired or used, then the system shall show "This link has expired. We've sent you a new one." and send a new one.
- REQ-179 [always] Each email address shall get one trial only, with the address normalised (lowercase, plus-addressing removed, Gmail dots removed) (interpreted).
- REQ-180 [always] Trial caps shall be: Website Chatbot 50 chats on 1 website; Email Reply Drafter 10 drafts; Review Replies 10 replies; Lead Follow-up 25 emails; Quote Generator 3 quotes; Client Onboarding Docs 2 packs; Invoice Chaser 5 invoices.
- REQ-181 [always] Tools that ship while a user's trial is running shall join that trial with the same end date (interpreted).
- REQ-182 [always] The portal shall show a banner "Free trial: N days left" with a "See pricing" link.
- REQ-183 [always] Each tool shall show a trial usage meter (e.g. "7 of 10 drafts used").
- REQ-184 [unwanted] If a trial cap is reached, then the tool shall show "You've used your trial allowance for {tool}. Get started to keep going." and refuse further use.
- REQ-185 [event] When the trial has 3 days left, the system shall email the user a reminder listing the tools they used.
- REQ-186 [event] When the trial ends, the system shall lock every tool not purchased, and the trial chatbot widget shall stop rendering.
- REQ-187 [always] Data created during the trial (bot settings, drafts, quotes, templates, invoices, leads) shall be kept after the trial so a purchase continues where they left off (interpreted).
- REQ-188 [event] When a trial user buys a tool, the system shall charge the setup fee plus the first month at checkout and switch that tool from trial to paid immediately.
- REQ-189 [always] Trial tools shall not count toward the 3-tool discount.
- REQ-190 [always] The public menu, pricing page and home page shall offer "Start free trial" with the line "Try every tool free for 14 days. No card needed."
- REQ-191 [always] The admin shall see each client's trial status and end date, and be able to extend a trial by 7 days.
- REQ-192 [always] Seeded and existing accounts shall be unaffected (no automatic trial) (interpreted).

## Quality requirements
Q-36 Tag: Trial.Abuse (money)
     Scale: trials obtainable per normalised email; usage beyond caps
     Meter: tester
     Must: 1 / 0  Plan: 1 / 0
Q-37 Tag: Trial.Expiry (money)
     Scale: tools usable after the trial ends without payment
     Meter: tester with a shortened trial (admin/test override)
     Must: 0  Plan: 0
Q-38 Tag: Trial.Clarity
     Scale: minutes for a new user to sign up, verify and draft their first email reply unaided
     Meter: human
     Must: 5  Plan: 2 (estimate)
