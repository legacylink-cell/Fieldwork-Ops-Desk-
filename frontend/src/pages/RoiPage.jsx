import { Link } from "react-router-dom";
import { PageHero } from "@/components/site/Bits";
import { RoiCalculator } from "@/components/site/RoiCalculator";

export default function RoiPage() {
  return (
    <div data-testid="roi-page">
      <PageHero n="07" label="ROI calculator" testid="roi-hero"
        title={<>What's the busywork <em className="font-normal">actually</em> costing you?</>}
        intro="Pick one repetitive job (chasing invoices, retyping orders, answering the same email) and drag the sliders. Figures update as you move them." />
      <section className="wrap">
        <RoiCalculator syncUrl />
        <div className="mt-10 grid grid-cols-1 md:grid-cols-12 gap-8 border-t border-rule pt-8">
          <div className="md:col-span-5">
            <p className="kicker-accent">The formula</p>
            <p className="font-mono text-sm mt-3 leading-relaxed" data-testid="roi-formula-static">
              hours/week = team × tasks × minutes × automation % ÷ 60<br />
              $/year = hours/week × 52 × hourly cost<br />
              payback = done-for-you setup ÷ (monthly savings − monthly fee)<br />
              self-setup is free: savings above the fee pay back from month 1
            </p>
          </div>
          <div className="md:col-span-7">
            <p className="text-ink-2 leading-relaxed">This is a single-task estimate. The free audit looks at six kinds of work at once, uses our estimate of how much of each can be automated, and gives you a ranked list.</p>
            <Link to="/audit" className="btn-accent mt-6" data-testid="roi-audit-cta">Run the full audit</Link>
          </div>
        </div>
      </section>
    </div>
  );
}
