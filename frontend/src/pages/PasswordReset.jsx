import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { http, errText, EMAIL_RE } from "@/lib/api";
import { Field, Shell } from "@/pages/AuthPages";

export function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    if (!EMAIL_RE.test(email.trim())) { setErr("Enter a valid email address."); return; }
    setBusy(true); setErr("");
    try { const { data } = await http.post("/auth/forgot", { email }); setMsg(data.message); }
    catch (ex) { setErr(errText(ex)); }
    finally { setBusy(false); }
  };
  return (
    <Shell n="09" kicker="Reset password" title="Forgot your password?" heading="Reset your password"
      aside={<>Enter the email you use for Fieldwork and we'll send you a link to choose a new password. Remembered it? <Link to="/login" className="text-ink underline underline-offset-4" data-testid="forgot-login-link">Sign in</Link>.</>}>
      {msg ? (
        <div className="space-y-6" data-testid="forgot-sent">
          <p className="text-lg leading-relaxed" data-testid="forgot-sent-message">{msg}</p>
          <p className="text-sm text-ink-2">Check your spam folder if it doesn't arrive in a few minutes.</p>
          <Link to="/login" className="btn-line" data-testid="forgot-back-to-login">Back to sign in</Link>
        </div>
      ) : (
        <form onSubmit={submit} noValidate className="space-y-7" data-testid="forgot-form">
          <Field id="email" label="Email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          {err && <p className="err" data-testid="forgot-error">{err}</p>}
          <button type="submit" disabled={busy} className="btn-accent w-full" data-testid="forgot-submit-button">{busy ? "Sending…" : "Send reset link"}</button>
        </form>
      )}
    </Shell>
  );
}

const Expired = () => (
  <div className="space-y-6" data-testid="reset-expired">
    <p className="text-lg leading-relaxed" data-testid="reset-expired-message">This reset link has expired or was already used.</p>
    <Link to="/forgot-password" className="btn-accent" data-testid="reset-send-new-link">Send a new link</Link>
  </div>
);

export function ResetPassword() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [valid, setValid] = useState(null);
  const [f, setF] = useState({ password: "", confirm: "" });
  const [errors, setErrors] = useState({});
  const [err, setErr] = useState("");
  const [done, setDone] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    http.get("/auth/reset/check", { params: { token } }).then(({ data }) => setValid(data.valid)).catch(() => setValid(false));
  }, [token]);
  const set = (k) => (e) => { setF({ ...f, [k]: e.target.value }); setErrors({}); };
  const submit = async (e) => {
    e.preventDefault();
    const v = {};
    if (f.password.length < 8) v.password = "Use at least 8 characters";
    else if (f.confirm !== f.password) v.confirm = "Passwords don't match";
    setErrors(v); setErr("");
    if (Object.keys(v).length) return;
    setBusy(true);
    try { const { data } = await http.post("/auth/reset", { token, password: f.password }); setDone(data.message); }
    catch (ex) { if (ex.response?.status === 400) setValid(false); else setErr(errText(ex)); }
    finally { setBusy(false); }
  };
  return (
    <Shell n="09" kicker="Reset password" title="Choose a new password." heading="Set a new password"
      aside={<>Use 8 or more characters. Once it's saved, every device signed in to your account is signed out.</>}>
      {done ? (
        <div className="space-y-6" data-testid="reset-done">
          <p className="text-lg leading-relaxed" data-testid="reset-done-message">{done}</p>
          <Link to="/login" className="btn-accent" data-testid="reset-sign-in">Sign in</Link>
        </div>
      ) : valid === null ? <p className="kicker" data-testid="reset-checking">Checking your link…</p> : !valid ? <Expired /> : (
        <form onSubmit={submit} noValidate className="space-y-7" data-testid="reset-form">
          <Field id="password" label="New password (8+ characters)" type="password" autoComplete="new-password" value={f.password} onChange={set("password")} error={errors.password} />
          <Field id="confirm" label="Confirm new password" type="password" autoComplete="new-password" value={f.confirm} onChange={set("confirm")} error={errors.confirm} />
          {err && <p className="err" data-testid="reset-error">{err}</p>}
          <button type="submit" disabled={busy} className="btn-accent w-full" data-testid="reset-submit-button">{busy ? "Saving…" : "Save new password"}</button>
        </form>
      )}
    </Shell>
  );
}
