# Phase 1 journeys

- JRN-1: Open the home page, scroll through, use the header nav to visit each page.
  expected: Home, Services, How We Work, Pricing, About, Audit, ROI Calculator and Contact all load. Editorial look (serif headlines, paper tone, one accent). No "Made with Emergent" badge anywhere. No copy saying the site was built or written by AI.
- JRN-2: Open Services.
  expected: Six service lines are shown: Strategy, Automation, Assistants & Agents, Process Optimization, Content, CRM Integration, each with a description.
- JRN-3: Start the audit, enter a real website URL, answer all questions (e.g. 40 invoices/week × 10 min, $30/hr), pick "Claude Sonnet 5.5", enter an email, submit.
  expected: A report opens at a unique URL showing opportunities with hours/week each, total hours/week, total $/year with the math shown (labeled estimate) and a 30/60/90-day roadmap that references the business.
- JRN-4: Repeat JRN-3 with "GPT 5.5", then with "Gemini 3.1 Pro".
  expected: Each produces a full report. The report shows which model was used.
- JRN-5: Recompute the report totals from the entered answers.
  expected: The line items and totals match volume × minutes × automation % × hourly cost exactly. Totals equal the sum of the line items.
- JRN-6: Run the audit with an unreachable URL (e.g. https://nonexistent-domain-xyz123.com).
  expected: The report still generates with the note "We couldn't read your website, so this report is based on your answers."
- JRN-7: Run the audit with no URL.
  expected: The report generates from the answers alone.
- JRN-8: Try to submit the audit with an empty or invalid email.
  expected: Submit is blocked with "Enter a valid email so we can save your report".
- JRN-9: Copy the report URL and open it in a new browser session.
  expected: The same report renders. The report ID is random (not sequential).
- JRN-10: Open the ROI Calculator and move each slider.
  expected: Hours/week, $/year and payback months update instantly with no button press. Values are consistent with the formula.
- JRN-11: Submit the contact/consultation form with name, email, company and message.
  expected: Shows "Thanks — a real person will reply within one business day." The lead is stored (visible through the API).
- JRN-12: Submit the contact form empty.
  expected: Inline errors on required fields. Nothing is submitted.
- JRN-13: View every page at 390px mobile width.
  expected: No horizontal overflow. Nav collapses to a menu. Calculator sliders are usable.
- JRN-14: Read the generated report text.
  expected: No "As an AI", "language model" or similar self-references.
