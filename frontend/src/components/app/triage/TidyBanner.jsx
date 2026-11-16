import { useEffect, useState } from "react";
import { toast } from "sonner";
import { http } from "@/lib/api";
import { plural } from "@/lib/triage";

export const TidyBanner = ({ onDone }) => {
  const [n, setN] = useState(0);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => { http.get("/portal/triage/tidy").then(({ data }) => setN(data.count)).catch(() => {}); }, []);
  if (!n) return null;
  const go = async () => {
    setBusy(true); setErr("");
    try { const { data } = await http.post("/portal/triage/tidy"); setN(0); toast(data.message); onDone(); }
    catch { setErr("Could not tidy up. Try again."); } finally { setBusy(false); }
  };
  return (
    <div className="mb-5 border border-ink bg-sheet p-4 flex flex-wrap items-center gap-3 justify-between" data-testid="triage-tidy">
      <p className="text-sm max-w-xl">We found {plural(n, "automated message")} in your inbox, like reports, newsletters and notifications. They don't need a reply.</p>
      <button onClick={go} disabled={busy} className="btn-ink !py-2 !text-sm" data-testid="triage-tidy-button">{busy ? "Tidying…" : `Tidy up: close ${n} automated message${n === 1 ? "" : "s"}`}</button>
      {err && <p className="err w-full" role="alert">{err}</p>}
    </div>
  );
};
