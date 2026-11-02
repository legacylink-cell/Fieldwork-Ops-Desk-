export const IMG_SIZE = { workshop: [848, 1264], team: [1264, 848], desk: [1264, 848], dock: [848, 1264] };
export const IMG = {
  workshop: "/images/workshop.webp",
  team: "/images/team.webp",
  desk: "/images/desk.webp",
  dock: "/images/dock.webp",
};

export const SERVICES = [
  {
    slug: "strategy", name: "Strategy",
    line: "Know what to automate before you spend a dollar.",
    body: "Start with the free audit: your answers in, a ranked list out, with the math printed underneath. If you want a second opinion, book a 20-minute call and we'll go through it with you and agree on what to do first.",
    gets: ["The free audit, with hours and dollars per task", "A 20-minute discovery call to go through it", "A 30, 60 and 90-day plan in the order we'd do it"],
    result: "Free to start",
  },
  {
    slug: "automation", name: "Automation",
    line: "Ready-made tools for the jobs that come back every week.",
    body: "Switch on only the Fieldwork tools you need. Invoice Chaser emails reminders on the invoices you add or import. Appointment Reminders reads your calendar link and emails each customer. Lead Follow-up sends your own email sequence to new leads and stops when they reply.",
    gets: ["Invoice reminders before and after the due date", "Appointment reminders with Confirm and Reschedule links", "Lead follow-up sequences that stop on reply or unsubscribe"],
    result: "Free trial of every tool, no card",
  },
  {
    slug: "assistants", name: "Assistants & Agents",
    line: "Answer the repeat questions. Draft the replies. You send them.",
    body: "A website chatbot that answers from the pages and FAQs you give it and saves a visitor's name and email when they want a reply. For email, Support Triage sorts and summarizes the support mail you forward and drafts a reply, and Email Reply Drafter writes replies in your voice.",
    gets: ["A website chatbot on up to 3 of your sites", "Support Triage with categories, priority and draft replies", "Email and review reply drafts in your brand voice"],
    result: "No email reply goes out without your click",
  },
  {
    slug: "process", name: "Process Optimization",
    line: "Fix the process first. Automating a mess gets you a faster mess.",
    body: "On a done-for-you project, our team maps how the work actually flows, which is rarely how the org chart says it does, and cuts the steps nobody needs before anything gets built. This is people doing the work by hand, not software.",
    gets: ["A map of how the work really flows", "Steps cut, merged or reassigned", "Written steps a new hire can follow"],
    result: "Part of every done-for-you project",
  },
  {
    slug: "content", name: "Content",
    line: "Consistent, on-brand writing without the Sunday-night scramble.",
    body: "Review replies, lead follow-up emails, quotes and onboarding packs, all written from one brand voice you set once, so the tone doesn't depend on who's at the desk.",
    gets: ["Review replies in your voice", "Lead follow-up emails drafted in your voice", "Quotes from your rate card and onboarding packs"],
    result: "One brand voice across the tools",
  },
  {
    slug: "crm", name: "CRM Integration",
    line: "Get contacts into your CRM without retyping them.",
    body: "CRM Data Entry turns an email, note or call summary into contact, company, deal and next-step fields for you to check and save. Saved records go one way to HubSpot or Pipedrive. With Lead Follow-up, new leads from your website forms, chatbot, forwarded emails and CSV imports can be sent to the same CRM. If you'd like help setting up your CRM, our team can do that by hand as a done-for-you project.",
    gets: ["One-way sending of contacts, companies, deals and tasks to HubSpot or Pipedrive", "New leads from forms, chatbot, forwarded emails and CSV imports sent along too", "Duplicate checks by email, and by email or phone on CSV import"],
    result: "Typed once, sent to your CRM",
  },
];

export const PHASES = [
  { n: "01", name: "Audit", when: "Week 1", body: "We start from your free audit, then interview the people doing the work and watch them do it. The numbers get tighter and the list gets honest." },
  { n: "02", name: "Spec", when: "Week 2", body: "A plain-English spec for each fix: what it does, which tools it touches, what it costs and how many hours it should give back. You sign off before we build." },
  { n: "03", name: "Build", when: "Weeks 3-6", body: "We build inside your existing tools, test on real data, and train the team on a Tuesday afternoon rather than a 90-minute webinar." },
  { n: "04", name: "Measure", when: "After launch", body: "We check the hours against the estimate we gave you. If an automation isn't paying for itself, we fix it or switch it off. Tool users can also get the Weekly Ops Report every Monday." },
];

export const TASK_COPY = {
  leads: { q: "How many new leads or inquiries come in each week?", m: "Minutes to answer and follow up each one", hint: "Web forms, calls returned, quote requests." },
  invoices: { q: "How many invoices go out each week?", m: "Minutes to raise and chase each one", hint: "Count the reminders and the 'just checking in' emails too." },
  support_emails: { q: "How many customer emails need a reply each week?", m: "Minutes per reply, on average", hint: "Order status, opening hours, 'did you get my message?'" },
  scheduling: { q: "How many appointments or jobs get booked each week?", m: "Minutes of back-and-forth per booking", hint: "Including confirmations and reschedules." },
  data_entry: { q: "How many records get retyped from one place to another each week?", m: "Minutes per record", hint: "Job sheets, timesheets, orders, form submissions." },
  reporting: { q: "How many reports does someone pull together each week?", m: "Minutes per report", hint: "The Monday numbers, the weekly sales sheet, the board update." },
};

export const TOOLS = ["QuickBooks", "Xero", "Gmail", "Outlook", "Google Sheets", "Excel", "HubSpot", "Salesforce", "Pipedrive", "Shopify", "Slack", "Jobber", "ServiceTitan"];
