import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Upload, Trash2 } from "lucide-react";
import { http, errText } from "@/lib/api";
import { Block } from "@/components/app/Ui";

const CURS = ["USD", "CAD", "AUD", "NZD", "EUR", "GBP"];
const TZS = (() => { try { return Intl.supportedValuesOf("timeZone"); } catch { return ["America/Chicago", "America/New_York", "America/Denver", "America/Los_Angeles", "Europe/London", "Australia/Sydney"]; } })();
const MSG_LOGO = "Use a PNG, JPG, SVG or WebP under 5 MB.";

const F = ({ id, label, children }) => (
  <div><label htmlFor={id} className="label">{label}</label>{children}</div>
);

const Logo = ({ p, setP }) => {
  const ref = useRef(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const upload = async (file) => {
    setErr("");
    if (!file) return;
    const ext = file.name.split(".").pop().toLowerCase();
    if (!["png", "jpg", "jpeg", "svg", "webp"].includes(ext) || file.size > 5 * 1024 * 1024) { setErr(MSG_LOGO); return; }
    setBusy(true);
    const fd = new FormData();
    fd.append("file", file);
    try { const { data } = await http.post("/portal/business/logo", fd); setP(data); toast("Logo saved."); }
    catch (e) { setErr(errText(e)); } finally { setBusy(false); if (ref.current) ref.current.value = ""; }
  };
  const remove = async () => { const { data } = await http.delete("/portal/business/logo"); setP(data); };
  return (
    <div className="flex flex-wrap items-center gap-6" data-testid="profile-logo">
      <div className="w-56 h-24 border border-ink/40 bg-white flex items-center justify-center p-3" data-testid="profile-logo-preview">
        {p.logo_url ? <img src={p.logo_url} alt={`${p.business_name} logo`} className="max-h-full max-w-full object-contain" /> : <span className="kicker">No logo yet</span>}
      </div>
      <div>
        <input ref={ref} type="file" accept=".png,.jpg,.jpeg,.svg,.webp" className="hidden" onChange={(e) => upload(e.target.files[0])} data-testid="profile-logo-input" />
        <button type="button" onClick={() => ref.current.click()} disabled={busy} className="btn-line" data-testid="profile-logo-upload"><Upload size={16} /> {busy ? "Uploading…" : p.logo_url ? "Replace logo" : "Upload logo"}</button>
        {p.logo_url && <button type="button" onClick={remove} className="ml-3 text-sm underline underline-offset-4" data-testid="profile-logo-remove"><Trash2 size={14} className="inline" /> Remove</button>}
        <p className="mt-2 font-mono text-xs text-ink-2">PNG, JPG, SVG or WebP, up to 5 MB.</p>
        {err && <p className="err" data-testid="profile-logo-error">{err}</p>}
      </div>
    </div>
  );
};

export function BusinessProfile() {
  const [p, setP] = useState(null);
  const [saving, setSaving] = useState(false);
  useEffect(() => { http.get("/portal/business").then(({ data }) => setP(data)); }, []);
  if (!p) return <p className="kicker mt-10">Loading…</p>;
  const set = (k, num) => (e) => setP({ ...p, [k]: num ? e.target.value : e.target.value });
  const save = async (e) => {
    e.preventDefault();
    setSaving(true);
    const { logo_url, logo_width, logo_height, ...body } = p;
    try {
      const { data } = await http.put("/portal/business", { ...body, tax_rate: Number(body.tax_rate) || 0, quote_validity_days: Number(body.quote_validity_days) || 30 });
      setP(data); toast("Business profile saved.");
    } catch (e2) { toast(errText(e2)); } finally { setSaving(false); }
  };
  return (
    <div data-testid="business-profile">
      <Block n="01" title="Your logo" testid="profile-logo-block"><Logo p={p} setP={setP} /></Block>
      <form onSubmit={save}>
        <Block n="02" title="Business details" testid="profile-details-block">
          <p className="text-ink-2 max-w-2xl -mt-2 mb-6">Used on your quotes, invoice reminders and onboarding packs, and as the sender name on emails to your customers.</p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-x-10 gap-y-6">
            <F id="bp-name" label="Business name"><input id="bp-name" className="field" value={p.business_name} onChange={set("business_name")} required data-testid="profile-business-name" /></F>
            <F id="bp-email" label="Reply-to email"><input id="bp-email" type="email" className="field" value={p.email} onChange={set("email")} data-testid="profile-email" /></F>
            <F id="bp-phone" label="Phone"><input id="bp-phone" className="field" value={p.phone} onChange={set("phone")} data-testid="profile-phone" /></F>
            <F id="bp-address" label="Address"><input id="bp-address" className="field" value={p.address} onChange={set("address")} data-testid="profile-address" /></F>
            <F id="bp-color" label="Brand color">
              <div className="flex items-center gap-3"><input type="color" value={p.brand_color} onChange={set("brand_color")} className="h-10 w-14 border border-ink/40" data-testid="profile-color-picker" />
                <input id="bp-color" className="field !w-32 font-mono" value={p.brand_color} onChange={set("brand_color")} pattern="#[0-9A-Fa-f]{6}" data-testid="profile-color" /></div>
            </F>
            <F id="bp-cur" label="Currency">
              <select id="bp-cur" className="field" value={p.currency} onChange={set("currency")} data-testid="profile-currency">{CURS.map((c) => <option key={c}>{c}</option>)}</select>
            </F>
            <F id="bp-tz" label="Timezone (used for reminder and report times)">
              <select id="bp-tz" className="field" value={p.timezone || "America/Chicago"} onChange={set("timezone")} data-testid="profile-timezone">{TZS.map((z) => <option key={z}>{z}</option>)}</select>
            </F>
            <F id="bp-tax" label="Default tax rate (%)"><input id="bp-tax" type="number" step="0.01" min="0" max="50" className="field" value={p.tax_rate} onChange={set("tax_rate", true)} data-testid="profile-tax-rate" /></F>
            <F id="bp-valid" label="Quotes valid for (days)"><input id="bp-valid" type="number" min="1" max="365" className="field" value={p.quote_validity_days} onChange={set("quote_validity_days", true)} data-testid="profile-validity" /></F>
            <div className="md:col-span-2"><F id="bp-terms" label="Payment terms"><textarea id="bp-terms" rows={3} className="field !text-base" value={p.payment_terms} onChange={set("payment_terms")} data-testid="profile-terms" /></F></div>
          </div>
          <button className="btn-accent mt-8" disabled={saving} data-testid="profile-save">{saving ? "Saving…" : "Save profile"}</button>
        </Block>
      </form>
    </div>
  );
}
