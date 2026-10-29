import { useState } from "react";
import { toast } from "sonner";
import { http, errText } from "@/lib/api";

const blank = (fields) => Object.fromEntries(fields.map((f) => [f.key, f.default ?? (f.type === "checkbox" ? false : "")]));
const coerce = (form, fields) => Object.fromEntries(fields.map((f) => {
  const v = form[f.key];
  if (f.type === "number") return [f.key, v === "" ? 0 : Number(v)];
  if (f.type === "checkbox") return [f.key, !!v];
  if ((f.type === "date" || f.optional) && v === "") return [f.key, null];
  return [f.key, v];
}));

const Input = ({ f, value, onChange, prefix }) => {
  const id = `${prefix}-field-${f.key}`;
  if (f.type === "checkbox") return (
    <label className="flex items-center gap-3 py-3 text-sm"><input type="checkbox" checked={!!value} onChange={(e) => onChange(e.target.checked)} className="accent-[#E5482B] w-4 h-4" data-testid={id} />{f.label}</label>
  );
  const common = { id, value: value ?? "", onChange: (e) => onChange(e.target.value), "data-testid": id, className: "field !text-base" };
  return (
    <div className={f.wide ? "sm:col-span-2" : ""}>
      <label htmlFor={id} className="label">{f.label}</label>
      {f.type === "select" ? (
        <select {...common} className="field !text-base bg-transparent">{f.options.map((o) => <option key={o} value={o}>{o}</option>)}</select>
      ) : f.type === "textarea" ? <textarea rows={2} {...common} /> : (
        <input type={f.type === "month" ? "month" : f.type || "text"} step={f.type === "number" ? "any" : undefined} placeholder={f.placeholder} {...common} />
      )}
    </div>
  );
};

const Form = ({ fields, form, setForm, onSave, onCancel, prefix, error, busy }) => (
  <form onSubmit={(e) => { e.preventDefault(); onSave(); }} className="border border-ink bg-sheet p-5 sm:p-6 grid grid-cols-1 sm:grid-cols-2 gap-6" data-testid={`${prefix}-form`}>
    {fields.map((f) => <Input key={f.key} f={f} prefix={prefix} value={form[f.key]} onChange={(v) => setForm({ ...form, [f.key]: v })} />)}
    {error && <p className="err sm:col-span-2" data-testid={`${prefix}-form-error`}>{error}</p>}
    <div className="sm:col-span-2 flex gap-3">
      <button type="submit" disabled={busy} className="btn-accent" data-testid={`${prefix}-save-button`}>{busy ? "Saving…" : "Save"}</button>
      <button type="button" onClick={onCancel} className="btn-line" data-testid={`${prefix}-cancel-button`}>Cancel</button>
    </div>
  </form>
);

export const CrudList = ({ prefix, basePath, items, fields, renderRow, onChanged, emptyText, addLabel = "Add", noActions = false }) => {
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(null);

  const start = (item) => {
    setError("");
    setEditing(item ? item.id : "new");
    setForm(item ? Object.fromEntries(fields.map((f) => [f.key, item[f.key] ?? (f.type === "checkbox" ? false : "")])) : blank(fields));
  };
  const save = async () => {
    setBusy(true); setError("");
    try {
      const payload = coerce(form, fields);
      if (editing === "new") await http.post(basePath, payload); else await http.patch(`${basePath}/${editing}`, payload);
      setEditing(null); toast("Saved."); onChanged();
    } catch (e) { setError(errText(e)); } finally { setBusy(false); }
  };
  const del = async (id) => {
    if (confirm !== id) { setConfirm(id); return; }
    try { await http.delete(`${basePath}/${id}`); toast("Deleted."); setConfirm(null); onChanged(); } catch (e) { toast(errText(e)); }
  };

  return (
    <div data-testid={`${prefix}-section`}>
      {editing === "new" ? <Form {...{ fields, form, setForm, onSave: save, onCancel: () => setEditing(null), prefix, error, busy }} />
        : <button onClick={() => start(null)} className="btn-ink !py-2.5" data-testid={`${prefix}-add-button`}>+ {addLabel}</button>}
      <ul className="mt-5 border-t border-rule">
        {items.length === 0 && <li className="py-4 text-ink-2" data-testid={`${prefix}-empty`}>{emptyText}</li>}
        {items.map((it) => (
          <li key={it.id} className="py-4 border-b border-rule" data-testid={`${prefix}-row-${it.id}`}>
            {editing === it.id ? <Form {...{ fields, form, setForm, onSave: save, onCancel: () => setEditing(null), prefix: `${prefix}-edit`, error, busy }} /> : (
              <div className="flex flex-col sm:flex-row sm:items-center gap-3 sm:gap-6">
                <div className="flex-1 min-w-0">{renderRow(it)}</div>
                {!noActions && <div className="flex gap-2 shrink-0">
                  <button onClick={() => start(it)} className="btn-line !py-1.5 !px-3 !text-xs" data-testid={`${prefix}-edit-${it.id}`}>Edit</button>
                  <button onClick={() => del(it.id)} className={`btn !py-1.5 !px-3 !text-xs border ${confirm === it.id ? "bg-vermilion text-sheet border-vermilion" : "border-ink/40"}`} data-testid={`${prefix}-delete-${it.id}`}>
                    {confirm === it.id ? "Confirm delete" : "Delete"}
                  </button>
                </div>}
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
};
