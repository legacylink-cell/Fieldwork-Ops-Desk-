import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { http, errText, fmtDate, money2 } from "@/lib/api";
import { Block, Empty } from "@/components/app/Ui";

const STATUSES = ["Not started", "Scheduled", "Done"];

const Row = ({ r, onSaved }) => {
  const [notes, setNotes] = useState(r.notes);
  const save = (patch) => http.patch(`/admin/setup-requests/${r.id}`, patch).then(({ data }) => { onSaved(data); toast("Saved."); }).catch((e) => toast(errText(e)));
  return (
    <li className="py-5 border-b border-rule grid grid-cols-1 md:grid-cols-12 gap-4" data-testid={`setup-req-${r.id}`}>
      <div className="md:col-span-5">
        <p className="display text-xl">{r.tool_name}</p>
        <p className="text-sm">{r.company || r.client_email} <span className="text-ink-2">· {r.client_email}</span></p>
        <p className="font-mono text-xs text-ink-2 mt-1">Paid {fmtDate(r.paid_at)} · {money2(r.amount)}</p>
      </div>
      <label className="md:col-span-2 block"><span className="label">Status</span>
        <select className="field" value={r.status} onChange={(e) => save({ status: e.target.value })} data-testid={`setup-req-${r.id}-status`}>
          {STATUSES.map((s) => <option key={s}>{s}</option>)}
        </select>
      </label>
      <label className="md:col-span-5 block"><span className="label">Notes</span>
        <textarea className="field min-h-[60px]" value={notes} onChange={(e) => setNotes(e.target.value)} onBlur={() => notes !== r.notes && save({ notes })} data-testid={`setup-req-${r.id}-notes`} />
      </label>
    </li>
  );
};

export const AdminSetupRequests = () => {
  const [list, setList] = useState(null);
  const load = useCallback(() => http.get("/admin/setup-requests").then((r) => setList(r.data)).catch((e) => { toast(errText(e)); setList([]); }), []);
  useEffect(() => { load(); }, [load]);
  const saved = (d) => setList((l) => l.map((x) => (x.id === d.id ? d : x)));
  const open = list ? list.filter((r) => r.status !== "Done").length : 0;
  return (
    <Block n="·" title="Setup requests" testid="admin-setup-requests">
      <p className="mb-6 text-ink-2 max-w-2xl">Clients who paid for done-for-you setup. Each one was emailed the setup call booking link. {list && `${open} open.`}</p>
      {list === null ? <p className="kicker">Loading…</p> : list.length === 0 ? <Empty testid="setup-req-empty">No done-for-you setups yet.</Empty>
        : <ul className="border-t border-ink">{list.map((r) => <Row key={r.id} r={r} onSaved={saved} />)}</ul>}
    </Block>
  );
};
