import { useState } from "react";
import { toast } from "sonner";
import { http, errText } from "@/lib/api";

export const TempPassword = ({ cid, hasPassword, reload }) => {
  const [pw, setPw] = useState("");
  const [shown, setShown] = useState("");
  const [busy, setBusy] = useState(false);
  const save = async () => {
    if (pw && pw.length < 8) { toast("Use at least 8 characters"); return; }
    setBusy(true);
    try { const { data } = await http.post(`/admin/clients/${cid}/password`, { password: pw }); setShown(data.password); setPw(""); reload(); }
    catch (e) { toast(errText(e)); }
    finally { setBusy(false); }
  };
  return (
    <section className="mt-8 border border-ink bg-sheet p-5 sm:p-6" data-testid="admin-temp-password">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <p className="kicker">Sign-in password</p>
        <p className="font-mono text-xs text-ink-2" data-testid="admin-temp-password-status">{hasPassword ? "Has a password" : "No password yet. Set one so they can sign in."}</p>
      </div>
      <div className="mt-4 flex flex-col sm:flex-row gap-3">
        <input type="text" value={pw} onChange={(e) => setPw(e.target.value)} placeholder="Leave blank to generate one (8+ characters)"
          className="field flex-1" autoComplete="off" data-testid="admin-temp-password-input" />
        <button onClick={save} disabled={busy} className="btn-ink" data-testid="admin-temp-password-submit">{busy ? "Saving…" : "Set temporary password"}</button>
      </div>
      {shown && (
        <div className="mt-4 border border-vermilion p-4" data-testid="admin-temp-password-result">
          <p className="text-sm text-ink-2">Shown once. Share it with the client and ask them to keep it safe.</p>
          <div className="mt-2 flex items-center gap-3">
            <code className="font-mono text-base break-all" data-testid="admin-temp-password-value">{shown}</code>
            <button onClick={() => { navigator.clipboard?.writeText(shown); toast("Copied"); }} className="btn-line !py-1 !px-3 !text-xs" data-testid="admin-temp-password-copy">Copy</button>
            <button onClick={() => setShown("")} className="btn-line !py-1 !px-3 !text-xs" data-testid="admin-temp-password-hide">Hide</button>
          </div>
        </div>
      )}
    </section>
  );
};
