import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Copy, RefreshCw } from "lucide-react";
import { http, errText } from "@/lib/api";
import { ConfirmPlan } from "@/components/app/ChaserSafety";

const fmt = (iso, tz, opts) => new Date(iso).toLocaleString("en-US", { timeZone: tz || undefined, ...opts });
const dayTime = (iso, tz) => fmt(iso, tz, { weekday: "short", hour: "numeric", minute: "2-digit" }).replace("AM", "a.m.").replace("PM", "p.m.");
const upcoming = (rows) => rows.filter((a) => a.status !== "Cancelled" && new Date(a.start) > new Date());

export const needsEmail = (a) => !a.customer_email && a.status !== "Cancelled" && new Date(a.start) > new Date();

// One line per row: when its reminders go out, or why none will.
export const planText = (a, tz) => {
  if (a.status === "Cancelled") return "Canceled, so no reminders";
  if (new Date(a.start) <= new Date()) return "";
  if (!a.customer_email) return "No reminder: needs a customer email";
  if (a.pause_reason) return `No reminder: ${a.pause_reason.toLowerCase()}`;
  const due = a.reminders.filter((r) => r.status === "Scheduled" && r.due_at).sort((x, y) => new Date(x.due_at) - new Date(y.due_at));
  if (due.length) return "Reminder " + due.map((r) => dayTime(r.due_at, tz)).join(", then ");
  if (a.reminders.some((r) => r.status === "Sent")) return "All reminders sent";
  return "No reminder: the reminder times had already passed";
};

export const StatusBar = ({ rows, s, sources, filter, setFilter }) => {
  const up = upcoming(rows);
  const next = up.flatMap((a) => a.reminders.filter((r) => r.status === "Scheduled" && r.due_at && !a.pause_reason)).sort((x, y) => new Date(x.due_at) - new Date(y.due_at))[0];
  const needs = up.filter(needsEmail).length;
  useEffect(() => { if (!needs && filter) setFilter(""); }, [needs, filter, setFilter]);
  let line;
  if (!sources && !up.length) line = <>No calendar connected. <a href="#appt-calendar" className="underline underline-offset-4">Connect your calendar</a> or add an appointment below.</>;
  else if (next) line = `Reminders on: ${up.length} upcoming, next one ${dayTime(next.due_at, s.timezone)}`;
  else line = `Reminders off: no reminder is scheduled for your ${up.length} upcoming appointment${up.length === 1 ? "" : "s"}.`;
  return (
    <div className={`mb-8 border p-4 sm:p-5 flex flex-wrap items-center gap-x-6 gap-y-2 ${next ? "border-ink bg-sheet" : "border-vermilion"}`} data-testid="appt-status-bar">
      <p className="display text-xl sm:text-2xl" data-testid="appt-status-line">{line}</p>
      {needs > 0 && (
        <button onClick={() => setFilter(filter ? "" : "needs-email")} className="font-mono text-xs uppercase tracking-[0.14em] underline underline-offset-4 text-vermilion" data-testid="appt-status-needs-email">
          {filter ? "Show all appointments" : `${needs} need${needs === 1 ? "s" : ""} a customer email`}
        </button>
      )}
    </div>
  );
};

export const GuestTip = () => (
  <p className="mb-4 text-sm text-ink-2 border-l-2 border-vermilion pl-3 max-w-2xl" data-testid="appt-guest-tip">
    Add your customer as a guest on the calendar event (or put their email in the description) and reminders go out on their own.
  </p>
);

export const LinkHelp = () => (
  <div className="mt-4 border border-ink p-4 text-sm space-y-2 max-w-2xl" data-testid="appt-feed-help">
    <p className="kicker">Where to find your private calendar link</p>
    <p><b>Google Calendar:</b> Settings, pick your calendar under "Settings for my calendars", then "Integrate calendar" and copy "Secret address in iCal format". It ends in basic.ics.</p>
    <p><b>Not the public or embed link:</b> "Public address in iCal format", "Public URL to this calendar" and "Embed code" don't work. They show a web page or only free and busy times, not your appointments.</p>
    <p data-testid="appt-feed-help-workspace"><b>Google Workspace (work or school account):</b> if you don't see "Secret address in iCal format", your admin has turned it off. The admin can turn it on at admin.google.com: Apps, Google Workspace, Calendar, Sharing settings, External sharing options for primary calendars, then choose "Share all information, but outsiders cannot change calendars" and save. It can take a few minutes, then the secret address appears.</p>
    <p><b>Outlook:</b> Settings, Calendar, Shared calendars, "Publish a calendar", choose the calendar and "Can view all details", then copy the ICS link.</p>
    <p><b>Apple iCloud:</b> In Calendar, share the calendar as a Public Calendar and copy the webcal:// link.</p>
  </div>
);

const CopyRow = ({ label, value, testid }) => (
  <div className="mt-2">
    <p className="label">{label}</p>
    <div className="flex gap-2 items-center">
      <code className="flex-1 min-w-0 break-all border border-rule px-2 py-1.5 text-xs bg-white" data-testid={testid}>{value}</code>
      <button type="button" onClick={() => navigator.clipboard?.writeText(value).then(() => toast("Copied."))} className="btn-line !py-1.5 !px-2" aria-label={`Copy ${label}`} data-testid={`${testid}-copy`}><Copy size={14} /></button>
    </div>
  </div>
);

const STEPS = {
  calcom: "In Cal.com go to Settings, Developer, Webhooks, then New. Paste the subscriber URL, turn on Booking Created, Booking Rescheduled and Booking Cancelled, paste the secret, and save.",
  calendly: "Calendly sets up webhooks through its API: in Calendly open Integrations, API and webhooks, create a personal access token, then create a webhook subscription with this URL, the events invitee.created and invitee.canceled, and this signing key. If that's more than you want to do, reply to any Fieldwork email and we'll set it up with you.",
};

const Provider = ({ id, name, c, reload }) => {
  const [ask, setAsk] = useState(false);
  const on = async () => { try { await http.post(`/portal/appointments/bookings/${id}`, { confirm: true }); setAsk(false); toast(`${name} is ready. Add the webhook in ${name}.`); reload(); } catch (e) { toast(errText(e)); } };
  const off = async () => { await http.delete(`/portal/appointments/bookings/${id}`); reload(); };
  return (
    <div className="border border-rule p-4" data-testid={`appt-booking-${id}`}>
      <div className="flex flex-wrap justify-between gap-2 items-center">
        <p className="font-semibold">{name}</p>
        {c.connected ? <button onClick={off} className="text-sm underline underline-offset-4 text-vermilion" data-testid={`appt-booking-${id}-disconnect`}>Disconnect</button>
          : <button onClick={() => setAsk(true)} className="btn-line !py-1.5" data-testid={`appt-booking-${id}-connect`}>Connect {name}</button>}
      </div>
      {id === "calendly" && <p className="mt-2 text-sm text-ink-2" data-testid="appt-booking-calendly-plan">Calendly only offers webhooks on its paid plans. On the free plan, connect the calendar Calendly books into (Google, Outlook or iCloud) above, and your Calendly bookings come in through it.</p>}
      {ask && <ConfirmPlan plan={{ message: `Reminders will go out automatically for new ${name} bookings, at the times set under Reminder email. You won't be asked for each booking. Reschedules move the reminders and cancellations stop them.`, steps: [] }}
        testid={`appt-booking-${id}-confirm`} startLabel={`Connect ${name}`} onStart={on} onCancel={() => setAsk(false)} />}
      {c.connected && (
        <div data-testid={`appt-booking-${id}-details`}>
          <CopyRow label={id === "calcom" ? "Subscriber URL" : "Webhook URL"} value={c.url} testid={`appt-booking-${id}-url`} />
          <CopyRow label={id === "calcom" ? "Secret" : "Signing key"} value={c.secret} testid={`appt-booking-${id}-secret`} />
          <p className="mt-3 text-sm">{STEPS[id]}</p>
          <p className="mt-2 font-mono text-xs text-ink-2" data-testid={`appt-booking-${id}-last`}>{c.last_event_at ? `Last booking event ${fmt(c.last_event_at, undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}, ${c.events} so far` : "No booking events received yet."}</p>
        </div>
      )}
    </div>
  );
};

export const BookingTools = ({ onChange }) => {
  const [b, setB] = useState(null);
  const load = () => http.get("/portal/appointments/bookings").then(({ data }) => { setB(data); onChange?.(data.calcom.connected || data.calendly.connected); });
  useEffect(() => { load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  if (!b) return null;
  return (
    <div className="mt-10" data-testid="appt-bookings">
      <p className="kicker">Booking tools</p>
      <p className="mt-2 text-sm text-ink-2 max-w-2xl">If customers book through Cal.com or Calendly, connect it so new bookings become appointments with reminders right away. A booking that also shows up in your calendar is only counted once.</p>
      <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-4">
        <Provider id="calcom" name="Cal.com" c={b.calcom} reload={load} />
        <Provider id="calendly" name="Calendly" c={b.calendly} reload={load} />
      </div>
    </div>
  );
};

const GOOGLE_MSG = { connected: "Google Calendar connected.", cancelled: "Google sign-in was canceled.", expired: "That sign-in took too long. Try again.",
  noscope: "Google didn't grant calendar access. Try again and allow \"See your calendars\".", error: "Google sign-in didn't finish. Try again." };

export const GoogleConnect = ({ onChange }) => {
  const [g, setG] = useState(null);
  const [ask, setAsk] = useState(false);
  const [sel, setSel] = useState([]);
  const [params, setParams] = useSearchParams();
  const load = () => http.get("/portal/appointments/google").then(({ data }) => { setG(data); setSel(data.selected); onChange?.(data.connected); });
  useEffect(() => {
    load();
    const r = params.get("google");
    if (r) { toast(GOOGLE_MSG[r] || GOOGLE_MSG.error); params.delete("google"); setParams(params, { replace: true }); }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  if (!g?.available) return null;
  const start = async () => { try { window.location.assign((await http.post("/portal/appointments/google/start", { confirm: true })).data.url); } catch (e) { toast(errText(e)); } };
  const save = async () => { try { const { data } = await http.put("/portal/appointments/google/calendars", { ids: sel }); setG(data); toast(data.message || "Saved."); } catch (e) { toast(errText(e)); } };
  const sync = async () => { try { const { data } = await http.post("/portal/appointments/google/sync"); setG(data); toast(data.message || "Synced."); } catch (e) { toast(errText(e)); } };
  const off = async () => { const { data } = await http.delete("/portal/appointments/google"); setG(data); onChange?.(false); toast("Google Calendar disconnected. Your saved access was deleted."); };
  return (
    <div className="mb-8 border border-ink p-4 sm:p-5" data-testid="appt-google">
      {!g.connected ? (
        <>
          <p className="font-semibold">Sign in with Google instead of pasting a link</p>
          <p className="mt-1 text-sm text-ink-2">Read-only access: we can see your events and never change them. Works for Google Workspace accounts too.</p>
          <button onClick={() => setAsk(true)} className="btn-accent mt-3" data-testid="appt-google-connect">Connect Google Calendar</button>
          {ask && <ConfirmPlan plan={{ message: "Reminders will go out automatically for new events in the calendars you pick, at the times set under Reminder email. You won't be asked for each event.", steps: [] }}
            testid="appt-google-confirm" startLabel="Continue to Google" onStart={start} onCancel={() => setAsk(false)} />}
        </>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-3">
            <p className={g.status === "error" ? "err" : "display text-xl"} data-testid="appt-google-status">{g.message || "Google Calendar connected"}</p>
            <span className="font-mono text-xs text-ink-2" data-testid="appt-google-email">{g.email}</span>
            <button onClick={sync} className="btn-line !py-1.5" data-testid="appt-google-sync"><RefreshCw size={14} /> Sync now</button>
            <button onClick={off} className="text-sm underline underline-offset-4 text-vermilion" data-testid="appt-google-disconnect">Disconnect</button>
          </div>
          <p className="label mt-4">Calendars to read</p>
          <ul className="space-y-1" data-testid="appt-google-calendars">
            {g.calendars.map((c) => (
              <li key={c.id}><label className="flex gap-2 items-center text-sm break-all">
                <input type="checkbox" checked={sel.includes(c.id)} onChange={(e) => setSel(e.target.checked ? [...sel, c.id] : sel.filter((x) => x !== c.id))} data-testid={`appt-google-cal-${c.id}`} />
                {c.summary}{c.primary ? " (main)" : ""}</label></li>
            ))}
          </ul>
          <button onClick={save} className="btn-ink mt-3 !py-2" data-testid="appt-google-save">Save calendars</button>
        </>
      )}
    </div>
  );
};
