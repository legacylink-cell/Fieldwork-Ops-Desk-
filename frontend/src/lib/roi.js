// Slider ranges, shared by the calculator and the URL restore.
export const RANGES = {
  team: { min: 1, max: 50, step: 1, param: "team" },
  rate: { min: 20, max: 200, step: 1, param: "rate" },
  volume: { min: 10, max: 500, step: 5, param: "tasks" },
  minutes: { min: 1, max: 120, step: 1, param: "mins" },
  pct: { min: 10, max: 90, step: 5, param: "pct" },
};
export const DEFAULTS = { team: 6, rate: 38, volume: 60, minutes: 8, pct: 50 };

const clamp = (n, { min, max, step }) => Math.min(max, Math.max(min, min + Math.round((n - min) / step) * step));

// Restore the five values from a query string; anything missing or invalid falls back to the default.
export function parseRoiParams(search) {
  const q = new URLSearchParams(search || "");
  return Object.fromEntries(Object.entries(RANGES).map(([k, r]) => {
    const raw = q.get(r.param);
    const n = raw === null || raw.trim() === "" ? NaN : Number(raw);
    return [k, Number.isFinite(n) ? clamp(n, r) : DEFAULTS[k]];
  }));
}

// Picked tool slugs ride along as tools=a,b; unknown slugs are dropped once the catalog loads.
export const parseRoiTools = (search) => (new URLSearchParams(search || "").get("tools") || "").split(",").map((t) => t.trim()).filter((t) => /^[a-z0-9-]{2,40}$/.test(t)).slice(0, 20);

export const roiQuery = (v, tools = []) => {
  const q = new URLSearchParams(Object.entries(RANGES).map(([k, r]) => [r.param, String(v[k])]));
  if (tools.length) q.set("tools", tools.join(","));
  return q.toString();
};

export function computeRoi({ team, rate, volume, minutes, pct }) {
  const hoursWeek = (team * volume * minutes * (pct / 100)) / 60;
  const annual = hoursWeek * 52 * rate;
  return { hoursWeek, annual };
}

// payback = setup ÷ (monthly savings − monthly fee), using the real stored prices of the picked tools.
// Self-setup is free, so setup is 0 unless the visitor picks done-for-you setup (added to month 1).
export function computePayback(annual, picked, rules, mode = "self") {
  if (!picked.length) return null;
  const dfySetup = picked.reduce((n, t) => n + t.setup, 0);
  const setup = mode === "dfy" ? dfySetup : 0;
  const fullMonthly = picked.reduce((n, t) => n + t.monthly, 0);
  const discounted = !!rules && picked.length >= rules.bundle_min && rules.bundle_percent > 0;
  const monthly = discounted ? Math.round(fullMonthly * (100 - rules.bundle_percent)) / 100 : fullMonthly;
  const savings = annual / 12;
  const net = savings - monthly;
  return { mode, setup, dfySetup, fullMonthly, monthly, discounted, percent: rules?.bundle_percent || 0, savings, payback: net > 0 ? setup / net : null };
}

const WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"];
const SHARE = { 25: "a quarter", 50: "half", 75: "three quarters" };

// Plain-English version of the estimate shown above the formula line.
export function roiSentence({ team, volume, minutes, pct }, { hoursWeek, annual }) {
  const who = team === 1 ? "One person doing" : `A team of ${team} doing`;
  const tasks = `${volume} ${minutes <= 12 ? WORDS[minutes] : minutes}-minute task${volume === 1 ? "" : "s"}${team === 1 ? "" : " each"}`;
  const h = Math.round(hoursWeek * 10) / 10;
  const mins = Math.max(1, Math.round(hoursWeek * 60));
  const hours = hoursWeek < 1 ? `${mins} minute${mins === 1 ? "" : "s"}` : `${h.toLocaleString("en-US")} hour${h === 1 ? "" : "s"}`;
  const dollars = `$${(Math.round(annual / 100) * 100).toLocaleString("en-US")}`;
  return `${who} ${tasks} per week could get back ${hours} a week, worth about ${dollars} a year, if automation takes over ${SHARE[pct] || `${pct}%`} of that work.`;
}
