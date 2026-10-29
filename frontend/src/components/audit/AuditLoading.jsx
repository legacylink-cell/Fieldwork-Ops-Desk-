import { useEffect, useState } from "react";

export const AuditLoading = ({ answers }) => {
  const [secs, setSecs] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setSecs((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, []);
  const lines = [
    answers.website_url ? `Reading ${answers.website_url}` : "Reading your answers",
    "Running the numbers, line by line",
    "Ranking what to fix first",
    `Drafting your 30/60/90-day plan with ${answers.model}`,
    "Checking the arithmetic twice",
  ];
  const active = Math.min(lines.length - 1, Math.floor(secs / 5));
  return (
    <div className="border border-ink bg-sheet p-6 sm:p-10" data-testid="audit-loading">
      <div className="flex items-baseline justify-between">
        <p className="kicker-accent">Preparing your report</p>
        <p className="figure text-sm" data-testid="audit-loading-timer">{String(secs).padStart(2, "0")}s</p>
      </div>
      <ol className="mt-6">
        {lines.map((l, i) => (
          <li key={l} className={`py-3 border-b border-rule flex gap-4 transition-opacity duration-300 ${i > active ? "opacity-30" : ""}`}>
            <span className="figure text-sm text-vermilion w-6">{i < active ? "✓" : String(i + 1).padStart(2, "0")}</span>
            <span>{l}{i === active && <span className="blink">_</span>}</span>
          </li>
        ))}
      </ol>
      <p className="mt-6 text-sm text-ink-2">Usually 15 to 40 seconds. Keep this tab open.</p>
    </div>
  );
};
