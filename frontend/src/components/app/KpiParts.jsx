import { useState } from "react";
import { ResponsiveContainer, LineChart, Line, Tooltip as RTooltip } from "recharts";

export const Help = ({ id, text, light }) => {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-controls={`${id}-help`} title={text}
        className={`ml-2 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full border font-mono text-[10px] transition-colors ${light ? "border-sheet text-sheet hover:bg-sheet hover:text-vermilion" : "border-ink-2 text-ink-2 hover:bg-ink hover:text-paper"}`}
        data-testid={`${id}-help-toggle`} aria-label="What this means">?</button>
      {open && <p id={`${id}-help`} className={`mt-2 text-xs leading-relaxed ${light ? "text-sheet" : "text-ink-2"}`} data-testid={`${id}-help`}>{text}</p>}
    </>
  );
};

export const Spark = ({ trend, alert }) => {
  if (!trend || trend.length < 2 || !trend.some(([, v]) => v)) return null;
  const data = trend.map(([k, v]) => ({ k, v }));
  return (
    <div className="mt-3 h-10 -mx-1" aria-hidden="true">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 4, right: 4, bottom: 0, left: 4 }}>
          <RTooltip cursor={false} contentStyle={{ fontSize: 11, padding: "2px 6px" }} labelFormatter={(_, p) => p?.[0]?.payload?.k} formatter={(v) => [v, ""]} separator="" />
          <Line type="monotone" dataKey="v" stroke={alert ? "#BF3A1D" : "#141312"} strokeWidth={1.5} dot={false} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
};

export const KpiCard = ({ m, money }) => {
  const id = `kpi-${m.key}`;
  const bad = !!m.alert;
  return (
    <div className={`p-5 sm:p-6 border-b border-r min-w-0 ${bad ? "bg-vermilion text-sheet border-vermilion" : "bg-sheet border-ink"}`} data-testid={id}>
      <div className="flex items-start"><p className={`kicker ${bad ? "text-sheet/80" : ""}`}>{m.label}</p><Help id={id} text={m.help} light={bad} /></div>
      <p className={`figure mt-3 break-words ${money ? "text-3xl sm:text-4xl" : "text-4xl sm:text-5xl"}`} data-testid={`${id}-value`}>{m.display}</p>
      {m.change && <p className={`mt-2 font-mono text-xs ${bad ? "text-sheet/90" : "text-ink-2"}`} data-testid={`${id}-change`}>{m.change}{m.prev_display ? ` (was ${m.prev_display})` : ""}</p>}
      {!bad && <Spark trend={m.trend} />}
      {bad && (
        <p className="mt-3 text-sm" data-testid={`${id}-alert`}>{m.alert.text} <a href={m.alert.href} className="underline underline-offset-2 font-semibold" data-testid={`${id}-fix-link`}>Fix it</a></p>
      )}
    </div>
  );
};

export const KpiGrid = ({ items, testid, money }) => (
  <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 border-t border-l border-ink" data-testid={testid}>
    {items.map((m) => <KpiCard key={m.key} m={m} money={money} />)}
  </div>
);
