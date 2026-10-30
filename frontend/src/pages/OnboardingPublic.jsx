import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { FileDown } from "lucide-react";
import { http, API, errText } from "@/lib/api";

const Input = ({ f, v, set, err }) => {
  const base = `w-full border ${err ? "border-red-600" : "border-neutral-300"} p-3 outline-none focus:border-neutral-900 bg-white`;
  const id = `fld-${f.id}`;
  const label = <label htmlFor={id} className="block font-medium mb-1">{f.label}{f.required && <span className="text-red-700"> *</span>}</label>;
  let control;
  if (f.type === "long_text") control = <textarea id={id} rows={4} className={base} value={v || ""} onChange={(e) => set(e.target.value)} data-testid={`onb-input-${f.id}`} />;
  else if (f.type === "single_choice") control = (
    <div className="space-y-1" data-testid={`onb-input-${f.id}`}>{f.options.map((o) => <label key={o} className="flex items-center gap-2"><input type="radio" name={id} checked={v === o} onChange={() => set(o)} /> {o}</label>)}</div>);
  else if (f.type === "multiple_choice") control = (
    <div className="space-y-1" data-testid={`onb-input-${f.id}`}>{f.options.map((o) => <label key={o} className="flex items-center gap-2"><input type="checkbox" checked={(v || []).includes(o)} onChange={(e) => set(e.target.checked ? [...(v || []), o] : (v || []).filter((x) => x !== o))} /> {o}</label>)}</div>);
  else if (f.type === "checkbox") return (
    <div><label className="flex items-start gap-2"><input id={id} type="checkbox" checked={!!v} onChange={(e) => set(e.target.checked)} className="mt-1" data-testid={`onb-input-${f.id}`} /><span>{f.label}{f.required && <span className="text-red-700"> *</span>}</span></label>
      {err && <p className="mt-1 text-sm text-red-700" data-testid={`onb-error-${f.id}`}>{err}</p>}</div>);
  else control = <input id={id} type={{ email: "email", phone: "tel", date: "date" }[f.type] || "text"} className={base} value={v || ""} onChange={(e) => set(e.target.value)} data-testid={`onb-input-${f.id}`} />;
  return <div>{label}{control}{err && <p className="mt-1 text-sm text-red-700" data-testid={`onb-error-${f.id}`}>{err}</p>}</div>;
};

export default function OnboardingPublic() {
  const { token } = useParams();
  const [p, setP] = useState(null);
  const [ans, setAns] = useState({});
  const [errs, setErrs] = useState({});
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [missing, setMissing] = useState("");
  useEffect(() => {
    const m = document.createElement("meta"); m.name = "robots"; m.content = "noindex, nofollow"; document.head.appendChild(m);
    http.get(`/public/onboarding/${token}`).then(({ data }) => { setP(data); document.title = `Welcome to ${data.business.name}`; }).catch(() => setMissing("We couldn't find this welcome pack. Check the link in your email."));
    return () => m.remove();
  }, [token]);
  const submit = async (e) => {
    e.preventDefault();
    const local = {};
    p.form.forEach((f) => { const v = ans[f.id]; if (f.required && (v === undefined || v === "" || v === false || (Array.isArray(v) && !v.length))) local[f.id] = "This field is required"; });
    setErrs(local);
    if (Object.keys(local).length) { document.querySelector(`[data-testid="onb-error-${Object.keys(local)[0]}"]`)?.scrollIntoView({ block: "center" }); return; }
    setBusy(true);
    try { const { data } = await http.post(`/public/onboarding/${token}/submit`, { answers: ans }); setMsg(data.message); }
    catch (e2) { if (e2.response?.data?.errors) setErrs(e2.response.data.errors); else setErrs({ _: errText(e2) }); } finally { setBusy(false); }
  };
  if (missing) return <main className="min-h-screen grid place-items-center p-6"><p data-testid="onb-public-missing">{missing}</p></main>;
  if (!p) return <main className="min-h-screen bg-white" />;
  const b = p.business;
  const pk = p.pack;
  const done = msg || p.status === "Completed";
  return (
    <main className="min-h-screen bg-[#F4F2EE] py-8 sm:py-14 px-3 font-sans text-neutral-900" data-testid="onb-public-page">
      <article className="max-w-3xl mx-auto bg-white p-6 sm:p-12">
        <header className="flex flex-wrap items-start justify-between gap-6 pb-6 border-b-4" style={{ borderColor: b.color }}>
          {b.logo_url ? <img src={b.logo_url} alt={b.name} className="max-h-16 max-w-[220px] object-contain" data-testid="onb-public-logo" /> : <p className="text-3xl font-serif">{b.name}</p>}
          <a href={`${API}/public/onboarding/${token}/pdf`} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-2 border border-neutral-900 px-4 py-2 text-sm font-semibold" data-testid="onb-public-pdf"><FileDown size={15} /> Download PDF</a>
        </header>
        <h1 className="mt-8 text-4xl font-serif" data-testid="onb-public-title">Welcome, {p.customer_name.split(" ")[0]}</h1>
        <div className="mt-6 space-y-4 text-lg leading-relaxed">{pk.welcome.split("\n\n").map((x, i) => <p key={i}>{x}</p>)}</div>
        {pk.timeline.length > 0 && <section className="mt-10"><p className="text-xs uppercase tracking-wider text-neutral-600">What to expect</p>
          <ol className="mt-3 space-y-4">{pk.timeline.map((t, i) => <li key={i} className="flex gap-4"><span className="font-semibold" style={{ color: b.color }}>{i + 1}</span><div><p className="font-semibold">{t.step}</p><p className="text-neutral-600">{t.detail}</p></div></li>)}</ol></section>}
        {pk.checklist.length > 0 && <section className="mt-10"><p className="text-xs uppercase tracking-wider text-neutral-600">Checklist</p><ul className="mt-3 space-y-2">{pk.checklist.map((c, i) => <li key={i} className="flex gap-3"><span style={{ color: b.color }}>■</span>{c}</li>)}</ul></section>}
        {pk.faqs.length > 0 && <section className="mt-10"><p className="text-xs uppercase tracking-wider text-neutral-600">Questions</p>
          <dl className="mt-3 space-y-4">{pk.faqs.map((f, i) => <div key={i}><dt className="font-semibold">{f.q}</dt><dd className="text-neutral-700">{f.a}</dd></div>)}</dl></section>}
        <section className="mt-12 border-t-2 border-neutral-900 pt-8" data-testid="onb-public-form">
          <p className="text-2xl font-serif">Your intake form</p>
          {done ? <p className="mt-4 p-5 border-l-4 bg-neutral-50" style={{ borderColor: b.color }} data-testid="onb-public-done">{msg || "Thanks, this form is already complete."}</p> : (
            <form onSubmit={submit} noValidate className="mt-6 space-y-6">
              {p.form.map((f) => <Input key={f.id} f={f} v={ans[f.id]} set={(v) => setAns({ ...ans, [f.id]: v })} err={errs[f.id]} />)}
              {errs._ && <p className="text-sm text-red-700">{errs._}</p>}
              <button disabled={busy} className="px-6 py-3 text-white font-semibold" style={{ background: b.color }} data-testid="onb-public-submit">{busy ? "Sending…" : "Submit"}</button>
            </form>
          )}
        </section>
        {pk.contact && <p className="mt-10 text-sm text-neutral-600 whitespace-pre-line">{pk.contact}</p>}
      </article>
      <p className="mt-6 text-center text-xs text-neutral-500">Sent with Fieldwork</p>
    </main>
  );
}
