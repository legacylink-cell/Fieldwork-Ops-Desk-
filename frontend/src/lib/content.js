export const IMG = {
  workshop: "https://static.prod-images.emergentagent.com/jobs/b0c2154b-a388-4d3c-aa80-24f66bc50781/images/6a60d1757281cdd9f8a8a0bbcfa63b4f9340e26735ba339f54716fc3990fb992.jpeg",
  team: "https://static.prod-images.emergentagent.com/jobs/b0c2154b-a388-4d3c-aa80-24f66bc50781/images/13e260bd6e7e9f6302dbf7506151f3cb67622a676ad3f53d2075755c1b12e51f.jpeg",
  desk: "https://static.prod-images.emergentagent.com/jobs/b0c2154b-a388-4d3c-aa80-24f66bc50781/images/cfa98a11063c39ceadd4319e2a01ca47665127e0e455466a71d810dc894c2734.jpeg",
  dock: "https://static.prod-images.emergentagent.com/jobs/b0c2154b-a388-4d3c-aa80-24f66bc50781/images/7296eefd8f5ce39d64cb1f7d0163664e23db41e82fef4830844a2e847665e7e7.jpeg",
};

export const SERVICES = [
  {
    slug: "strategy", name: "Strategy",
    line: "Know what to automate before you spend a dollar.",
    body: "We sit with each desk, time the work and rank every candidate by hours saved, cost and risk. You get a short list, not a 60-page deck.",
    gets: ["An operations walk-through of every role", "A ranked list with hours and dollars per item", "A 90-day plan anyone on your team can follow"],
    result: "2–3 week engagement",
  },
  {
    slug: "automation", name: "Automation",
    line: "Wire the tools you already pay for so work moves itself.",
    body: "Invoices that raise themselves from finished jobs. Orders that land in the warehouse sheet without someone retyping them. Alerts when something stalls for more than a day.",
    gets: ["Invoice and payment-reminder flows", "Order-to-fulfilment hand-offs", "Stall alerts and daily exception lists"],
    result: "Usually live in 2–4 weeks",
  },
  {
    slug: "assistants", name: "Assistants & Agents",
    line: "Answer the repeat questions. Draft the replies. Hand off the rest.",
    body: "Website and inbox assistants trained on your own pages, prices and policies. They handle the fifth 'what are your hours?' of the day and pass anything unusual to a person, with the context attached.",
    gets: ["A website assistant that knows your business", "Draft replies for support and sales inboxes", "Clear rules for when a human takes over"],
    result: "Most teams clear 40–60% of repeat email",
  },
  {
    slug: "process", name: "Process Optimization",
    line: "Fix the process first. Automating a mess gets you a faster mess.",
    body: "We map how the work actually flows, which is rarely how the org chart says it does, and remove the steps nobody needs before we build anything.",
    gets: ["Process maps of the real workflow", "Steps cut, merged or reassigned", "SOPs a new hire can follow on day two"],
    result: "Often saves hours before any build",
  },
  {
    slug: "content", name: "Content",
    line: "Consistent, on-brand writing without the Sunday-night scramble.",
    body: "Review replies, follow-up sequences, quote templates and onboarding documents written once in your voice and reused properly, so the tone doesn't depend on who's at the desk.",
    gets: ["Review replies in your voice", "Lead and customer follow-up sequences", "Quote, proposal and onboarding templates"],
    result: "Same voice, every channel",
  },
  {
    slug: "crm", name: "CRM Integration",
    line: "One clean customer record, not four half-right spreadsheets.",
    body: "We set up or clean up HubSpot, Pipedrive, Zoho or whatever you've half-adopted, then sync it with your forms, inbox and accounting so it stays right without nagging.",
    gets: ["CRM setup or rescue", "Two-way sync with forms, inbox and accounts", "Dedupe and data-hygiene rules"],
    result: "One source of truth",
  },
];

export const PHASES = [
  { n: "01", name: "Audit", when: "Week 1", body: "We start from your free audit, then interview the people doing the work and watch them do it. The numbers get tighter and the list gets honest." },
  { n: "02", name: "Spec", when: "Week 2", body: "A plain-English spec for each fix: what it does, which tools it touches, what it costs and how many hours it should give back. You sign off before we build." },
  { n: "03", name: "Build", when: "Weeks 3–6", body: "We build inside your existing tools, test on real data, and train the team on a Tuesday afternoon rather than a 90-minute webinar." },
  { n: "04", name: "Measure", when: "Every month", body: "Hours and dollars saved, reported monthly. If an automation isn't paying for itself, we fix it or switch it off." },
];

export const PLANS = [
  {
    key: "starter", name: "Starter", price: 49, blurb: "For a business that wants its website to answer questions after hours.",
    features: ["Website assistant trained on your site", "500 chats a month", "1 domain", "Email support"],
  },
  {
    key: "growth", name: "Growth", price: 149, featured: true, blurb: "The full self-serve kit for a busy front desk.",
    features: ["Everything in Starter", "Email reply drafter", "Review reply writer", "Lead follow-up emails, 1,000 a month", "3,000 chats a month", "3 domains"],
  },
  {
    key: "pro", name: "Pro", price: 399, blurb: "For multi-site businesses and agencies running several brands.",
    features: ["Everything in Growth", "10,000 follow-up emails a month", "Unlimited chats", "10 domains", "Priority support with a named contact"],
  },
];

export const TASK_COPY = {
  leads: { q: "How many new leads or enquiries come in each week?", m: "Minutes to answer and follow up each one", hint: "Web forms, calls returned, quote requests." },
  invoices: { q: "How many invoices go out each week?", m: "Minutes to raise and chase each one", hint: "Count the reminders and the 'just checking in' emails too." },
  support_emails: { q: "How many customer emails need a reply each week?", m: "Minutes per reply, on average", hint: "Order status, opening hours, 'did you get my message?'" },
  scheduling: { q: "How many appointments or jobs get booked each week?", m: "Minutes of back-and-forth per booking", hint: "Including confirmations and reschedules." },
  data_entry: { q: "How many records get retyped from one place to another each week?", m: "Minutes per record", hint: "Job sheets, timesheets, orders, form submissions." },
  reporting: { q: "How many reports does someone pull together each week?", m: "Minutes per report", hint: "The Monday numbers, the weekly sales sheet, the board update." },
};

export const TOOLS = ["QuickBooks", "Xero", "Gmail", "Outlook", "Google Sheets", "Excel", "HubSpot", "Salesforce", "Pipedrive", "Shopify", "Calendly", "Slack", "Jobber", "ServiceTitan"];
