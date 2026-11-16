import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Pill, Empty } from "@/components/app/Ui";
import { when, plural, bulk, failText } from "@/lib/triage";
import { Confirm } from "./Confirm";

const undoToast = (ids, label, reload) => toast.custom((t) => (
  <div className="bg-ink text-paper px-4 py-3 flex items-center justify-between gap-4 text-sm w-[340px] max-w-[90vw]" data-testid="triage-undo-toast">
    <span data-testid="triage-undo-text">{label}</span>
    <button className="underline underline-offset-4 font-medium" data-testid="triage-undo"
      onClick={async () => { toast.dismiss(t); try { await bulk(ids, "undo_close"); } catch { toast("Could not undo. Try again."); } reload(); }}>Undo</button>
  </div>), { duration: 10000 });

const RowActions = ({ m, onClose, onReopen, onDelete }) => (
  <div className="flex shrink-0 flex-col sm:flex-row gap-1.5 self-center">
    {m.status === "Done"
      ? <button onClick={() => onReopen([m.id])} className="border border-ink px-2 py-1 text-xs hover:bg-ink hover:text-paper transition-colors" data-testid={`triage-row-reopen-${m.id}`}>Reopen</button>
      : <button onClick={() => onClose([m.id])} className="border border-ink px-2 py-1 text-xs hover:bg-ink hover:text-paper transition-colors" data-testid={`triage-row-close-${m.id}`}>Close</button>}
    <button onClick={() => onDelete([m.id])} className="border border-ink/50 px-2 py-1 text-xs text-ink hover:border-vermilion hover:text-vermilion transition-colors" data-testid={`triage-row-delete-${m.id}`}>Delete</button>
  </div>
);

const Row = ({ m, on, toggle, onOpen, tz, ...acts }) => (
  <li className={`border-b border-rule flex items-start gap-3 py-3 ${on ? "bg-sheet" : ""}`} data-testid={`triage-item-${m.id}`}>
    <input type="checkbox" checked={on} onChange={() => toggle(m.id)} className="mt-1 h-4 w-4 shrink-0 accent-vermilion" aria-label={`Select ${m.subject}`} data-testid={`triage-row-check-${m.id}`} />
    <button onClick={() => onOpen(m)} className="flex-1 grid grid-cols-12 gap-x-3 gap-y-1 text-left hover:opacity-80 min-w-0" data-testid={`triage-row-${m.id}`}>
      <span className="col-span-12 sm:col-span-3 text-sm truncate min-w-0">{m.from_name || m.from_email}</span>
      <span className="col-span-12 sm:col-span-5 min-w-0"><span className="block truncate">{m.subject}</span><span className="block text-xs text-ink-2 truncate">{m.summary}</span></span>
      <span className="col-span-12 sm:col-span-4 flex flex-wrap gap-2 sm:justify-end items-center">
        {m.marker && <Pill status={m.marker} testid={`triage-row-marker-${m.id}`} />}{m.category && <Pill status={m.category} testid={`triage-row-category-${m.id}`} />}{m.priority && <Pill status={m.priority} />}<Pill status={m.status} testid={`triage-row-status-${m.id}`} />
        <span className="font-mono text-[11px] text-ink-2">{when(m.received_at, tz)}</span>
      </span>
    </button>
    <RowActions m={m} {...acts} />
  </li>
);

export const TriageList = ({ rows, onOpen, reload, emptyText, tz }) => {
  const [sel, setSel] = useState(new Set());
  const [del, setDel] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { setSel((s) => new Set([...s].filter((id) => rows.some((r) => r.id === id)))); }, [rows]);
  const toggle = (id) => setSel((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const all = rows.length > 0 && rows.every((r) => sel.has(r.id));
  const run = async (ids, action, after) => {
    setErr("");
    try {
      const res = await bulk(ids, action);
      if (res.failed.length) setErr(failText(res.failed.length));
      setSel(new Set()); after?.(res); reload();
    } catch { setErr(failText(ids.length)); toast(failText(ids.length)); }
  };
  const close = (ids) => run(ids, "close", (r) => r.done.length && undoToast(r.done, `${r.done.length} closed`, reload));
  const reopen = (ids) => run(ids, "reopen", (r) => toast(`${r.done.length} reopened`));
  const remove = () => { const ids = del; setDel(null); run(ids, "delete", (r) => toast(r.message)); };
  if (!rows.length) return <Empty testid="triage-empty">{emptyText}</Empty>;
  return (
    <div data-testid="triage-list-wrap">
      <div className="flex flex-wrap items-center gap-3 py-2 border-t border-ink">
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={all} onChange={() => setSel(all ? new Set() : new Set(rows.map((r) => r.id)))} className="h-4 w-4 accent-vermilion" data-testid="triage-select-all" /> Select all</label>
        {sel.size > 0 && (
          <div className="flex flex-wrap items-center gap-2 bg-ink text-paper px-3 py-1.5" data-testid="triage-selection-bar">
            <span className="text-sm font-medium mr-1" data-testid="triage-selected-count">{sel.size} selected</span>
            <button onClick={() => close([...sel])} className="border border-paper/60 px-2 py-1 text-xs hover:bg-paper hover:text-ink transition-colors" data-testid="triage-bulk-close">Close</button>
            <button onClick={() => setDel([...sel])} className="border border-paper/60 px-2 py-1 text-xs hover:bg-vermilion-bright hover:border-vermilion-bright transition-colors" data-testid="triage-bulk-delete">Delete</button>
            <button onClick={() => setSel(new Set())} className="text-xs underline underline-offset-4 ml-1" data-testid="triage-bulk-clear">Clear</button>
          </div>)}
      </div>
      {err && <p className="err" role="alert" data-testid="triage-list-error">{err}</p>}
      <ul className="border-t border-rule" data-testid="triage-list">{rows.map((m) => (
        <Row key={m.id} m={m} tz={tz} on={sel.has(m.id)} toggle={toggle} onOpen={onOpen} onClose={close} onReopen={reopen} onDelete={setDel} />))}</ul>
      <Confirm open={!!del} testid="triage-delete-confirm" confirmLabel="Move to trash" onConfirm={remove} onCancel={() => setDel(null)}
        text={`Move ${plural(del?.length || 0, "message")} to trash? You can restore them for 30 days.`} note="Deleted messages are kept in Trash for 30 days, then removed for good." />
    </div>
  );
};
