export const SETUP_COST = 4500;
export const PLAN_MONTHLY = 149;

export function computeRoi({ team, rate, volume, minutes, pct }) {
  const hoursWeek = (team * volume * minutes * (pct / 100)) / 60;
  const annual = hoursWeek * 52 * rate;
  const monthlyNet = annual / 12 - PLAN_MONTHLY;
  const payback = monthlyNet > 0 ? SETUP_COST / monthlyNet : null;
  return { hoursWeek, annual, monthlyNet, payback };
}
