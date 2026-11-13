// Audit answer rules, shared by the form, the step check and the server's field errors.
export const TASK_KEYS = ["leads", "invoices", "support_emails", "scheduling", "data_entry", "reporting"];
const SHORT = { leads: "New leads", invoices: "Invoices", support_emails: "Customer emails", scheduling: "Bookings", data_entry: "Records retyped", reporting: "Reports" };

export const RULES = {
  team_size: { min: 1, max: 100000, int: true, label: "People in the business" },
  hourly_cost: { min: 1, max: 2000, label: "Hourly cost" },
  ...Object.fromEntries(TASK_KEYS.flatMap((k) => [
    [`tasks.${k}.volume`, { min: 0, max: 100000, int: true, label: `${SHORT[k]} per week` }],
    [`tasks.${k}.minutes`, { min: 0, max: 600, label: `${SHORT[k]}: minutes each` }],
  ])),
};

export const fieldId = (field) => (field.startsWith("tasks.") ? field.slice(6).replace(".", "-") : field.replace("_", "-"));

export function checkValue(field, raw) {
  const r = RULES[field];
  if (!r) return null;
  const s = String(raw ?? "").trim();
  if (s === "") return r.min > 0 ? `Enter ${r.min} or more` : null;
  const n = Number(s);
  if (!Number.isFinite(n)) return "Enter a number";
  if (n < r.min) return `Enter ${r.min} or more`;
  if (n > r.max) return `Enter ${r.max.toLocaleString("en-US")} or less`;
  if (r.int && !Number.isInteger(n)) return "Enter a whole number";
  return null;
}

export const valueOf = (a, field) => (field.startsWith("tasks.") ? a.tasks[field.split(".")[1]][field.split(".")[2]] : a[field]);
