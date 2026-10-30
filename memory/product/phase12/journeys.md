# Phase 12 journeys

- JRN-170: Admin opens Overview with seeded records. expected: "Sales" strip at the top shows Total sales, Revenue collected, This month, Monthly recurring revenue, matching the seeded data to the cent.
- JRN-171: Seeded client with 3 renewing paid tools. expected: MRR includes those three monthly prices with 15% off.
- JRN-172 (interpreted): Seeded trial, comped, past-due and cancellation-pending tools. expected: none of them add to MRR.
- JRN-173 (interpreted): Seeded refunded payment. expected: Revenue collected and This month drop by the refunded amount; Total sales count unchanged.
- JRN-174 (interpreted): Payment dated last month. expected: counted in Revenue collected, not in This month.
- JRN-175 (interpreted): In production mode, test-mode records exist. expected: they are not counted. In preview the "Preview shows test sales only" line shows.
- JRN-176: No sales records. expected: $0 values and "No live sales yet. Your first one will show up here."
- JRN-177: Client user or anonymous calls the sales summary API. expected: 403 / 401, no numbers returned.
- JRN-178: Overview at 390px. expected: strip wraps cleanly, no sideways scroll, no em/en dashes.
