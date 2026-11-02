import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Trash2 } from "lucide-react";
import { http, errText } from "@/lib/api";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const when = (iso) => (iso ? new Date(iso).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" }) : "");

export const Confirm = ({ open, onClose, title, children, typed, confirmLabel = "Delete", onConfirm, testid, danger = true, disabled = false }) => {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (!open) setText(""); }, [open]);
  const exact = typed && !typed.includes("@");
  const ok = !typed || (exact ? text.trim() === typed : text.trim().toLowerCase() === typed.toLowerCase());
  const go = async () => { setBusy(true); try { await onConfirm(); } finally { setBusy(false); } };
  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="w-[calc(100vw-1.5rem)] max-w-lg max-h-[90vh] overflow-y-auto overflow-x-hidden" data-testid={testid}>
        <DialogHeader><DialogTitle>{title}</DialogTitle><DialogDescription className="sr-only">{title}</DialogDescription></DialogHeader>
        <div className="text-sm space-y-3">{children}</div>
        {typed && (
          <label className="block mt-2"><span className="label">Type <strong className="break-all">{typed}</strong> to confirm</span>
            <input value={text} onChange={(e) => setText(e.target.value)} className="field !text-base w-full" autoComplete="off" data-testid={`${testid}-typed`} /></label>
        )}
        <div className="mt-4 flex flex-wrap justify-end gap-2">
          <button onClick={onClose} className="btn-line !py-2" data-testid={`${testid}-cancel`}>Cancel</button>
          <button onClick={go} disabled={!ok || busy || disabled} className={`${danger ? "btn-accent" : "btn-ink"} !py-2`} data-testid={`${testid}-confirm`}>{busy ? "Working…" : confirmLabel}</button>
        </div>
      </DialogContent>
    </Dialog>
  );
};

const Groups = ({ groups, testid }) => (
  <ul className="border-t border-rule font-mono text-xs" data-testid={testid}>
    {groups.map((g) => <li key={g.label} className="flex justify-between gap-3 border-b border-rule py-1.5"><span>{g.label}</span><span>{g.count}</span></li>)}
  </ul>
);

export const DeleteClient = ({ cid, onDone, compact = false }) => {
  const [open, setOpen] = useState(false);
  const [p, setP] = useState(null);
  const [lead, setLead] = useState(true);
  const [perm, setPerm] = useState(false);
  const [step, setStep] = useState(1);
  const [cancelOpen, setCancelOpen] = useState(false);
  const load = useCallback((al) => http.get(`/admin/clients/${cid}/delete-preview?also_lead=${al}`).then((r) => setP(r.data)).catch((e) => { toast.error(errText(e)); setOpen(false); }), [cid]);
  useEffect(() => { if (open) load(lead); }, [open, lead, load]);
  const close = () => { setOpen(false); setStep(1); setPerm(false); };
  const run = async (permanent_confirm = "") => {
    try {
      const { data } = await http.post(`/admin/clients/${cid}/delete`, { confirm: p.email, also_lead: lead, permanent: perm, permanent_confirm });
      toast(data.message); close(); onDone?.();
    } catch (e) { toast.error(errText(e)); }
  };
  const cancelSubs = async () => {
    try { await http.post(`/admin/clients/${cid}/billing/cancel`); toast("Subscriptions canceled in Stripe."); setCancelOpen(false); load(lead); }
    catch (e) { toast.error(errText(e)); }
  };
  return (
    <>
      <button onClick={() => setOpen(true)} className={compact ? "btn-line !py-1.5 !px-2 inline-flex items-center gap-1 !text-xs" : "btn-line inline-flex items-center gap-2"} data-testid={`delete-client-${cid}`}>
        <Trash2 size={14} />Delete client</button>
      <Confirm open={open && step === 1} onClose={close} title={p ? `Delete ${p.company || p.email}?` : "Loading…"} typed={p && !p.blocked ? p.email : null}
        confirmLabel={perm ? "Continue" : "Move to trash"} testid="delete-client-dialog" disabled={!p || p.blocked}
        onConfirm={async () => { if (!p || p.blocked) return; if (perm) setStep(2); else await run(); }}>
        {!p ? <p>Loading…</p> : (
          <>
            {p.blocked ? (
              <div className="border border-vermilion p-3" data-testid="delete-client-blocked">
                <p className="text-vermilion font-semibold">{p.block_reason}</p>
                <p className="mt-1 text-xs">Paid tools: {p.paid_tools.join(", ")}</p>
                <button onClick={() => setCancelOpen(true)} className="btn-line !py-1.5 mt-2" data-testid="delete-client-cancel-subs">Cancel their subscriptions now</button>
              </div>
            ) : <p>This removes everything below. The client can't sign in, and their chatbot widget and forwarding addresses stop working.</p>}
            <p className="kicker">Will be removed ({p.total})</p>
            <Groups groups={p.groups} testid="delete-client-groups" />
            {p.kept.length > 0 && <><p className="kicker">Kept</p><Groups groups={p.kept} testid="delete-client-kept" /></>}
            <label className="flex items-center gap-2"><input type="checkbox" checked={lead} onChange={(e) => setLead(e.target.checked)} data-testid="delete-client-also-lead" />Also delete their lead record</label>
            <label className="flex items-center gap-2"><input type="checkbox" checked={perm} onChange={(e) => setPerm(e.target.checked)} data-testid="delete-client-permanent" />Delete permanently now (no restore, for privacy requests)</label>
            {!perm && <p className="text-xs text-ink-3">Goes to the 30-day trash. You can restore it from Overview, Trash until then.</p>}
          </>
        )}
      </Confirm>
      <Confirm open={open && step === 2} onClose={close} title="Erase permanently?" typed="PERMANENTLY DELETE" confirmLabel="Erase permanently" testid="delete-client-permanent-dialog" onConfirm={() => run("PERMANENTLY DELETE")}>
        <p>This can't be undone. Payment and sale records are kept for accounting with the name and email replaced by "Deleted client".</p>
      </Confirm>
      <Confirm open={cancelOpen} onClose={() => setCancelOpen(false)} title="Cancel their subscriptions now?" confirmLabel="Cancel subscriptions" testid="delete-client-cancel-dialog" onConfirm={cancelSubs}>
        <p>Every paid tool for this client is canceled in Stripe right away. No refund is issued.</p>
      </Confirm>
    </>
  );
};

export const TrashPanel = () => {
  const [rows, setRows] = useState(null);
  const [purge, setPurge] = useState(null);
  const load = useCallback(() => http.get("/admin/trash/batches").then((r) => setRows(r.data)).catch(() => setRows([])), []);
  useEffect(() => { load(); }, [load]);
  const restore = async (b) => {
    try { const { data } = await http.post(`/admin/trash/${b}/restore`); toast(data.message); load(); } catch (e) { toast.error(errText(e)); }
  };
  const erase = async () => {
    try { const { data } = await http.post(`/admin/trash/${purge.batch}/purge`, { confirm: "PERMANENTLY DELETE" }); toast(data.message); setPurge(null); load(); }
    catch (e) { toast.error(errText(e)); }
  };
  return (
    <section id="trash" className="mt-10 border border-ink bg-sheet p-5 sm:p-7 scroll-mt-24" data-testid="admin-trash">
      <p className="kicker">Trash</p>
      <p className="mt-2 text-xs text-ink-3">Deleted items stay here for 30 days, then they're erased automatically.</p>
      {rows && !rows.length && <p className="mt-3 text-sm" data-testid="admin-trash-empty">The trash is empty.</p>}
      <ul className="mt-2">{rows?.map((r) => (
        <li key={r.batch} className="border-b border-rule py-3 flex flex-wrap items-center justify-between gap-3" data-testid={`admin-trash-row-${r.batch}`}>
          <div className="min-w-0"><p className="font-semibold break-all" data-testid={`admin-trash-label-${r.batch}`}>{r.label}</p>
            <p className="font-mono text-xs text-ink-2">{when(r.deleted_at)}{r.by ? ` by ${r.by}` : ""} · {r.documents} record{r.documents === 1 ? "" : "s"}</p></div>
          <div className="flex flex-wrap gap-2 w-full sm:w-auto">
            <button onClick={() => restore(r.batch)} className="btn-line !py-1.5" data-testid={`admin-trash-restore-${r.batch}`}>Restore</button>
            <button onClick={() => setPurge(r)} className="btn-line !py-1.5" data-testid={`admin-trash-purge-${r.batch}`}>Delete permanently now</button>
          </div>
        </li>))}</ul>
      <Confirm open={!!purge} onClose={() => setPurge(null)} title="Erase permanently?" typed="PERMANENTLY DELETE" confirmLabel="Erase permanently" testid="admin-trash-purge-dialog" onConfirm={erase}>
        <p>{purge?.label}: {purge?.documents} records are erased with no restore. Payment records stay, with the name and email replaced by "Deleted client".</p>
      </Confirm>
    </section>
  );
};
