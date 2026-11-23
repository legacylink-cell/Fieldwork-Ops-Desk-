import { useState } from "react";
import { X } from "lucide-react";
import { EMAIL_RX, MAX_RCPT, mergeRecipients } from "@/lib/compose";
import { CrmPicker } from "./CrmPicker";

const STATUS = { invalid: "Not a valid email", unsubscribed: "Unsubscribed" };
const blank = { email: "", first_name: "", last_name: "", company: "" };

export const Recipients = ({ list, setList, statusOf, crm }) => {
  const [f, setF] = useState(blank);
  const [note, setNote] = useState("");
  const [crmOpen, setCrmOpen] = useState(false);
  const add = (incoming) => {
    const { list: next, dup, over } = mergeRecipients(list, incoming);
    setList(next);
    setNote([dup ? `${dup} ${dup === 1 ? "duplicate" : "duplicates"} removed` : "", over ? `Up to ${MAX_RCPT} recipients per email.` : ""].filter(Boolean).join(". "));
  };
  const submit = (e) => { e.preventDefault(); if (!f.email.trim()) return; add([f]); setF(blank); };
  const inp = (k, ph, w) => <input value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} placeholder={ph} aria-label={ph} className={`field !text-sm ${w}`} data-testid={`compose-rcpt-${k}`} />;
  return (
    <div data-testid="compose-recipients">
      <p className="kicker">To</p>
      <form onSubmit={submit} className="mt-2 grid grid-cols-2 sm:grid-cols-12 gap-2">
        {inp("email", "Email", "col-span-2 sm:col-span-4")}{inp("first_name", "First name", "sm:col-span-2")}{inp("last_name", "Last name", "sm:col-span-2")}
        {inp("company", "Company", "col-span-2 sm:col-span-2")}
        <button className="btn-line !py-2 col-span-2 sm:col-span-2" disabled={list.length >= MAX_RCPT} data-testid="compose-rcpt-add">Add</button>
      </form>
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <button type="button" onClick={() => setCrmOpen(true)} disabled={!crm} className="btn-line !py-1.5 !text-sm disabled:opacity-50" data-testid="compose-add-crm">Add from CRM</button>
        {!crm && <span className="text-xs text-ink-2" data-testid="compose-crm-off">Turn on CRM Data Entry to pick from your contacts.</span>}
        {note && <span className="text-sm text-vermilion" role="status" data-testid="compose-rcpt-note">{note}</span>}
      </div>
      {list.length > 0 && <ul className="mt-3 border-t border-rule" data-testid="compose-rcpt-list">{list.map((r) => {
        const st = statusOf(r.email) || (EMAIL_RX.test(r.email) ? "ok" : "invalid");
        return (
          <li key={r.email} className="border-b border-rule py-2 flex items-center gap-3 min-w-0" data-testid={`compose-rcpt-row-${r.email}`}>
            <span className="min-w-0 flex-1"><span className="block truncate text-sm">{[r.first_name, r.last_name].filter(Boolean).join(" ") || <span className="text-ink-2">No name</span>}</span>
              <span className="block truncate text-xs text-ink-2">{r.email}{r.company ? ` · ${r.company}` : ""}</span></span>
            {st !== "ok" && <span className="text-xs text-vermilion font-medium shrink-0" data-testid={`compose-rcpt-status-${r.email}`}>{STATUS[st]}</span>}
            <button type="button" onClick={() => setList(list.filter((x) => x.email !== r.email))} aria-label={`Remove ${r.email}`} className="p-1 hover:text-vermilion shrink-0" data-testid={`compose-rcpt-remove-${r.email}`}><X size={14} /></button>
          </li>);
      })}</ul>}
      <CrmPicker open={crmOpen} onClose={() => setCrmOpen(false)} onAdd={add} />
    </div>
  );
};
