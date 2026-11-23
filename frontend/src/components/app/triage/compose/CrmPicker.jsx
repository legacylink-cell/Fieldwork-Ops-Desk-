import { useEffect, useState } from "react";
import { http, errText } from "@/lib/api";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";

export const CrmPicker = ({ open, onClose, onAdd }) => {
  const [q, setQ] = useState("");
  const [rows, setRows] = useState(null);
  const [sel, setSel] = useState({});
  const [err, setErr] = useState("");
  useEffect(() => {
    if (!open) return undefined;
    const t = setTimeout(() => http.get("/portal/triage/compose/contacts", { params: { q } }).then(({ data }) => setRows(data)).catch((e) => setErr(errText(e))), 250);
    return () => clearTimeout(t);
  }, [q, open]);
  const picked = Object.values(sel);
  const toggle = (c) => setSel((s) => { const n = { ...s }; n[c.id] ? delete n[c.id] : (n[c.id] = c); return n; });
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="rounded-none bg-paper border border-ink max-w-[94vw] sm:max-w-lg" data-testid="compose-crm-dialog">
        <DialogHeader><DialogTitle className="display text-2xl font-medium text-left">Add from CRM</DialogTitle>
          <DialogDescription className="text-left text-ink-2">Your CRM Data Entry contacts, including ones synced to HubSpot or Pipedrive.</DialogDescription></DialogHeader>
        <input className="field !text-sm" placeholder="Search name, email or company" value={q} onChange={(e) => setQ(e.target.value)} data-testid="compose-crm-search" />
        {err && <p className="err">{err}</p>}
        <ul className="max-h-72 overflow-y-auto border-t border-rule" data-testid="compose-crm-list">
          {!rows ? <li className="py-3 kicker">Loading…</li> : !rows.length ? <li className="py-3 text-sm text-ink-2">No contacts with an email address.</li> : rows.map((c) => (
            <li key={c.id} className="border-b border-rule">
              <label className="flex items-center gap-3 py-2 cursor-pointer min-w-0">
                <input type="checkbox" checked={!!sel[c.id]} onChange={() => toggle(c)} className="h-4 w-4 shrink-0 accent-vermilion" data-testid={`compose-crm-check-${c.id}`} />
                <span className="min-w-0 flex-1"><span className="block truncate text-sm">{[c.first_name, c.last_name].filter(Boolean).join(" ") || c.email}</span>
                  <span className="block truncate text-xs text-ink-2">{c.email}{c.company ? ` · ${c.company}` : ""}</span></span>
                {c.synced_to && <span className="font-mono text-[10px] uppercase border border-rule px-1.5 py-0.5 shrink-0">{c.synced_to}</span>}
              </label>
            </li>))}
        </ul>
        <div className="flex justify-end gap-2">
          <button onClick={onClose} className="btn-line" data-testid="compose-crm-cancel">Cancel</button>
          <button onClick={() => { onAdd(picked); setSel({}); onClose(); }} disabled={!picked.length} className="btn-accent" data-testid="compose-crm-add">Add {picked.length || ""}</button>
        </div>
      </DialogContent>
    </Dialog>
  );
};
