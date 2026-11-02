import { useState } from "react";
import { http, EMAIL_RE } from "@/lib/api";
import { PageHero } from "@/components/site/Bits";
import { BookCall } from "@/components/site/BookCall";

const SUCCESS = "Thanks, a person on our team will reply, usually within two business days.";
const EMPTY = { name: "", email: "", company: "", phone: "", message: "" };

const validate = (f) => {
  const e = {};
  if (!f.name.trim()) e.name = "Tell us your name.";
  if (!f.email.trim()) e.email = "We need an email to reply to.";
  else if (!EMAIL_RE.test(f.email.trim())) e.email = "Enter a valid email address.";
  if (!f.company.trim()) e.company = "Which business is this for?";
  if (!f.message.trim()) e.message = "Tell us a little about what's eating your week.";
  return e;
};

const Field = ({ id, label, value, onChange, error, as = "input", ...rest }) => {
  const Tag = as;
  return (
    <div>
      <label htmlFor={`contact-${id}`} className="label">{label}</label>
      <Tag id={`contact-${id}`} value={value} onChange={(e) => onChange(id, e.target.value)}
        className={`field ${error ? "field-error" : ""} ${as === "textarea" ? "min-h-[140px] resize-y" : ""}`}
        aria-invalid={!!error} data-testid={`contact-${id}-input`} {...rest} />
      {error && <p className="err" data-testid={`contact-${id}-error`}>{error}</p>}
    </div>
  );
};

const Success = () => (
  <div className="border border-ink bg-sheet p-8 sm:p-12" data-testid="contact-success">
    <p className="kicker-accent">Received</p>
    <p className="display text-3xl sm:text-4xl mt-4 font-medium" data-testid="contact-success-message">{SUCCESS}</p>
    <p className="mt-6 text-ink-2">We'll write back to the email you gave us, usually with two or three questions and a suggested time for a call.</p>
  </div>
);

export default function Contact() {
  const [f, setF] = useState(EMPTY);
  const [errors, setErrors] = useState({});
  const [status, setStatus] = useState("idle");
  const set = (k, v) => { setF((p) => ({ ...p, [k]: v })); if (errors[k]) setErrors((p) => ({ ...p, [k]: undefined })); };

  const submit = async (ev) => {
    ev.preventDefault();
    const e = validate(f);
    setErrors(e);
    if (Object.keys(e).length) return;
    setStatus("sending");
    try {
      await http.post("/contact", f);
      setStatus("done");
    } catch (err) {
      const be = err.response?.data?.detail?.errors;
      if (be) setErrors(be);
      setStatus(be ? "idle" : "failed");
    }
  };

  return (
    <div data-testid="contact-page">
      <PageHero n="06" label="Contact" testid="contact-hero"
        title={<>Book a 20-minute discovery call. <em className="font-normal">No slides.</em></>}
        intro="Tell us what's taking too long. We'll come back with questions, a rough number and whether we're the right people for it." />
      <section className="wrap grid grid-cols-1 lg:grid-cols-12 gap-12">
        <div className="lg:col-span-7">
          {status === "done" ? <Success /> : (
            <form noValidate onSubmit={submit} className="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-8" data-testid="contact-form">
              <Field id="name" label="Your name *" value={f.name} onChange={set} error={errors.name} autoComplete="name" />
              <Field id="email" label="Email *" type="email" value={f.email} onChange={set} error={errors.email} autoComplete="email" />
              <Field id="company" label="Company *" value={f.company} onChange={set} error={errors.company} autoComplete="organization" />
              <Field id="phone" label="Phone (optional)" type="tel" value={f.phone} onChange={set} autoComplete="tel" />
              <div className="sm:col-span-2">
                <Field id="message" as="textarea" label="What's eating your week? *" value={f.message} onChange={set} error={errors.message}
                  placeholder="We send about 60 invoices a week and chase half of them by hand…" />
              </div>
              <div className="sm:col-span-2 flex flex-col sm:flex-row sm:items-center gap-4">
                <button type="submit" className="btn-accent" disabled={status === "sending"} data-testid="contact-submit-button">
                  {status === "sending" ? "Sending…" : "Send it over"}
                </button>
                {status === "failed" && <p className="err !mt-0" data-testid="contact-submit-error">That didn't go through. Check your connection and try again.</p>}
              </div>
            </form>
          )}
        </div>
        <aside className="lg:col-span-4 lg:col-start-9 border-t border-ink pt-6" data-testid="contact-aside">
          <p className="kicker-accent">What happens next</p>
          <ol className="mt-4">
            {["A person on our team reads every message.", "We aim to reply within two business days, with two or three questions and a time for a call.", "On the call we look at your numbers together. If we're not a fit, we'll say so."].map((t, i) => (
              <li key={t} className="py-4 border-b border-rule flex gap-4"><span className="figure text-vermilion text-sm">{String(i + 1).padStart(2, "0")}</span><span className="text-ink-2">{t}</span></li>
            ))}
          </ol>
        </aside>
      </section>
      <section className="wrap mt-20" data-testid="contact-book-section">
        <div className="pt-6 rule-ink grid grid-cols-1 lg:grid-cols-12 gap-8 items-end">
          <div className="lg:col-span-8">
            <p className="kicker-accent">Rather talk it through?</p>
            <h2 className="display text-4xl sm:text-5xl mt-2">Or pick a time that suits you.</h2>
            <p className="mt-4 max-w-2xl text-ink-2">A 20-minute discovery call on video with the person who'd do the work. Bring one task that eats your week.</p>
          </div>
          <div className="lg:col-span-4 lg:justify-self-end">
            <BookCall className="btn-accent" testid="contact-book-call-cta">Book a 20-minute discovery call</BookCall>
          </div>
        </div>
      </section>
    </div>
  );
}
