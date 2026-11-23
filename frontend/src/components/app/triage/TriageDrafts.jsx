import { useEffect, useState } from "react";
import { http } from "@/lib/api";
import { Empty } from "@/components/app/Ui";
import { when } from "@/lib/triage";
import { people } from "@/lib/compose";

export const TriageDrafts = ({ onOpen, tz }) => {
  const [rows, setRows] = useState(null);
  const load = () => http.get("/portal/triage/compose/drafts").then(({ data }) => setRows(data)).catch(() => setRows([]));
  useEffect(() => { load(); }, []);
  const del = async (id) => { await http.delete(`/portal/triage/compose/drafts/${id}`); load(); };
  if (!rows) return <p className="kicker">Loading…</p>;
  if (!rows.length) return <Empty testid="triage-drafts-empty">No drafts. Click New email to start one.</Empty>;
  return (
    <ul className="border-t border-ink" data-testid="triage-drafts">{rows.map((d) => (
      <li key={d.id} className="border-b border-rule py-3 flex items-center gap-3" data-testid={`triage-draft-${d.id}`}>
        <button onClick={() => onOpen(d.id)} className="flex-1 min-w-0 text-left hover:opacity-80" data-testid={`triage-draft-open-${d.id}`}>
          <span className="block truncate">{d.subject || "(no subject)"}</span>
          <span className="block truncate text-xs text-ink-2">{people(d.recipients.length)} · edited {when(d.updated_at, tz)}</span>
        </button>
        <button onClick={() => del(d.id)} className="border border-ink/50 px-2 py-1 text-xs hover:border-vermilion hover:text-vermilion transition-colors shrink-0" data-testid={`triage-draft-delete-${d.id}`}>Delete</button>
      </li>))}</ul>
  );
};
