export const MAX_RCPT = 50;
export const EMAIL_RX = /^[^@\s,;<>"]+@[^@\s,;<>"]+\.[A-Za-z]{2,}$/;
export const FIELDS = ["{first_name}", "{last_name}", "{full_name}", "{company}"];
export const people = (n) => `${n} ${n === 1 ? "person" : "people"}`;

// Merge new recipients in: lowercased emails, duplicates dropped, capped at 50.
export const mergeRecipients = (list, incoming) => {
  const seen = new Set(list.map((r) => r.email));
  const out = [...list];
  let dup = 0;
  let over = false;
  for (const r of incoming) {
    const email = (r.email || "").trim().toLowerCase();
    if (!email) continue;
    if (seen.has(email)) { dup += 1; continue; }
    if (out.length >= MAX_RCPT) { over = true; break; }
    seen.add(email);
    out.push({ email, first_name: (r.first_name || "").trim(), last_name: (r.last_name || "").trim(), company: (r.company || "").trim() });
  }
  return { list: out, dup, over };
};
