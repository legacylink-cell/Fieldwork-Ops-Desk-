export const SETUP_COST = 4500;
export const PLAN_MONTHLY = 149;

export function computeRoi({ team, rate, volume, minutes, pct }) {
  const hoursWeek = (team * volume * minutes * (pct / 100)) / 60;
  const annual = hoursWeek * 52 * rate;
  const monthlyNet = annual / 12 - PLAN_MONTHLY;
  const payback = monthlyNet > 0 ? SETUP_COST / monthlyNet : null;
  return { hoursWeek, annual, monthlyNet, payback };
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
