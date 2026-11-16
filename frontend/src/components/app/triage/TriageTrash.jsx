import { useEffect, useState } from "react";
import { toast } from "sonner";
import { http, errText } from "@/lib/api";
import { Empty, Pill } from "@/components/app/Ui";
import { day } from "@/lib/triage";

export const TriageTrash = () => {
  const [rows, setRows] = useState(null);
  const [err, setErr] = useState("");
  const load = () => http.get("/portal/triage/trash").then(({ data }) => setRows(data)).catch(() => setRows([]));
  useEffect(() => { load(); }, []);
  const restore = async (id) => {
    setErr("");
    try { const { data } = await http.post("/portal/triage/trash/restore", { ids: [id] }); toast(data.message); load(); }
    catch (e) { setErr(errText(e, "Could not restore the message. Try again.")); }
  };
  if (!rows) return <p className="kicker">Loading…</p>;
  return (
    <div data-testid="triage-trash">
      <p className="text-sm text-ink-2 mb-4">Deleted messages stay here for 30 days, then they are removed for good. Restore puts a message back with the status it had.</p>
      {err && <p className="err" role="alert" data-testid="triage-trash-error">{err}</p>}
      {!rows.length ? <Empty testid="triage-trash-empty">Trash is empty.</Empty> : (
        <ul className="border-t border-ink" data-testid="triage-trash-list">{rows.map((r) => (
          <li key={r.id} className="border-b border-rule py-3 flex items-center gap-3" data-testid={`triage-trash-row-${r.id}`}>
            <div className="flex-1 min-w-0">
              <p className="truncate">{r.subject}</p>
              <p className="text-xs text-ink-2 truncate">{r.from_name || r.from_email} · <span data-testid={`triage-trash-date-${r.id}`}>Deleted {day(r.deleted_at)}</span></p>
            </div>
            <Pill status={r.status} />
            <button onClick={() => restore(r.id)} className="border border-ink px-2 py-1 text-xs hover:bg-ink hover:text-paper transition-colors shrink-0" data-testid={`triage-trash-restore-${r.id}`}>Restore</button>
          </li>))}</ul>)}
    </div>
  );
};
