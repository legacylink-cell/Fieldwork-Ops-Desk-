import { http } from "@/lib/api";

export const CATS = ["Urgent", "Billing", "Question", "Complaint", "Sales lead", "Other"];
export const PRIS = ["High", "Normal", "Low"];
export const NO_REPLY = "No reply needed";
export const STATUSES = ["Open", "Done", NO_REPLY];
export const when = (s, tz) => {
  const o = { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" };
  try { return new Date(s).toLocaleString("en-US", { ...o, timeZone: tz || undefined }); } catch { return new Date(s).toLocaleString("en-US", o); }
};
export const day = (s) => new Date(s).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
export const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
export const slugOf = (c) => c.toLowerCase().replace(/[^a-z0-9]+/g, "-");

const POINT_RX = /\[to confirm:?\s*([^\]]*)\]/gi;
export const pointsOf = (d) => [...(d || "").matchAll(POINT_RX)].map((m, i) => {
  const t = (m[1] || "").trim() || "detail";
  return { n: i + 1, label: t.charAt(0).toUpperCase() + t.slice(1) };
});

export const bulk = (ids, action) => http.post("/portal/triage/messages/bulk", { ids, action }).then((r) => r.data);
export const failText = (n) => `Could not update ${plural(n, "message")}. Try again.`;
