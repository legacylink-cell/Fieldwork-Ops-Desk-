import { useState } from "react";
import { http, EMAIL_RE } from "@/lib/api";

export const CONTACT_SUCCESS = "We read every message ourselves and aim to reply within two business days.";
const EMPTY = { name: "", email: "", company: "", phone: "", message: "" };

const validate = (f, short) => {
  const e = {};
  if (!f.name.trim()) e.name = "Tell us your name.";
  if (!f.email.trim()) e.email = "We need an email to reply to.";
  else if (!EMAIL_RE.test(f.email.trim())) e.email = "Enter a valid email address.";
  if (!short && !f.company.trim()) e.company = "Which business is this for?";
  if (!f.message.trim()) e.message = "Tell us a little about what's eating your week.";
  return e;
};

const Field = ({ id, label, value, onChange, error, as = "input", prefix, ...rest }) => {
  const Tag = as;
  return (
    <div>
      <label htmlFor={`${prefix}-${id}`} className="label">{label}</label>
      <Tag id={`${prefix}-${id}`} value={value} onChange={(e) => onChange(id, e.target.value)}
        className={`field ${error ? "field-error" : ""} ${as === "textarea" ? "min-h-[140px] resize-y" : ""}`}
        aria-invalid={!!error} data-testid={`${prefix}-${id}-input`} {...rest} />
      {error && <p className="err" data-testid={`${prefix}-${id}-error`}>{error}</p>}
    </div>
  );
};

const Success = ({ prefix }) => (
  <div className="border border-ink bg-sheet p-8 sm:p-12" data-testid={`${prefix}-success`}>
    <p className="kicker-accent">Received</p>
    <p className="display text-3xl sm:text-4xl mt-4 font-medium" data-testid={`${prefix}-success-message`}>Thanks. {CONTACT_SUCCESS}</p>
    <p className="mt-6 text-ink-2">We'll write back to the email you gave us, usually with two or three questions and a suggested time for a call.</p>
  </div>
);

// Saves a "Contact form" lead. The short version (homepage) skips the company field.
export const ContactForm = ({ prefix = "contact", short = false }) => {
  const [f, setF] = useState(EMPTY);
  const [errors, setErrors] = useState({});
  const [status, setStatus] = useState("idle");
  const set = (k, v) => { setF((p) => ({ ...p, [k]: v })); if (errors[k]) setErrors((p) => ({ ...p, [k]: undefined })); };

  const submit = async (ev) => {
    ev.preventDefault();
    const e = validate(f, short);
    setErrors(e);
    if (Object.keys(e).length) return;
    setStatus("sending");
    try {
      await http.post("/contact", { ...f, form: short ? "home" : "contact" });
      setStatus("done");
    } catch (err) {
      const be = err.response?.data?.detail?.errors;
      if (be) setErrors(be);
      setStatus(be ? "idle" : "failed");
    }
  };

  if (status === "done") return <Success prefix={prefix} />;
  return (
    <form noValidate onSubmit={submit} className="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-8" data-testid={`${prefix}-form`}>
      <Field prefix={prefix} id="name" label="Your name *" value={f.name} onChange={set} error={errors.name} autoComplete="name" />
      <Field prefix={prefix} id="email" label="Email *" type="email" value={f.email} onChange={set} error={errors.email} autoComplete="email" />
      {!short && <Field prefix={prefix} id="company" label="Company *" value={f.company} onChange={set} error={errors.company} autoComplete="organization" />}
      <Field prefix={prefix} id="phone" label="Phone (optional)" type="tel" value={f.phone} onChange={set} autoComplete="tel" />
      <div className="sm:col-span-2">
        <Field prefix={prefix} id="message" as="textarea" label="What's eating your week? *" value={f.message} onChange={set} error={errors.message}
          placeholder="We send about 60 invoices a week and chase half of them by hand…" />
      </div>
      <div className="sm:col-span-2 flex flex-col sm:flex-row sm:items-center gap-4">
        <button type="submit" className="btn-accent" disabled={status === "sending"} data-testid={`${prefix}-submit-button`}>
          {status === "sending" ? "Sending…" : "Send it over"}
        </button>
        {status === "failed" && <p className="err !mt-0" data-testid={`${prefix}-submit-error`}>That didn't go through. Check your connection and try again.</p>}
      </div>
    </form>
  );
};
