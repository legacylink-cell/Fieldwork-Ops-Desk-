import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";

export const TRIAL_LINE = "Try every tool free for 14 days. No card needed.";

export const TrialCta = ({ testid, className = "", btn = "btn-ink" }) => (
  <div className={className} data-testid={testid}>
    <Link to="/signup" className={`${btn} inline-flex`} data-testid={`${testid}-button`}>Start free trial <ArrowRight size={16} /></Link>
    <p className="mt-3 font-mono text-xs text-ink-2" data-testid={`${testid}-line`}>{TRIAL_LINE}</p>
  </div>
);
