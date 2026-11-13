import FAQ from "@/content/faq.json";

const money = (n) => `$${Number(n).toLocaleString("en-US")}`;
const plural = (n, one, many) => `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;
const UNIT = { domains: ["website", "websites"], drafts: ["draft", "drafts"], replies: ["reply", "replies"], leads: ["lead", "leads"] };
const LIMIT = {
  chats: (n) => `${plural(n, "chat", "chats")} a month`, domains: (n) => `up to ${plural(n, "website", "websites")}`,
  emails: (n) => `${plural(n, "email", "emails")} a month`, reminders: (n) => `${plural(n, "reminder", "reminders")} a month`,
  records: (n) => `${plural(n, "record", "records")} a month`, reports: (n) => (n === 1 ? "one report a week" : `${n} reports a week`),
  recipients: (n) => `up to ${plural(n, "recipient", "recipients")}`,
};

const capText = (caps) => (caps || []).map(({ n, unit }) => (UNIT[unit] ? plural(n, ...UNIT[unit]) : `${n} ${unit}`)).join(" and ");

export const priceText = (t) => `Price: ${money(t.monthly)} a month. Setup is free if you do it yourself, or ${money(t.setup)} one-time for done-for-you setup`;

function filler({ tools, rules }) {
  const fb = FAQ.fallbacks;
  const by = Object.fromEntries((tools || []).map((t) => [t.slug, t]));
  const cap = (s) => (rules ? capText(rules.trial_caps[s]) : fb.cap);
  return (str) => str
    .replace(/\{price:([\w-]+)\}/g, (_, s) => (by[s] ? priceText(by[s]) : fb.price))
    .replace(/\{cap:([\w-]+)\}/g, (_, s) => cap(s))
    .replace(/\{limit:([\w-]+)\}/g, (_, s) => (rules ? Object.entries(rules.limits[s] || {}).map(([k, n]) => (LIMIT[k] ? LIMIT[k](n) : `${n} ${k}`)).join(", ") : fb.limit))
    .replace(/\{caplist\}/g, () => (rules && tools ? tools.map((t) => `${t.name} ${cap(t.slug)}`).join("; ") : fb.caplist))
    .replace(/\{bundle_off\}/g, () => (rules ? `${rules.bundle_percent}% off` : fb.bundle_off))
    .replace(/\{(bundle_min|trial_days)\}/g, (_, k) => String(rules ? rules[k] : fb[k]));
}

export function buildFaq(live) {
  const fill = filler(live);
  const order = live.tools ? live.tools.map((t) => t.slug).filter((s) => FAQ.tools[s]) : Object.keys(FAQ.tools);
  const toolItems = order.map((s) => ({ slug: `tool-${s}`, ...FAQ.tools[s] }));
  return FAQ.sections.map((sec) => ({
    ...sec,
    items: (sec.items === "{tools}" ? toolItems : sec.items).map((it) => {
      const a = it.a.map((p) => (p === "{pricelist}"
        ? (live.tools ? live.tools.map((t) => `${t.name}: ${money(t.monthly)} a month, optional done-for-you setup ${money(t.setup)}`) : FAQ.fallbacks.pricelist)
        : fill(p)));
      return { ...it, a, search: `${it.q} ${a.flat().join(" ")}`.toLowerCase().replace(/\[([^\]]+)\]\([^)]+\)/g, "$1") };
    }),
  }));
}
