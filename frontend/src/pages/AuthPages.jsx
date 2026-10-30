import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { http, errText, EMAIL_RE } from "@/lib/api";
import { useAuth, homeFor } from "@/context/AuthContext";

const safeNext = (n) => (n && n.startsWith("/") && !n.startsWith("//") ? n : null);

export const Field = ({ id, label, error, ...rest }) => (
  <div>
    <label htmlFor={`auth-${id}`} className="label">{label}</label>
    <input id={`auth-${id}`} className={`field ${error ? "field-error" : ""}`} data-testid={`auth-${id}-input`} {...rest} />
    {error && <p className="err" data-testid={`auth-${id}-error`}>{error}</p>}
  </div>
);

export const Shell = ({ n, kicker, title, children, aside, heading = "Sign in to Fieldwork" }) => (
  <section className="wrap pt-12 sm:pt-16 pb-10 grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14">
    <div className="lg:col-span-5">
      <p className="kicker"><span className="text-vermilion">No. {n}</span> &nbsp;/&nbsp; {kicker}</p>
      <h1 className="display text-5xl sm:text-6xl mt-6 font-medium">{title}</h1>
      <div className="mt-6 text-ink-2 leading-relaxed">{aside}</div>
    </div>
    <div className="lg:col-span-6 lg:col-start-7 border border-ink bg-sheet p-6 sm:p-10">
      <h2 className="display text-2xl sm:text-3xl font-medium mb-8" data-testid="auth-card-heading">{heading}</h2>
      {children}
    </div>
  </section>
);

const useAuthSubmit = () => {
  const { setUser } = useAuth();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const finish = (u) => { setUser(u); nav(next || homeFor(u), { replace: true }); };
  return { next, finish };
};

export function Login() {
  const { next, finish } = useAuthSubmit();
  const [f, setF] = useState({ email: "", password: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    if (!f.email.trim() || !f.password) { setErr("Enter your email and password."); return; }
    setBusy(true); setErr("");
    try { const { data } = await http.post("/auth/login", f); finish(data.user); }
    catch (ex) { setErr(errText(ex)); }
    finally { setBusy(false); }
  };
  const nextQ = next ? `?next=${encodeURIComponent(next)}` : "";
  return (
    <Shell n="09" kicker="Sign in" title="Welcome back." aside={<>Clients see their projects, savings, invoices and messages here. New here? <Link to={`/signup${nextQ}`} className="text-ink underline underline-offset-4" data-testid="login-signup-link">Create an account</Link>.</>}>
      <form onSubmit={submit} noValidate className="space-y-7" data-testid="login-form">
        <Field id="email" label="Email" type="email" autoComplete="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
        <Field id="password" label="Password" type="password" autoComplete="current-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
        {err && <p className="err" data-testid="login-error">{err}</p>}
        <button type="submit" disabled={busy} className="btn-accent w-full" data-testid="login-submit-button">{busy ? "Signing in…" : "Sign in"}</button>
        <p className="text-sm text-ink-2"><Link to="/forgot-password" className="text-ink underline underline-offset-4" data-testid="login-forgot-link">Forgot password?</Link> <span className="text-ink-3">Never set one? This works too.</span></p>
      </form>
    </Shell>
  );
}

export function Signup() {
  const { next, finish } = useAuthSubmit();
  const [f, setF] = useState({ name: "", company: "", email: "", password: "" });
  const [errors, setErrors] = useState({});
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => { setF({ ...f, [k]: e.target.value }); setErrors({ ...errors, [k]: undefined }); };
  const submit = async (e) => {
    e.preventDefault();
    const v = {};
    if (!f.name.trim()) v.name = "Tell us your name.";
    if (!f.company.trim()) v.company = "Tell us your company name.";
    if (!EMAIL_RE.test(f.email.trim())) v.email = "Enter a valid email address.";
    if (f.password.length < 8) v.password = "Use at least 8 characters";
    setErrors(v); setErr("");
    if (Object.keys(v).length) return;
    setBusy(true);
    try { const { data } = await http.post("/auth/register", f); finish(data.user); }
    catch (ex) { setErr(errText(ex)); }
    finally { setBusy(false); }
  };
  const nextQ = next ? `?next=${encodeURIComponent(next)}` : "";
  return (
    <Shell n="10" kicker="Create an account" heading="Create your account" title="Open your client portal." aside={<>New accounts get a 14-day free trial of every tool once you verify your email. No card needed. Use the same email you ran the audit with and your reports will be waiting. Already have an account? <Link to={`/login${nextQ}`} className="text-ink underline underline-offset-4" data-testid="signup-login-link">Sign in</Link>.</>}>
      <form onSubmit={submit} noValidate className="space-y-7" data-testid="signup-form">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-7">
          <Field id="name" label="Your name" autoComplete="name" value={f.name} onChange={set("name")} error={errors.name} />
          <Field id="company" label="Company" autoComplete="organization" value={f.company} onChange={set("company")} error={errors.company} />
        </div>
        <Field id="email" label="Work email" type="email" autoComplete="email" value={f.email} onChange={set("email")} error={errors.email} />
        <Field id="password" label="Password (8+ characters)" type="password" autoComplete="new-password" value={f.password} onChange={set("password")} error={errors.password} />
        {err && <p className="err" data-testid="signup-error">{err}</p>}
        <button type="submit" disabled={busy} className="btn-accent w-full" data-testid="signup-submit-button">{busy ? "Creating…" : "Create account"}</button>
        <p className="text-sm text-ink-2" data-testid="signup-legal-note">By creating an account you agree to the <Link to="/terms" className="text-ink underline underline-offset-4" data-testid="signup-terms-link">Terms</Link> and <Link to="/privacy" className="text-ink underline underline-offset-4" data-testid="signup-privacy-link">Privacy Policy</Link>.</p>
      </form>
    </Shell>
  );
}
