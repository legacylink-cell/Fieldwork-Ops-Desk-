import { useState } from "react";
import { http, errText } from "@/lib/api";
import { people } from "@/lib/compose";
import { Confirm } from "../Confirm";

export const SendBar = ({ pv, save, draftId, onSent }) => {
  const [ask, setAsk] = useState(false);
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [res, setRes] = useState(null);
  const n = pv?.sending || 0;
  const over = pv && n > pv.emails_left;
  const test = async () => {
    setBusy("test"); setMsg(""); setErr("");
    try { const id = await save(); const { data } = await http.post(`/portal/triage/compose/drafts/${id}/test`); setMsg(data.message); }
    catch (e) { setErr(e?.response?.status === 422 ? errText(e) : "Could not send the test. Try again."); } finally { setBusy(""); }
  };
  const poll = async (id) => {
    for (let i = 0; i < 240; i += 1) {
      const { data } = await http.get(`/portal/triage/compose/drafts/${id}/send`);
      setRes(data);
      if (data.state === "finished") return data;
      await new Promise((r) => setTimeout(r, 1000));
    }
    return null;
  };
  const send = async () => {
    setAsk(false); setBusy("send"); setErr(""); setMsg("");
    try { const id = await save(); const { data } = await http.post(`/portal/triage/compose/drafts/${id}/send`, { confirm: true }); setRes(data); const done = await poll(id); if (done) onSent(done); }
    catch (e) { setErr(errText(e, "Could not send. Try again.")); } finally { setBusy(""); }
  };
  if (res && res.state !== "idle") {
    const failed = (res.results || []).filter((r) => r.status === "failed");
    return (
      <div className="border border-ink p-4" data-testid="compose-send-result">
        <p className="display text-2xl" data-testid="compose-send-message">{res.message || `Sending… ${res.done} of ${res.total}`}</p>
        {failed.length > 0 && <ul className="mt-3 text-sm" data-testid="compose-send-failures">{failed.map((f) => <li key={f.email} className="text-vermilion break-all">{f.email}: {f.reason}</li>)}</ul>}
        {res.state === "finished" && <p className="mt-2 text-sm text-ink-2">Each person has their own conversation in your Support inbox, so answers come back there.</p>}
      </div>
    );
  }
  return (
    <div data-testid="compose-send-bar">
      <p className="text-sm font-medium" data-testid="compose-sending-count">Sending to {people(n)}</p>
      {pv && <p className="text-xs text-ink-2 mt-0.5" data-testid="compose-emails-left">{pv.emails_left} emails left this month. Each person counts as one. Tests don't count.</p>}
      {over && <p className="err" role="alert" data-testid="compose-over-limit">You have {pv.emails_left} email{pv.emails_left === 1 ? "" : "s"} left this month. Remove some recipients or upgrade.</p>}
      {err && <p className="err" role="alert" data-testid="compose-send-error">{err}</p>}
      {msg && <p className="mt-2 text-sm" role="status" data-testid="compose-test-message">{msg}</p>}
      {pv?.client_email && !msg && <p className="mt-2 text-xs text-ink-2 break-all" data-testid="compose-test-target">Tests go only to you, at {pv.client_email}.</p>}
      <div className="mt-3 flex flex-wrap gap-3">
        <button onClick={() => setAsk(true)} disabled={!!busy || !n || over || !draftId} className="btn-accent" data-testid="compose-send">{busy === "send" ? "Sending…" : "Send"}</button>
        <button onClick={test} disabled={!!busy} className="btn-line" data-testid="compose-test">{busy === "test" ? "Sending test…" : "Send me a test"}</button>
      </div>
      <Confirm open={ask} testid="compose-send-confirm" confirmLabel="Send" onConfirm={send} onCancel={() => setAsk(false)}
        text={`Send this email to ${people(n)}?`} note="Each person gets their own copy addressed to them. You get one copy." />
    </div>
  );
};
