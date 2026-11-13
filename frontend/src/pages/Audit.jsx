import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { http, EMAIL_RE, EMAIL_ERROR, LLM_ERROR } from "@/lib/api";
import { BusinessStep, TeamStep, ToolsStep, TasksStep, FinishStep } from "@/components/audit/Steps";
import { AuditLoading } from "@/components/audit/AuditLoading";
import { SampleReportButton } from "@/components/site/Bits";
import { parseRoiTools } from "@/lib/roi";
import { TASK_KEYS, RULES, checkValue, valueOf, fieldId } from "@/lib/auditRules";

const DRAFT_KEY = "fieldwork-audit-draft";
const blankTasks = () => Object.fromEntries(TASK_KEYS.map((k) => [k, { volume: "", minutes: "" }]));
const INITIAL = {
  website_url: "", company_name: "", industry: "", team_size: "", hourly_cost: "", tools: [], tools_other: "", interest_tools: [],
  tasks: blankTasks(), model: "Claude Sonnet 5.5", email: "", name: "", attempt_id: "",
};

const STEPS = [
  { key: "business", label: "The business" },
  { key: "team", label: "Team & cost" },
  { key: "tools", label: "Tools" },
  { key: "money", label: "Leads & invoices", tasks: ["leads", "invoices"], start: 5 },
  { key: "customers", label: "Customers", tasks: ["support_emails", "scheduling"], start: 7 },
  { key: "admin", label: "Admin", tasks: ["data_entry", "reporting"], start: 9 },
  { key: "finish", label: "Model & email" },
];

const loadDraft = () => {
  try {
    const d = JSON.parse(localStorage.getItem(DRAFT_KEY));
    return d ? { ...INITIAL, ...d, tasks: { ...blankTasks(), ...d.tasks } } : INITIAL;
  } catch { return INITIAL; }
};

const toNum = (v) => (v === "" || v === null || Number.isNaN(Number(v)) ? 0 : Number(v));

const buildPayload = (a) => ({
  email: a.email.trim(), name: a.name.trim(), company_name: a.company_name.trim(), industry: a.industry.trim(),
  website_url: a.website_url.trim() || null, team_size: Math.max(1, Math.round(toNum(a.team_size))), hourly_cost: toNum(a.hourly_cost),
  tools: [...a.tools, ...a.tools_other.split(",").map((t) => t.trim()).filter(Boolean)],
  tasks: Object.fromEntries(TASK_KEYS.map((k) => [k, { volume: Math.round(toNum(a.tasks[k].volume)), minutes: toNum(a.tasks[k].minutes) }])),
  interest_tools: a.interest_tools || [], model: a.model, attempt_id: a.attempt_id,
});

const stepFields = (st) => (st.key === "team" ? ["team_size", "hourly_cost"] : (st.tasks || []).flatMap((k) => [`tasks.${k}.volume`, `tasks.${k}.minutes`]));
const stepOf = (field) => Math.max(0, STEPS.findIndex((st) => stepFields(st).includes(field)));

const stepErrors = (key, a) => {
  const e = {};
  for (const f of stepFields(STEPS.find((st) => st.key === key))) {
    const m = checkValue(f, valueOf(a, f));
    if (m) e[f] = m;
  }
  if (key === "finish") {
    if (!EMAIL_RE.test(a.email.trim())) e.email = EMAIL_ERROR;
    if (!TASK_KEYS.some((k) => toNum(a.tasks[k].volume) > 0 && toNum(a.tasks[k].minutes) > 0))
      e.tasks = "Add a weekly volume and minutes for at least one task (questions 05 to 10) so we have something to measure.";
  }
  return e;
};

const Progress = ({ step }) => (
  <div data-testid="audit-progress">
    <div className="flex justify-between kicker"><span>Step {step + 1} of {STEPS.length}</span><span className="text-ink">{STEPS[step].label}</span></div>
    <div className="mt-3 h-[2px] bg-rule"><div className="h-full bg-vermilion transition-[width] duration-500" style={{ width: `${((step + 1) / STEPS.length) * 100}%` }} /></div>
  </div>
);

const FixPanel = ({ fields, onFix }) => (
  <div className="border border-vermilion bg-sheet p-6 sm:p-10" data-testid="audit-invalid">
    <p className="kicker-accent">One answer needs fixing</p>
    <p className="display text-3xl sm:text-4xl mt-3 font-medium">We couldn't make your report yet.</p>
    <ul className="mt-6 space-y-4">
      {fields.map((f) => (
        <li key={f.field} className="border-l-2 border-vermilion pl-4" data-testid={`audit-invalid-${fieldId(f.field)}`}>
          <p className="font-semibold">{RULES[f.field]?.label || "An answer"}: <span className="font-normal">{f.message}</span></p>
          <button type="button" className="link-u text-sm mt-1" onClick={() => onFix(f.field)} data-testid={`audit-invalid-${fieldId(f.field)}-fix`}>Fix this on step {stepOf(f.field) + 1}</button>
        </li>
      ))}
    </ul>
    <p className="mt-6 text-ink-2">Your answers are saved on this device.</p>
  </div>
);

const ErrorPanel = ({ onRetry, onEdit, message }) => (
  <div className="border border-vermilion bg-sheet p-6 sm:p-10" data-testid="audit-error">
    <p className="kicker-accent">Not quite</p>
    <p className="display text-3xl sm:text-4xl mt-3 font-medium" data-testid="audit-error-message">{message}</p>
    <p className="mt-4 text-ink-2">Your answers are saved on this device. Nothing needs re-entering.</p>
    <div className="mt-8 flex flex-col sm:flex-row gap-3">
      <button className="btn-accent" onClick={onRetry} data-testid="audit-retry-button">Try again</button>
      <button className="btn-line" onClick={onEdit} data-testid="audit-edit-answers-button">Review my answers</button>
    </div>
  </div>
);

// From the ROI calculator: only team size and hourly cost map directly. Per-task volumes are never invented.
const calcPrefill = () => {
  const q = new URLSearchParams(window.location.search);
  if (q.get("from") !== "calculator") return null;
  const team = Math.round(Number(q.get("team_size"))), rate = Number(q.get("hourly_cost")), tasks = Math.round(Number(q.get("tasks")));
  if (!(team >= 1) || !(rate >= 1)) return null;
  return { team_size: String(team), hourly_cost: String(rate), tasks: tasks >= 1 ? tasks : null, interest_tools: parseRoiTools(`tools=${q.get("interest") || ""}`) };
};

export default function Audit() {
  const nav = useNavigate();
  // Draft and calculator values load after hydration so the first render matches the pre-rendered HTML.
  const [prefill, setPrefill] = useState(null);
  const [a, setA] = useState(INITIAL);
  const loaded = useRef(false);
  useEffect(() => {
    const p = calcPrefill();
    setPrefill(p);
    setA(p ? { ...loadDraft(), tasks: blankTasks(), team_size: p.team_size, hourly_cost: p.hourly_cost, interest_tools: p.interest_tools } : { ...loadDraft(), interest_tools: [] });
    loaded.current = true;
  }, []);
  const [step, setStep] = useState(0);
  const [errors, setErrors] = useState({});
  const [status, setStatus] = useState("idle");
  const [bad, setBad] = useState([]);
  const [failMsg, setFailMsg] = useState(LLM_ERROR);
  const [focus, setFocus] = useState(null);

  useEffect(() => { if (loaded.current) localStorage.setItem(DRAFT_KEY, JSON.stringify(a)); }, [a]);
  useEffect(() => { if (!focus) window.scrollTo({ top: 0 }); }, [step, status, focus]);
  useEffect(() => {
    if (!focus || status !== "idle") return;
    const el = document.getElementById(`audit-${fieldId(focus)}`);
    if (el) { el.scrollIntoView({ block: "center" }); el.focus(); }
    setFocus(null);
  }, [focus, status, step]);
  const fixField = (field, all = bad) => {
    setErrors(Object.fromEntries(all.map((f) => [f.field, f.message])));
    setStep(stepOf(field)); setStatus("idle"); setFocus(field);
  };

  const set = (k, v) => { setA((p) => ({ ...p, [k]: v })); setErrors((p) => ({ ...p, [k]: undefined, ...(k === "email" ? {} : {}) })); };
  const setTask = (k, f, v) => { setA((p) => ({ ...p, tasks: { ...p.tasks, [k]: { ...p.tasks[k], [f]: v } } })); setErrors((p) => ({ ...p, tasks: undefined, [`tasks.${k}.${f}`]: undefined })); };

  const submit = async () => {
    const earlier = STEPS.slice(0, -1).flatMap((st) => Object.entries(stepErrors(st.key, a)).map(([field, message]) => ({ field, message })));
    if (earlier.length) { setBad(earlier); fixField(earlier[0].field, earlier); return; }
    const e = stepErrors("finish", a);
    setErrors(e);
    if (Object.keys(e).length) return;
    const attempt_id = a.attempt_id || (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()));
    const next = { ...a, attempt_id };
    setA(next);
    setStatus("submitting");
    try {
      const { data } = await http.post("/audit", buildPayload(next));
      localStorage.removeItem(DRAFT_KEY);
      sessionStorage.setItem("fw-audit-contact", JSON.stringify({ name: next.name.trim(), email: next.email.trim() }));
      nav(data.url_path);
    } catch (err) {
      const detail = err.response?.data?.detail;
      if (detail === EMAIL_ERROR) { setErrors({ email: EMAIL_ERROR }); setStatus("idle"); return; }
      const fields = err.response?.data?.fields;
      if (err.response?.status === 422 && Array.isArray(fields) && fields.length) { setBad(fields); setStatus("invalid"); return; }
      if (err.response?.status === 422 && typeof detail === "string") { setErrors({ tasks: detail }); setStatus("idle"); return; }
      const slow = !err.response || err.code === "ECONNABORTED" || [502, 503, 504].includes(err.response.status);
      setFailMsg(slow ? LLM_ERROR : (typeof detail === "string" ? detail : "Something on our side failed. Try again in a minute."));
      setStatus("error");
    }
  };

  const next = () => {
    const e = stepErrors(STEPS[step].key, a);
    setErrors(e);
    if (Object.keys(e).length) { const f = Object.keys(e).find((k) => RULES[k]); if (f) setFocus(f); return; }
    const attempt_id = a.attempt_id || (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`);
    if (!a.attempt_id) setA((p) => ({ ...p, attempt_id }));
    if (step < STEPS.length - 1 && (a.website_url.trim() || a.email.trim() || a.company_name.trim())) {
      const { email, name, company_name, website_url, model, ...answers } = buildPayload({ ...a, attempt_id });
      http.post("/audit/attempt", { attempt_id, email: email || null, name, company_name, website_url, model, step: STEPS[step].key, answers }).catch(() => {});
    }
    if (step === STEPS.length - 1) submit(); else setStep(step + 1);
  };

  const s = STEPS[step];
  return (
    <div data-testid="audit-page">
      <section className="wrap pt-12 sm:pt-16 pb-24 grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14">
        <aside className="lg:col-span-4">
          <p className="kicker"><span className="text-vermilion">No. 08</span> &nbsp;/&nbsp; Instant automation audit</p>
          <h1 className="display text-5xl sm:text-6xl mt-6 font-medium">Where does the week go?</h1>
          <p className="mt-5 text-ink-2 leading-relaxed">Rough numbers are fine. Your report shows every calculation, so you can see exactly where each figure comes from.</p>
          <div className="mt-8 hidden lg:block"><SampleReportButton testid="audit-sample-report" /></div>
        </aside>
        <div className="lg:col-span-8">
          {status === "submitting" && <AuditLoading answers={a} />}
          {status === "error" && <ErrorPanel message={failMsg} onRetry={submit} onEdit={() => { setStatus("idle"); setStep(0); }} />}
          {status === "invalid" && <FixPanel fields={bad} onFix={(f) => fixField(f)} />}
          {status === "idle" && (
            <form onSubmit={(e) => { e.preventDefault(); next(); }} noValidate data-testid={`audit-step-${s.key}`}>
              {prefill && (
                <p className="mb-8 border-l-2 border-vermilion bg-sheet px-4 py-3 text-[15px] leading-relaxed" data-testid="audit-calc-note">
                  We've filled in your team size and hourly cost from the calculator{prefill.interest_tools.length ? ", and noted the tools you picked" : ""}. Next, tell us which tasks make up your {prefill.tasks ?? "repetitive"} tasks a week.
                </p>
              )}
              <Progress step={step} />
              <div className="mt-10 rise" key={s.key}>
                {s.key === "business" && <BusinessStep a={a} set={set} />}
                {s.key === "team" && <TeamStep a={a} set={set} errors={errors} />}
                {s.key === "tools" && <ToolsStep a={a} set={set} />}
                {s.tasks && <TasksStep keys={s.tasks} start={s.start} a={a} setTask={setTask} errors={errors} />}
                {s.key === "finish" && <FinishStep a={a} set={set} errors={errors} />}
              </div>
              <div className="mt-12 pt-6 border-t border-ink flex items-center justify-between gap-4">
                <button type="button" onClick={() => setStep(step - 1)} disabled={step === 0} className="btn-line !px-4 sm:!px-6" data-testid="audit-back-button">
                  <ArrowLeft size={16} /> Back
                </button>
                {step < STEPS.length - 1
                  ? <button type="submit" className="btn-ink" data-testid="audit-next-button">Next <ArrowRight size={16} /></button>
                  : <button type="submit" className="btn-accent" data-testid="audit-submit-button">Get my report</button>}
              </div>
            </form>
          )}
        </div>
      </section>
    </div>
  );
}
