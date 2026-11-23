import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { http, errText } from "@/lib/api";

export default function Unsubscribe() {
  const { token } = useParams();
  const [state, setState] = useState({ loading: true });
  useEffect(() => {
    http.post(`/unsubscribe/${encodeURIComponent(token)}`)
      .then(({ data }) => setState({ ok: true, ...data }))
      .catch((e) => setState({ ok: false, error: errText(e, "We couldn't process that link. Try again in a minute.") }));
  }, [token]);
  return (
    <main className="min-h-screen bg-paper text-ink flex items-center">
    <section className="wrap py-24 sm:py-32" data-testid="unsubscribe-page">
      <p className="kicker"><span className="text-vermilion">Email preferences</span></p>
      {state.loading ? <p className="display text-4xl mt-4">One moment…</p> : state.ok ? (
        <>
          <h1 className="display text-4xl sm:text-5xl lg:text-6xl mt-4 font-medium" data-testid="unsubscribe-message">{state.message}</h1>
          <p className="mt-6 text-ink-2 max-w-lg" data-testid="unsubscribe-detail">{state.preview ? "This was a test email, so nothing changed." : state.detail || `You won't get any more follow-up emails${state.business ? ` from ${state.business}` : ""}.`}</p>
        </>
      ) : <h1 className="display text-4xl mt-4" data-testid="unsubscribe-error">{state.error}</h1>}
    </section>
    </main>
  );
}
