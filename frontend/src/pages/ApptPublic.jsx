import { useEffect, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { http } from "@/lib/api";

export default function ApptPublic() {
  const { token, action } = useParams();
  const [info, setInfo] = useState(null);
  const [err, setErr] = useState("");
  const ran = useRef(false);
  useEffect(() => {
    const m = document.querySelector('meta[name="robots"]') ? null : document.createElement("meta");
    if (m) { m.name = "robots"; m.content = "noindex, nofollow"; document.head.appendChild(m); }
    if (!ran.current) {
      ran.current = true;
      const go = action === "reschedule" ? http.post(`/public/appointments/${token}/reschedule`) : action === "confirm" ? http.post(`/public/appointments/${token}/confirm`) : http.get(`/public/appointments/${token}`);
      go.then(({ data }) => {
        setInfo(data);
        if (data.redirect) setTimeout(() => { window.location.href = data.redirect; }, 1500);
      }).catch(() => setErr("We couldn't find this appointment."));
    }
    return () => m?.remove();
  }, [token, action]);
  const b = info?.business;
  return (
    <main className="relative min-h-screen bg-[#F4F2EE] grid place-items-center p-4 font-sans text-neutral-900" data-testid="appt-public-page">
      <article className="w-full max-w-lg bg-white p-6 sm:p-8 border-t-4" style={{ borderColor: b?.color || "#141312" }}>
        {err ? <p data-testid="appt-public-error">{err}</p> : !info ? <p>One moment…</p> : (
          <>
            <div className="flex items-center gap-4">
              {b.logo_url && <img src={b.logo_url} alt="" className="max-h-14 max-w-[160px] object-contain" />}
              <p className="text-2xl font-serif" data-testid="appt-public-business">{b.name}</p>
            </div>
            <h1 className="mt-6 text-3xl font-serif" data-testid="appt-public-when">{info.date}</h1>
            <p className="mt-1 text-neutral-600" data-testid="appt-public-time">{info.time}{info.location ? `, ${info.location}` : ""}</p>
            {info.message && <p className="mt-6 p-4 bg-neutral-50 border-l-4" style={{ borderColor: b.color }} data-testid="appt-public-message">{info.message}</p>}
            {info.redirect && <a href={info.redirect} className="mt-6 inline-block px-6 py-3 text-white font-semibold" style={{ background: b.color }} data-testid="appt-public-reschedule-link">Choose a new time</a>}
            {!info.message && <p className="mt-6 text-sm" data-testid="appt-public-status">Status: {info.status}</p>}
          </>
        )}
      </article>
      <p className="absolute bottom-4 left-0 right-0 text-center text-xs text-neutral-500">Sent with Fieldwork</p>
    </main>
  );
}
