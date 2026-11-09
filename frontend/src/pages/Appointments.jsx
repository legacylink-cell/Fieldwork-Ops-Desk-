import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Upload, RefreshCw } from "lucide-react";
import { http, errText } from "@/lib/api";
import { Block, Pill, Empty, statusLabel } from "@/components/app/Ui";
import { ToolGate } from "@/components/app/ToolGate";
import { TrialMeters } from "@/components/app/Trial";
import { ConfirmPlan } from "@/components/app/ChaserSafety";
import { StatusBar, GuestTip, LinkHelp, BookingTools, GoogleConnect, planText, needsEmail } from "@/components/app/AppointmentsAuto";

const NOT_FEED = "That link isn't a calendar feed. Use your calendar's private iCal address.";
const EMBED = "That's the embed or public web link, which shows a web page, not your appointments. In Google Calendar use \"Secret address in iCal format\" (it ends in basic.ics). If you don't see it, your Google Workspace admin has turned it off.";

const Feed = ({ s, reload }) => {
  const [url, setUrl] = useState("");
  const [kw, setKw] = useState(s.keyword || "");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [help, setHelp] = useState(false);
  const [ack, setAck] = useState(false);
  const connect = async (e) => {
    e.preventDefault(); setErr("");
    if (/calendar\.google\.com/i.test(url) && /\/embed|[?&]cid=/i.test(url)) { setErr(EMBED); setHelp(true); return; }
    if (!s.feed_ack && !ack) { setAck(true); return; }
    setBusy(true);
    try { const { data } = await http.post("/portal/appointments/feed", { url, keyword: kw, confirm: true }); toast(data.message); setUrl(""); setAck(false); reload(); }
    catch (e2) { const m = errText(e2); setErr(m); setAck(false); if (m === NOT_FEED || m === EMBED) setHelp(true); } finally { setBusy(false); }
  };
  const sync = async () => {
    setBusy(true);
    try { const { data } = await http.post("/portal/appointments/feed/sync"); toast(data.message); reload(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  const off = async () => { await http.delete("/portal/appointments/feed"); reload(); };
  return (
    <div data-testid="appt-feed">
      {s.connected && (
        <div className="mb-6 flex flex-wrap items-center gap-3">
          <p className={s.feed_status === "ok" ? "display text-2xl" : "err"} data-testid="appt-feed-status">{s.feed_message || "Connected"}</p>
          <span className="font-mono text-xs text-ink-2" data-testid="appt-feed-url">{s.feed_url}</span>
          <button onClick={sync} disabled={busy} className="btn-line !py-2" data-testid="appt-feed-sync"><RefreshCw size={14} /> Sync now</button>
          <button onClick={off} className="text-sm underline underline-offset-4 text-vermilion" data-testid="appt-feed-disconnect">Disconnect</button>
        </div>
      )}
      <form onSubmit={connect} className="grid grid-cols-1 md:grid-cols-12 gap-4 items-end">
        <div className="md:col-span-7"><label className="label" htmlFor="appt-url">{s.connected ? "Replace calendar link" : "Private calendar link (iCal / ICS)"}</label>
          <input id="appt-url" className="field !text-base" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://calendar.google.com/calendar/ical/…/basic.ics" required data-testid="appt-feed-input" /></div>
        <div className="md:col-span-3"><label className="label" htmlFor="appt-kw">Only titles containing (optional)</label>
          <input id="appt-kw" className="field !text-base" value={kw} onChange={(e) => setKw(e.target.value)} data-testid="appt-feed-keyword" /></div>
        <div className="md:col-span-2"><button disabled={busy} className="btn-accent w-full" data-testid="appt-feed-connect">{busy ? "Checking…" : "Connect"}</button></div>
      </form>
      {err && <p className="err" data-testid="appt-feed-error">{err}</p>}
      {ack && <ConfirmPlan plan={{ message: "Reminders will go out automatically for new events in this calendar, at the times set under Reminder email. You won't be asked for each event. A customer reply pauses that appointment's reminders.", steps: [] }}
        testid="appt-feed-confirm" startLabel="Connect and send reminders" onStart={() => connect({ preventDefault() {} })} onCancel={() => setAck(false)} />}
      <button onClick={() => setHelp(!help)} className="mt-3 text-sm underline underline-offset-4" data-testid="appt-feed-help-toggle">Where do I find this link?</button>
      {help && <LinkHelp />}
      <p className="mt-3 font-mono text-xs text-ink-2">We read it every 15 minutes. All-day and declined events are skipped. Times use your business timezone ({s.timezone}).</p>
    </div>
  );
};

const AddEmail = ({ a, reload }) => {
  const [v, setV] = useState("");
  const [err, setErr] = useState("");
  const save = async (e) => {
    e.preventDefault(); setErr("");
    try { await http.patch(`/portal/appointments/${a.id}/email`, { customer_email: v }); reload(); } catch (e2) { setErr(errText(e2)); }
  };
  return (
    <form onSubmit={save} className="flex flex-wrap gap-2 items-center" data-testid={`appt-add-email-${a.id}`}>
      <span className="font-mono text-xs text-vermilion" data-testid={`appt-no-email-${a.id}`}>No customer email</span>
      <input type="email" className="field !text-sm !py-1 !w-56" value={v} onChange={(e) => setV(e.target.value)} placeholder="customer@email.com" aria-label="Customer email" data-testid={`appt-email-input-${a.id}`} />
      <button className="btn-line !py-1" data-testid={`appt-email-save-${a.id}`}>Add</button>
      {err && <span className="err !mt-0">{err}</span>}
    </form>
  );
};

const hrs = (m) => (m % 60 === 0 ? `${m / 60}h` : `${m}m`);

const Row = ({ a, reload, open, setOpen, tz }) => {
  const [plan, setPlan] = useState(null);
  const at = (iso) => new Date(iso).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: tz || undefined, timeZoneName: tz ? "short" : undefined });
  const cancel = async () => { try { await http.post(`/portal/appointments/${a.id}/cancel`); reload(); } catch (e) { toast(errText(e)); } };
  const del = async () => { await http.delete(`/portal/appointments/${a.id}`); reload(); };
  const ask = async () => { try { setPlan((await http.get(`/portal/appointments/${a.id}/plan`)).data); } catch (e) { toast(errText(e)); } };
  const resume = async () => { try { await http.post(`/portal/appointments/${a.id}/resume`); setPlan(null); toast("Reminders scheduled."); reload(); } catch (e) { toast(errText(e)); } };
  return (
    <li className="border-b border-rule" data-testid={`appt-row-${a.id}`}>
      <button onClick={() => setOpen(open ? null : a.id)} className="w-full py-3 grid grid-cols-12 gap-3 items-center text-left hover:bg-sheet">
        <span className="col-span-12 sm:col-span-4 font-mono text-xs" data-testid={`appt-row-time-${a.id}`}>{a.start_local}</span>
        <span className="col-span-7 sm:col-span-4" data-testid={`appt-row-name-${a.id}`}>{a.customer_name}{a.title && a.title !== a.customer_name ? <span className="text-ink-2 text-sm"> · {a.title}</span> : ""}
          {needsEmail(a) && <span className="ml-2 inline-block border border-vermilion text-vermilion font-mono text-[10px] uppercase tracking-[0.12em] px-1.5 py-0.5" data-testid={`appt-row-needs-email-${a.id}`}>Needs customer email</span>}</span>
        <span className="col-span-5 sm:col-span-4 text-right"><Pill status={new Date(a.start) <= new Date() && ["Scheduled", "Reminded"].includes(a.status) ? "Past" : a.status} testid={`appt-row-status-${a.id}`} /></span>
        {planText(a, tz) && <span className="col-span-12 -mt-1 font-mono text-xs text-ink-2" data-testid={`appt-row-plan-${a.id}`}>{planText(a, tz)}</span>}
      </button>
      <div className="pb-3 -mt-1">{a.customer_email ? <span className="text-sm text-ink-2" data-testid={`appt-row-email-${a.id}`}>{a.customer_email}</span> : a.status !== "Cancelled" && <AddEmail a={a} reload={reload} />}
        {a.pause_reason && a.status !== "Cancelled" && <span className="ml-3 font-mono text-xs text-vermilion" data-testid={`appt-row-paused-${a.id}`}>{a.pause_reason}</span>}</div>
      {open && (
        <div className="pb-5" data-testid={`appt-detail-${a.id}`}>
          <p className="text-sm text-ink-2">{a.duration_min} min{a.location ? ` · ${a.location}` : ""}{a.notes ? ` · ${a.notes}` : ""} · from {{ feed: "your calendar link", google: "Google Calendar", calcom: "Cal.com", calendly: "Calendly", csv: "CSV import" }[a.source] || "added by hand"}</p>
          {a.last_reply && (
            <div className="mt-3 border-l-2 border-vermilion pl-3" data-testid={`appt-reply-${a.id}`}>
              <p className="kicker">Reply from {a.last_reply.from} · {at(a.last_reply.at)}</p>
              <p className="mt-1 text-sm whitespace-pre-line break-words">{a.last_reply.text || "(no text)"}</p>
            </div>
          )}
          <ol className="mt-3 flex flex-wrap gap-2" data-testid={`appt-history-${a.id}`}>
            {a.reminders.length ? a.reminders.map((r) => (
              <li key={r.offset} className="border border-rule px-2 py-1 font-mono text-xs" title={r.error || ""}>{hrs(r.offset)} before: {r.status}{r.sent_at ? ` ${at(r.sent_at)}` : r.due_at ? ` ${at(r.due_at)}` : ""}{r.error && r.status !== "Sent" ? ` (${statusLabel(r.error)})` : ""}</li>
            )) : <li className="font-mono text-xs text-ink-2">No reminders scheduled</li>}
          </ol>
          <div className="mt-4 flex flex-wrap gap-3">
            {a.pause_reason && a.status !== "Cancelled" && <button onClick={ask} className="btn-ink !py-2" data-testid={`appt-resume-${a.id}`}>Schedule reminders</button>}
            {a.status !== "Cancelled" && <button onClick={cancel} className="btn-line !py-2" data-testid={`appt-cancel-${a.id}`}>Cancel appointment</button>}
            <button onClick={del} className="text-sm underline underline-offset-4 text-vermilion" data-testid={`appt-delete-${a.id}`}>Delete</button>
          </div>
          {plan && <ConfirmPlan plan={plan} testid={`appt-resume-confirm-${a.id}`} startLabel="Schedule reminders" onStart={plan.count ? resume : null} onCancel={() => setPlan(null)} />}
        </div>
      )}
    </li>
  );
};

const AddAppt = ({ onDone }) => {
  const blank = { customer_name: "", customer_email: "", start: "", duration_min: 30, location: "", notes: "" };
  const [f, setF] = useState(blank);
  const [err, setErr] = useState("");
  const [plan, setPlan] = useState(null);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const go = async (e) => {
    e.preventDefault(); setErr("");
    try { setPlan((await http.post("/portal/appointments/plan", { start: f.start, customer_email: f.customer_email })).data); } catch (e2) { setErr(errText(e2)); }
  };
  const save = async (remind) => {
    try {
      await http.post("/portal/appointments", { ...f, duration_min: Number(f.duration_min), remind }); setF(blank); setPlan(null); onDone();
      toast(remind ? "Appointment added. Reminders are scheduled." : "Appointment saved without reminders.");
    } catch (e2) { setErr(errText(e2)); setPlan(null); }
  };
  const fields = [["customer_name", "Customer name", "text", true], ["customer_email", "Customer email", "email", false], ["start", "Start (your business time)", "datetime-local", true],
    ["duration_min", "Minutes", "number", true], ["location", "Location", "text", false], ["notes", "Notes", "text", false]];
  return (
    <form onSubmit={go} className="grid grid-cols-1 md:grid-cols-3 gap-x-6 gap-y-4" data-testid="appt-add-form">
      {fields.map(([k, l, t, r]) => (
        <div key={k}><label className="label" htmlFor={`ap-${k}`}>{l}</label>
          <input id={`ap-${k}`} type={t} required={r} min={t === "number" ? 5 : undefined} className="field !text-base" value={f[k]} onChange={set(k)} data-testid={`appt-add-${k}`} /></div>
      ))}
      <div className="md:col-span-3"><button className="btn-accent" data-testid="appt-add-submit">Add appointment</button>{err && <p className="err" data-testid="appt-add-error">{err}</p>}
        {plan && <ConfirmPlan plan={plan} testid="appt-add-confirm" startLabel="Schedule reminders" saveLabel="Save without reminders"
          onStart={plan.count ? () => save(true) : null} onSave={() => save(false)} onCancel={() => setPlan(null)} />}</div>
    </form>
  );
};

const ImportCsv = ({ onDone }) => {
  const ref = useRef(null);
  const [rep, setRep] = useState(null);
  const [err, setErr] = useState("");
  const [pre, setPre] = useState(null);
  const go = async (file) => {
    setErr(""); setRep(null); setPre(null);
    if (!file) return;
    try { const text = await file.text(); const { data } = await http.post("/portal/appointments/import/preview", { csv: text }); setPre({ ...data, text }); }
    catch (e) { setErr(errText(e)); } finally { ref.current.value = ""; }
  };
  const run = async (remind) => {
    try { const { data } = await http.post("/portal/appointments/import", { csv: pre.text, remind }); setRep(data); setPre(null); onDone(); }
    catch (e) { setErr(errText(e)); setPre(null); }
  };
  return (
    <div data-testid="appt-import">
      <p className="text-sm text-ink-2 max-w-2xl">Columns: name, email, start (or date and time), plus optional duration, location and notes. Times are read in your business timezone.</p>
      <input ref={ref} type="file" accept=".csv,text/csv" className="hidden" onChange={(e) => go(e.target.files[0])} data-testid="appt-import-input" />
      <button onClick={() => ref.current.click()} className="btn-line mt-4" data-testid="appt-import-button"><Upload size={15} /> Import a CSV</button>
      {err && <p className="err" data-testid="appt-import-error">{err}</p>}
      {pre && <ConfirmPlan plan={{ message: pre.summary + (pre.first ? ` The first reminder goes out on ${pre.first}.` : ""), steps: [] }} testid="appt-import-confirm"
        startLabel="Schedule reminders" saveLabel="Save without reminders" onStart={pre.ready ? () => run(true) : null} onSave={pre.ready ? () => run(false) : null} onCancel={() => setPre(null)} />}
      {rep && <div className="mt-4 border border-ink p-4" data-testid="appt-import-report"><p className="display text-2xl" data-testid="appt-import-summary">{rep.summary}</p>
        {rep.reasons.length > 0 && <ul className="mt-2 text-sm">{rep.reasons.map((r) => <li key={r.row}>Row {r.row}: {r.reason}</li>)}</ul>}</div>}
    </div>
  );
};

const Settings = ({ s, setS, reload }) => {
  const [busy, setBusy] = useState(false);
  const [offs, setOffs] = useState(s.offsets.map((m) => m / 60));
  const write = async () => {
    setBusy(true);
    try { const { data } = await http.post("/portal/appointments/settings/write"); setS(data); toast("Reminder written in your voice. Review and save any edits."); }
    catch (e) { toast(errText(e)); } finally { setBusy(false); }
  };
  const save = async () => {
    try {
      const { data } = await http.put("/portal/appointments/settings", { offsets: offs.map((h) => Math.round(Number(h) * 60)), subject: s.subject, body: s.body, booking_link: s.booking_link, keyword: s.keyword });
      setS(data); setOffs(data.offsets.map((m) => m / 60)); toast("Reminder settings saved."); reload();
    } catch (e) { toast(errText(e)); }
  };
  return (
    <div data-testid="appt-settings" className="space-y-5">
      <div>
        <p className="label">Send reminders (hours before)</p>
        <div className="flex flex-wrap gap-3 items-center">
          {offs.map((h, i) => (
            <span key={i} className="flex items-center gap-1">
              <input type="number" min="0.1" step="0.5" className="field !w-24 !text-base" value={h} onChange={(e) => setOffs(offs.map((x, j) => (j === i ? e.target.value : x)))} aria-label={`Reminder ${i + 1} hours`} data-testid={`appt-offset-${i}`} />
              {offs.length > 1 && <button onClick={() => setOffs(offs.filter((_, j) => j !== i))} className="text-xs underline" data-testid={`appt-offset-remove-${i}`}>Remove</button>}
            </span>
          ))}
          {offs.length < 3 && <button onClick={() => setOffs([...offs, 1])} className="btn-line !py-1" data-testid="appt-offset-add">Add a reminder</button>}
        </div>
      </div>
      <div><label className="label" htmlFor="appt-booking">Booking link for "Need to reschedule?" (optional, otherwise they email you)</label>
        <input id="appt-booking" className="field !text-base" value={s.booking_link} onChange={(e) => setS({ ...s, booking_link: e.target.value })} placeholder="https://" data-testid="appt-booking-link" /></div>
      <div className="flex flex-wrap gap-3 items-center">
        <button onClick={write} disabled={busy} className="btn-accent" data-testid="appt-write-reminder">{busy ? "Writing…" : "Write my reminder"}</button>
        <p className="font-mono text-xs text-ink-2">Placeholders: {s.placeholders.map((p) => `{${p}}`).join(" ")}</p>
      </div>
      <input className="field !text-base" value={s.subject} onChange={(e) => setS({ ...s, subject: e.target.value })} aria-label="Subject" data-testid="appt-subject" />
      <textarea rows={7} className="field !text-sm" value={s.body} onChange={(e) => setS({ ...s, body: e.target.value })} aria-label="Body" data-testid="appt-body" />
      <p className="text-xs text-ink-2">Every reminder adds a Confirm button and a "Need to reschedule?" link.</p>
      <button onClick={save} className="btn-ink" data-testid="appt-save-settings">Save reminder settings</button>
    </div>
  );
};

function ApptInner() {
  const [params] = useSearchParams();
  const [s, setS] = useState(null);
  const [rows, setRows] = useState(null);
  const [open, setOpen] = useState(params.get("open"));
  const [filter, setFilter] = useState("");
  const [google, setGoogle] = useState(false);
  const [gStatus, setGStatus] = useState("");
  const [booking, setBooking] = useState(false);
  const load = () => { http.get("/portal/appointments/settings").then(({ data }) => setS(data)); http.get("/portal/appointments").then(({ data }) => setRows(data)); };
  useEffect(load, []);
  const ready = !!(s && rows);
  useEffect(() => { if (ready && window.location.hash === "#appt-calendar") document.getElementById("appt-calendar")?.scrollIntoView(); }, [ready]);
  const shown = rows && (filter ? rows.filter(needsEmail) : rows);
  return (
    <div data-testid="appt-page">
      <TrialMeters only={["appointment-reminders"]} testid="appt-trial-meters" />
      {s && rows && <StatusBar rows={rows} s={s} sources={s.connected || google || booking} filter={filter} setFilter={setFilter} reconnect={gStatus === "reconnect"} />}
      <Block n="01" title="Your calendar" testid="appt-calendar">
        <div id="appt-calendar" className="scroll-mt-48" />
        <GuestTip />
        <GoogleConnect onChange={(v, st) => { setGoogle(v); setGStatus(st || ""); if (v) load(); }} />
        {s ? <Feed s={s} reload={load} /> : <p className="kicker">Loading…</p>}
        <BookingTools onChange={setBooking} />
      </Block>
      <Block n="02" title={filter ? "Appointments that need a customer email" : "Upcoming and recent appointments"} testid="appt-list">
        {!rows ? <p className="kicker">Loading…</p> : !shown.length ? <Empty testid="appt-empty">{filter ? "Every upcoming appointment has a customer email." : "No upcoming appointments. Connect your calendar or add one below."}</Empty> : (
          <ul className="border-t border-ink">{shown.map((a) => <Row key={a.id} a={a} reload={load} open={open === a.id} setOpen={setOpen} tz={s?.timezone} />)}</ul>
        )}
      </Block>
      <Block n="03" title="Add an appointment" testid="appt-add"><AddAppt onDone={load} /><div className="mt-10"><ImportCsv onDone={load} /></div></Block>
      <Block n="04" title="Reminder email" testid="appt-reminder">{s ? <Settings s={s} setS={setS} reload={load} /> : <p className="kicker">Loading…</p>}</Block>
    </div>
  );
}

export function PortalAppointments() {
  return <ToolGate slug="appointment-reminders"><ApptInner /></ToolGate>;
}
