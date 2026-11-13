import { TASK_COPY, TOOLS } from "@/lib/content";

export const MODELS = [
  { label: "Claude Sonnet 5.5", slug: "claude-sonnet-5-5", note: "Measured, careful prose." },
  { label: "GPT 5.5", slug: "gpt-5-5", note: "Direct and to the point." },
  { label: "Gemini 3.1 Pro", slug: "gemini-3-1-pro", note: "Good with long, busy websites." },
];

export const Q = ({ n, children, hint }) => (
  <div className="mb-6">
    <p className="kicker-accent">Question {n}</p>
    <h2 className="display text-3xl sm:text-4xl lg:text-5xl mt-2 font-medium">{children}</h2>
    {hint && <p className="mt-3 text-ink-2">{hint}</p>}
  </div>
);

export const TextField = ({ id, label, value, onChange, error, ...rest }) => (
  <div>
    <label htmlFor={`audit-${id}`} className="label">{label}</label>
    <input id={`audit-${id}`} value={value} onChange={(e) => onChange(e.target.value)}
      className={`field ${error ? "field-error" : ""}`} data-testid={`audit-${id}-input`} {...rest} />
    {error && <p className="err" data-testid={`audit-${id}-error`}>{error}</p>}
  </div>
);

export const BusinessStep = ({ a, set }) => (
  <div className="space-y-10">
    <div>
      <Q n="01" hint="Optional. We'll read the public pages so the report talks about your business, not a generic one.">What's your website?</Q>
      <TextField id="website-url" label="Website URL (optional)" value={a.website_url} onChange={(v) => set("website_url", v)} placeholder="yourbusiness.com" inputMode="url" />
    </div>
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-8">
      <TextField id="company-name" label="Business name" value={a.company_name} onChange={(v) => set("company_name", v)} placeholder="Halden & Sons" />
      <TextField id="industry" label="What you do, in a few words" value={a.industry} onChange={(v) => set("industry", v)} placeholder="Residential plumbing, 3 vans" />
    </div>
  </div>
);

export const TeamStep = ({ a, set, errors }) => (
  <div className="space-y-12">
    <div>
      <Q n="02">How many people work in the business?</Q>
      <TextField id="team-size" label="People, including you" type="number" min="1" max="100000" step="1" inputMode="numeric" value={a.team_size} onChange={(v) => set("team_size", v)} error={errors.team_size} />
    </div>
    <div>
      <Q n="03" hint="Wage plus taxes and overheads. If you're not sure, $30 to $45 is typical for admin roles.">What does an hour of admin time cost you?</Q>
      <TextField id="hourly-cost" label="Average loaded hourly cost ($)" type="number" min="1" max="2000" inputMode="decimal" value={a.hourly_cost} onChange={(v) => set("hourly_cost", v)} error={errors.hourly_cost} />
    </div>
  </div>
);

export const ToolsStep = ({ a, set }) => {
  const toggle = (t) => set("tools", a.tools.includes(t) ? a.tools.filter((x) => x !== t) : [...a.tools, t]);
  return (
    <div>
      <Q n="04" hint="Pick everything you use day to day. We build inside these, not around them.">Which tools does the team live in?</Q>
      <div className="flex flex-wrap gap-2" data-testid="audit-tools">
        {TOOLS.map((t) => {
          const on = a.tools.includes(t);
          return (
            <button type="button" key={t} onClick={() => toggle(t)} aria-pressed={on}
              className={`px-4 py-2 border text-sm transition-colors duration-150 ${on ? "bg-ink text-paper border-ink" : "border-ink/40 hover:border-ink"}`}
              data-testid={`audit-tool-${t.toLowerCase().replace(/\s+/g, "-")}`}>{t}</button>
          );
        })}
      </div>
      <div className="mt-8"><TextField id="tools-other" label="Anything else?" value={a.tools_other} onChange={(v) => set("tools_other", v)} placeholder="Comma-separated, e.g. Monday.com, Square" /></div>
    </div>
  );
};

const TaskQ = ({ k, n, a, setTask, errors }) => {
  const c = TASK_COPY[k];
  return (
    <div className="py-8 border-t border-rule first:border-0 first:pt-0" data-testid={`audit-task-${k}`}>
      <Q n={n} hint={c.hint}>{c.q}</Q>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-8">
        <TextField id={`${k}-volume`} label="Per week" type="number" min="0" max="100000" step="1" inputMode="numeric" value={a.tasks[k].volume} onChange={(v) => setTask(k, "volume", v)} placeholder="0" error={errors[`tasks.${k}.volume`]} />
        <TextField id={`${k}-minutes`} label={c.m} type="number" min="0" max="600" inputMode="decimal" value={a.tasks[k].minutes} onChange={(v) => setTask(k, "minutes", v)} placeholder="0" error={errors[`tasks.${k}.minutes`]} />
      </div>
    </div>
  );
};

export const TasksStep = ({ keys, start, a, setTask, errors }) => (
  <div>{keys.map((k, i) => <TaskQ key={k} k={k} n={String(start + i).padStart(2, "0")} a={a} setTask={setTask} errors={errors} />)}</div>
);

export const FinishStep = ({ a, set, errors }) => (
  <div className="space-y-12">
    <div>
      <Q n="11" hint="All three read your answers the same way and use the same figures. They differ a little in tone.">Which model should draft your report?</Q>
      <div className="grid grid-cols-1 sm:grid-cols-3 border border-ink divide-y sm:divide-y-0 sm:divide-x divide-ink" role="radiogroup" data-testid="audit-model-picker">
        {MODELS.map((m) => {
          const on = a.model === m.label;
          return (
            <button type="button" role="radio" aria-checked={on} key={m.slug} onClick={() => set("model", m.label)}
              className={`text-left p-5 transition-colors duration-150 ${on ? "bg-ink text-paper" : "bg-sheet hover:bg-surface"}`} data-testid={`audit-model-${m.slug}`}>
              <span className={`block font-mono text-[10px] uppercase tracking-[0.18em] ${on ? "text-vermilion" : "text-ink-3"}`}>{on ? "Selected" : "Select"}</span>
              <span className="block display text-2xl mt-2 font-medium">{m.label}</span>
              <span className={`block text-sm mt-2 ${on ? "text-paper/70" : "text-ink-2"}`}>{m.note}</span>
            </button>
          );
        })}
      </div>
    </div>
    <div>
      <Q n="12" hint="Your report gets its own private link. We'll keep a copy and won't add you to a newsletter.">Where should we save your report?</Q>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-8">
        <TextField id="email" label="Work email *" type="email" value={a.email} onChange={(v) => set("email", v)} error={errors.email} autoComplete="email" />
        <TextField id="name" label="Your name (optional)" value={a.name} onChange={(v) => set("name", v)} autoComplete="name" />
      </div>
      {errors.tasks && <p className="err" data-testid="audit-tasks-error">{errors.tasks}</p>}
    </div>
  </div>
);
