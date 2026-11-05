import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { http, errText } from "@/lib/api";

const GONE = "This link is no longer valid. If you still get reminders, reply to one and the business will see it.";

// Public page linked from every payment reminder: one click stops reminders to this email address.
export default function StopReminders() {
  const { token } = useParams();
  const [biz, setBiz] = useState("");
  const [state, setState] = useState({ status: "idle", msg: "" });
  useEffect(() => {
    http.get(`/public/invoices/${token}`).then(({ data }) => setBiz(data.business?.name || ""))
      .catch((e) => e.response?.status === 404 && setState({ status: "gone", msg: GONE }));
  }, [token]);
  const go = async () => {
    setState({ status: "busy", msg: "" });
    try { const { data } = await http.post(`/public/invoices/${token}/unsubscribe`); setState({ status: "done", msg: data.message }); }
    catch (e) { setState({ status: "error", msg: e.response?.status === 404 ? GONE : errText(e) }); }
  };
  return (
    <main className="wrap py-24 max-w-xl" data-testid="stop-reminders-page">
      <h1 className="display text-4xl sm:text-5xl">Stop payment reminders</h1>
      {state.status === "done" && <p className="mt-6 text-lg" data-testid="stop-reminders-done">{state.msg}</p>}
      {state.status === "gone" && <p className="mt-6 text-lg" data-testid="stop-reminders-error">{state.msg}</p>}
      {!["done", "gone"].includes(state.status) && (
        <>
          <p className="mt-6 text-ink-2" data-testid="stop-reminders-intro">
            Click below and you won't get any more automatic payment reminders{biz ? ` from ${biz}` : ""} at this email address. {biz || "The business"} can still contact you directly.
          </p>
          <button onClick={go} disabled={state.status === "busy"} className="btn-ink mt-8" data-testid="stop-reminders-button">{state.status === "busy" ? "Stopping…" : "Stop reminders"}</button>
          {state.status === "error" && <p className="err" data-testid="stop-reminders-error">{state.msg}</p>}
        </>
      )}
    </main>
  );
}
