import { Link } from "react-router-dom";
import { PROBLEMS, toolHref } from "@/lib/problems";
import { TrialCta } from "@/components/site/TrialCta";
import { BookCall } from "@/components/site/BookCall";

const Tools = ({ row, i, id }) => (
  <span className="flex flex-wrap gap-x-3 gap-y-1">
    {row.tools.map(([slug, name], j) => (
      <Link key={slug} to={toolHref(slug)} className="link-u font-semibold text-ink" data-testid={`${id}-tool-link-${i}-${j}`}>{name}</Link>
    ))}
  </span>
);

const Says = ({ text }) => <span className="display text-xl sm:text-2xl italic">{`\u201C${text.replace(/'/g, "\u2019")}\u201D`}</span>;

// Real table from 768px up; each row becomes a card below that.
export const ProblemTable = ({ prefix }) => (
  <div data-testid={`${prefix}-problems`}>
    <table className="hidden md:table w-full mt-12 border-t border-ink text-left" data-testid={`${prefix}-problems-table`}>
      <thead>
        <tr className="kicker border-b border-rule">
          <th scope="col" className="py-4 pr-6 font-normal w-[38%]">Customer says…</th>
          <th scope="col" className="py-4 pr-6 font-normal w-[24%]">Tool</th>
          <th scope="col" className="py-4 font-normal">What it does, plainly</th>
        </tr>
      </thead>
      <tbody>
        {PROBLEMS.map((r, i) => (
          <tr key={r.says} className="border-b border-rule align-baseline" data-testid={`${prefix}-problem-row-${i}`}>
            <td className="py-5 pr-6"><Says text={r.says} /></td>
            <td className="py-5 pr-6 text-[15px]"><Tools row={r} i={i} id={`${prefix}-table`} /></td>
            <td className="py-5 text-[15px] text-ink-2 leading-relaxed">{r.does}</td>
          </tr>
        ))}
      </tbody>
    </table>
    <ul className="md:hidden mt-10 border-t border-ink" data-testid={`${prefix}-problems-cards`}>
      {PROBLEMS.map((r, i) => (
        <li key={r.says} className="py-5 border-b border-rule" data-testid={`${prefix}-problem-card-${i}`}>
          <Says text={r.says} />
          <p className="mt-3 kicker">Tool</p>
          <div className="mt-1 text-[15px]"><Tools row={r} i={i} id={`${prefix}-card`} /></div>
          <p className="mt-2 text-[15px] text-ink-2 leading-relaxed">{r.does}</p>
        </li>
      ))}
    </ul>
    <div className="mt-10 flex flex-col sm:flex-row sm:items-start gap-6 sm:gap-10" data-testid={`${prefix}-problems-cta`}>
      <TrialCta testid={`${prefix}-problems-trial`} btn="btn-accent" />
      <div className="flex flex-col sm:flex-row sm:items-center gap-3">
        <BookCall className="btn-line" testid={`${prefix}-problems-book-call`}>Book a 20-minute discovery call</BookCall>
      </div>
    </div>
  </div>
);
