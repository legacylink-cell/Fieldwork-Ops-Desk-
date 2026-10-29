import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { fmtMonth, money, num } from "@/lib/api";

const Tip = ({ active, payload }) => {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="bg-ink text-paper px-3 py-2 font-mono text-xs">
      <p>{fmtMonth(p.month)}</p>
      <p>{num(p.hours, 2)} h · {money(p.dollars)}</p>
    </div>
  );
};

export const SavingsChart = ({ data }) => (
  <div className="h-64 sm:h-72 border border-ink bg-sheet p-3 sm:p-5" data-testid="portal-savings-chart">
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={data} margin={{ top: 8, right: 4, bottom: 0, left: -18 }}>
        <XAxis dataKey="month" tickFormatter={fmtMonth} tick={{ fontFamily: "IBM Plex Mono", fontSize: 11, fill: "#5C564E" }} axisLine={{ stroke: "#141312" }} tickLine={false} />
        <YAxis tick={{ fontFamily: "IBM Plex Mono", fontSize: 11, fill: "#5C564E" }} axisLine={false} tickLine={false} />
        <Tooltip content={<Tip />} cursor={{ fill: "#EAE3D5" }} />
        <Bar dataKey="hours" isAnimationActive>
          {data.map((d, i) => <Cell key={d.month} fill={i === data.length - 1 ? "#E5482B" : "#141312"} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  </div>
);
