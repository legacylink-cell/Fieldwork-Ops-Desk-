import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Upload, RefreshCw } from "lucide-react";
import { http, errText } from "@/lib/api";
import { Block, Pill, Empty, statusLabel } from "@/components/app/Ui";
import { ToolGate } from "@/components/app/ToolGate";
import { TrialMeters } from "@/components/app/Trial";

const NOT_FEED = "That link isn't a calendar feed. Use your calendar's private iCal address.";

const Help = () => (
  <div className="mt-4 border border-ink p-4 text-sm space-y-2 max-w-2xl" data-testid="appt-feed-help">
    <p className="kicker">Where to find your private calendar link</p>
    <p><b>Google Calendar:</b> Settings, pick your calendar under "Settings for my calendars", then "Integrate calendar" and copy "Secret address in iCal format".</p>
    <p><b>Outlook:</b> Settings, Calendar, Shared calendars, "Publish a calendar", choose the calendar and "Can view all details", then copy the ICS link.</p>
    <p><b>Apple iCloud:</b> In Calendar, share the calendar as a Public Calendar and copy the webcal:// link.</p>
  </div>
);

const Feed = ({ s, reload }) => {
  const [url, setUrl] = useState("");
  const [kw, setKw] = useState(s.keyword || "");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [help, setHelp] = useState(false);
  const connect = async (e) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try { const { data } = await http.post("/portal/appointments/feed", { url, keyword: kw }); toast(data.message); setUrl(""); reload(); }
    catch (e2) { const m = errText(e2); setErr(m); if (m === NOT_FEED) setHelp(true); } finally { setBusy(false); }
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
      <button onClick={() => setHelp(!help)} className="mt-3 text-sm underline underline-offset-4" data-testid="appt-feed-help-toggle">Where do I find this link?</button>
      {help && <Help />}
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

const Row = ({ a, reload, open, setOpen }) => {
  const cancel = async () => { try { await http.post(`/portal/appointments/${a.id}/cancel`); reload(); } catch (e) { toast(errText(e)); } };
  const del = async () => { await http.delete(`/portal/appointments/${a.id}`); reload(); };
  return (
    <li className="border-b border-rule" data-testid={`appt-row-${a.id}`}>
      <button onClick={() => setOpen(open ? null : a.id)} className="w-full py-3 grid grid-cols-12 gap-3 items-center text-left hover:bg-sheet">
        <span className="col-span-12 sm:col-span-4 font-mono text-xs" data-testid={`appt-row-time-${a.id}`}>{a.start_local}</span>
        <span className="col-span-7 sm:col-span-4" data-testid={`appt-row-name-${a.id}`}>{a.customer_name}{a.title && a.title !== a.customer_name ? <span className="text-ink-2 text-sm"> · {a.title}</span> : ""}</span>
        <span className="col-span-5 sm:col-span-4 text-right"><Pill status={a.status} testid={`appt-row-status-${a.id}`} /></span>
      </button>
      <div className="pb-3 -mt-1">{a.customer_email ? <span className="text-sm text-ink-2" data-testid={`appt-row-email-${a.id}`}>{a.customer_email}</span> : a.status !== "Cancelled" && <AddEmail a={a} reload={reload} />}</div>
      {open && (
        <div className="pb-5" data-testid={`appt-detail-${a.id}`}>
          <p className="text-sm text-ink-2">{a.duration_min} min{a.location ? ` · ${a.location}` : ""}{a.notes ? ` · ${a.notes}` : ""} · from {a.source === "feed" ? "your calendar" : a.source === "csv" ? "CSV import" : "added by hand"}</p>
          <ol className="mt-3 flex flex-wrap gap-2" data-testid={`appt-history-${a.id}`}>
            {a.reminders.length ? a.reminders.map((r) => (
              <li key={r.offset} className="border border-rule px-2 py-1 font-mono text-xs" title={r.error || ""}>{hrs(r.offset)} before: {r.status}{r.sent_at ? ` ${new Date(r.sent_at).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}` : r.due_at ? ` ${new Date(r.due_at).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}` : ""}{r.error && r.status !== "Sent" ? ` (${statusLabel(r.error)})` : ""}</li>
            )) : <li className="font-mono text-xs text-ink-2">No reminders scheduled</li>}
          </ol>
          <div className="mt-4 flex gap-3">
            {a.status !== "Cancelled" && <button onClick={cancel} className="btn-line !py-2" data-testid={`appt-cancel-${a.id}`}>Cancel appointment</button>}
            <button onClick={del} className="text-sm underline underline-offset-4 text-vermilion" data-testid={`appt-delete-${a.id}`}>Delete</button>
          </div>
        </div>
      )}
    </li>
  );
};

const AddAppt = ({ onDone }) => {
  const blank = { customer_name: "", customer_email: "", start: "", duration_min: 30, location: "", notes: "" };
  const [f, setF] = useState(blank);
  const [err, setErr] = useState("");
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const go = async (e) => {
    e.preventDefault(); setErr("");
    try { await http.post("/portal/appointments", { ...f, duration_min: Number(f.duration_min) }); setF(blank); onDone(); toast("Appointment added. Reminders are scheduled."); }
    catch (e2) { setErr(errText(e2)); }
  };
  const fields = [["customer_name", "Customer name", "text", true], ["customer_email", "Customer email", "email", false], ["start", "Start (your business time)", "datetime-local", true],
    ["duration_min", "Minutes", "number", true], ["location", "Location", "text", false], ["notes", "Notes", "text", false]];
  return (
    <form onSubmit={go} className="grid grid-cols-1 md:grid-cols-3 gap-x-6 gap-y-4" data-testid="appt-add-form">
      {fields.map(([k, l, t, r]) => (
        <div key={k}><label className="label" htmlFor={`ap-${k}`}>{l}</label>
          <input id={`ap-${k}`} type={t} required={r} min={t === "number" ? 5 : undefined} className="field !text-base" value={f[k]} onChange={set(k)} data-testid={`appt-add-${k}`} /></div>
      ))}
      <div className="md:col-span-3"><button className="btn-accent" data-testid="appt-add-submit">Add appointment</button>{err && <p className="err" data-testid="appt-add-error">{err}</p>}</div>
    </form>
  );
};

const ImportCsv = ({ onDone }) => {
  const ref = useRef(null);
  const [rep, setRep] = useState(null);
  const [err, setErr] = useState("");
  const go = async (file) => {
    setErr(""); setRep(null);
    if (!file) return;
    try { const { data } = await http.post("/portal/appointments/import", { csv: await file.text() }); setRep(data); onDone(); }
    catch (e) { setErr(errText(e)); } finally { ref.current.value = ""; }
  };
  return (
    <div data-testid="appt-import">
      <p className="text-sm text-ink-2 max-w-2xl">Columns: name, email, start (or date and time), plus optional duration, location and notes. Times are read in your business timezone.</p>
      <input ref={ref} type="file" accept=".csv,text/csv" className="hidden" onChange={(e) => go(e.target.files[0])} data-testid="appt-import-input" />
      <button onClick={() => ref.current.click()} className="btn-line mt-4" data-testid="appt-import-button"><Upload size={15} /> Import a CSV</button>
      {err && <p className="err" data-testid="appt-import-error">{err}</p>}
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
  const load = () => { http.get("/portal/appointments/settings").then(({ data }) => setS(data)); http.get("/portal/appointments").then(({ data }) => setRows(data)); };
  useEffect(load, []);
  return (
    <div data-testid="appt-page">
      <TrialMeters only={["appointment-reminders"]} testid="appt-trial-meters" />
      <Block n="01" title="Your calendar" testid="appt-calendar">{s ? <Feed s={s} reload={load} /> : <p className="kicker">Loading…</p>}</Block>
      <Block n="02" title="Upcoming appointments" testid="appt-list">
        {!rows ? <p className="kicker">Loading…</p> : !rows.length ? <Empty testid="appt-empty">No upcoming appointments. Connect your calendar or add one below.</Empty> : (
          <ul className="border-t border-ink">{rows.map((a) => <Row key={a.id} a={a} reload={load} open={open === a.id} setOpen={setOpen} />)}</ul>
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
