# Phase 15: Admin free access toggles
Version: phase-15

Goal: the admin can switch any automation on or off for any client at no charge, including lifetime access. Builds on the existing "comp" capability (POST /api/admin/clients/{uid}/tools/{slug}/comp).

## Functional requirements
- REQ-500 [always] Admin → client detail shall show a "Free access" list with one on/off toggle per catalog tool (all 11).
- REQ-501 [event] When the admin turns a tool on, the system shall unlock it for that client immediately with label "Included" and no charge.
- REQ-502 [always] Free access shall default to "Lifetime" (no end date); the admin may optionally set an end date (interpreted).
- REQ-503 [event] When an end date passes, the system shall turn the free access off and the tool locks unless the client pays.
- REQ-504 [event] When the admin turns a tool off, the system shall remove access immediately; the client's data for that tool is kept.
- REQ-505 [unwanted] If the client already pays for that tool, then the toggle shall show "Paid by client" and warn "They already pay for this. Turning on free access will not cancel their subscription." (interpreted).
- REQ-506 [always] Free-access tools shall use paid usage limits, not trial caps (interpreted).
- REQ-507 [always] Free-access tools shall not count toward the 3+ tool discount, MRR, sales or sale alerts.
- REQ-508 [always] Each toggle change shall be logged with admin, time, tool and on/off, shown on the client detail page.
- REQ-509 [always] The client's Tools & billing page shall show "Included" with no Get started button for free-access tools; if lifetime, "Included, no end date", else "Included until {date}".
- REQ-510 [always] Only admins can change free access; non-admin calls get 403.
- REQ-511 [always] An "All tools" switch shall turn every tool on or off for that client in one action, with a confirmation.

# Journeys
- JRN-230: Admin opens a client, turns Quote Generator on. expected: client sees it "Included, no end date" and can use it; no checkout, no sale alert, MRR unchanged.
- JRN-231: Admin sets an end date in the past via test hook / tomorrow then time passes. expected: access ends, tool shows Get started again.
- JRN-232: Admin turns it off. expected: tool locked immediately, data kept, log entry recorded.
- JRN-233: Client already paying for a tool. expected: "Paid by client" and the warning shown.
- JRN-234: "All tools" on. expected: all 11 Included after confirming.
- JRN-235: Client user calls the free-access API. expected: 403.
- JRN-236: Admin client page at 390px. expected: toggles usable, no sideways scroll, no em/en dashes.
