# Phase 1: Public site + lead engine
Version: phase-1
Goal: A cutting-edge, human-feeling editorial website for Fieldwork where a visitor can run an instant Automation Audit, play with a live ROI calculator and book a consultation, with every lead stored. See ../overview.md for brand, UI rules and integrations.

## Functional requirements
- REQ-1 [always] The system shall serve pages Home, Services, How We Work, Pricing, About, Audit, ROI Calculator and Contact, linked from a persistent header nav.
- REQ-2 [always] The Services page shall list six service lines: Strategy, Automation, Assistants & Agents, Process Optimization, Content, CRM Integration.
- REQ-3 [always] The system shall not show any "Made with Emergent" badge.
- REQ-4 [always] The site copy and meta shall contain no claim that the site or its copy was built or written by AI (interpreted).
- REQ-5 [event] When a visitor starts the audit, the system shall show a stepped questionnaire with an optional website URL field and 8–10 operations questions (team size, avg hourly cost, tools used, weekly volumes and minutes per task for leads, invoices, support emails, scheduling, data entry, reporting).
- REQ-6 [always] The audit shall let the visitor pick the model: "Claude Sonnet 5.5", "GPT 5.5" or "Gemini 3.1 Pro".
- REQ-7 [event] When the visitor submits the audit with an email, the system shall generate a report and redirect to a unique shareable report URL.
- REQ-8 [unwanted] If the email is missing or invalid, then the system shall block submit with "Enter a valid email so we can save your report".
- REQ-9 [always] The report shall show per-opportunity hours/week saved, a total hours/week, a total $/year and the math used (volume × minutes × automation % × hourly cost).
- REQ-10 [always] The report's numbers shall be computed by the backend from the answers, never by the model.
- REQ-11 [always] The report shall show a prioritized 30/60/90-day roadmap written by the selected model.
- REQ-12 [event] When a URL is provided, the system shall fetch the site text to tailor the report to the business.
- REQ-13 [unwanted] If the URL cannot be read, then the system shall still produce the report with the note "We couldn't read your website, so this report is based on your answers."
- REQ-14 [unwanted] If the model call fails, then the system shall show "Your report is taking longer than usual — try again" with answers preserved.
- REQ-15 [always] The ROI calculator shall update hours/week, $/year and payback months live as sliders move, with no submit.
- REQ-16 [event] When the visitor submits the contact/consultation form, the system shall store the lead and show "Thanks — a real person will reply within one business day."
- REQ-17 [unwanted] If required contact fields are empty, then the system shall show inline field errors without submitting.
- REQ-18 [always] Every audit and contact submission shall be stored as a lead (name/email/company, source, timestamp) for the phase-2 admin panel.
- REQ-19 [always] The backend shall expose its OpenAPI spec at /api/openapi.json.

## Quality requirements
Q-1  Tag: Audit.Speed
     Scale: seconds from submit to report rendered
     Meter: tester, 3 runs per model
     Must: 60   Plan: 25 (estimate)
Q-2  Tag: Audit.MathCorrectness
     Scale: % of reports where totals equal the sum of the shown line items
     Meter: tester recomputes from the answers, 3 reports
     Must: 100  Plan: 100
Q-3  Tag: Audit.ReportQuality (trust)
     Scale: report is specific to the answers/site, reads as human-written with no "As an AI" phrasing, and has no fabricated figures
     Meter: human + tester text scan
     Must: 0 AI self-references  Plan: 0
Q-4  Tag: Design.Distinctiveness (cosmetic)
     Scale: absence of banned motifs (gradients, glow, sparkles, robots, emoji); serif display + paper tone + single accent present
     Meter: human + tester screenshot review
     Must: 0 banned motifs  Plan: 0
Q-5  Tag: Responsive.Mobile
     Scale: pages with horizontal overflow at 390px width
     Meter: tester screenshots
     Must: 0  Plan: 0
Q-6  Tag: ROI.Responsiveness
     Scale: ms from slider move to figures updated
     Meter: tester
     Must: 300  Plan: 50
Q-7  Tag: Privacy.Reports
     Scale: report URLs guessable by enumeration
     Meter: tester (IDs are random, non-sequential)
     Must: 0  Plan: 0
