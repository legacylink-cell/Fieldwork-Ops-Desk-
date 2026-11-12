import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { http, errText, fmtDate } from "@/lib/api";
import { Block, Empty } from "@/components/app/Ui";
import { DeckBuilder } from "@/components/app/DeckBuilder";

const API = process.env.REACT_APP_BACKEND_URL;

const fetchSave = async (d, ext) => {
  try {
    const { data } = await http.get(`/admin/decks/${d.id}/file/${ext}`, { responseType: "blob" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(data);
    a.download = d.files[ext];
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  } catch (e) { toast(errText(e)); }
};

const save = (d, ext) => {
  if (!d.share.active) return fetchSave(d, ext);
  const a = document.createElement("a");
  a.href = `${API}/api/decks/s/${d.share.token}/${ext}?download=1`;
  a.download = d.files[ext];
  document.body.appendChild(a);
  a.click();
  a.remove();
  return null;
};

const ShareLine = ({ d, onChange }) => {
  const [sure, setSure] = useState(false);
  const url = d.share.active ? `${API}/api/decks/s/${d.share.token}/pdf` : null;
  const page = d.share.active ? `${window.location.origin}/decks/s/${d.share.token}` : null;
  const make = () => http.post(`/admin/decks/${d.id}/share`).then(onChange).catch((e) => toast(errText(e)));
  const revoke = () => http.delete(`/admin/decks/${d.id}/share`).then(onChange).then(() => toast("Share link turned off.")).catch((e) => toast(errText(e)));
  const copy = (v) => navigator.clipboard?.writeText(v).then(() => toast("Link copied."));
  if (!url) return <button onClick={make} className="link-u text-sm" data-testid={`deck-${d.id}-share`}>Make a share link</button>;
  return (
    <span className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
      <button onClick={() => copy(page)} className="link-u font-semibold" data-testid={`deck-${d.id}-share-page-copy`}>Copy share page link</button>
      <a href={page} target="_blank" rel="noreferrer" className="link-u" data-testid={`deck-${d.id}-share-page-open`}>Open share page</a>
      <button onClick={() => copy(url)} className="link-u" data-testid={`deck-${d.id}-share-copy`}>Copy PDF link</button>
      <span className="font-mono text-xs text-ink-2" data-testid={`deck-${d.id}-share-expires`}>Expires {fmtDate(d.share.expires_at)}</span>
      {sure ? <span>Anyone with the link loses access. <button onClick={revoke} className="link-u text-vermilion" data-testid={`deck-${d.id}-share-revoke-confirm`}>Turn it off</button>{" "}
        <button onClick={() => setSure(false)} className="link-u" data-testid={`deck-${d.id}-share-revoke-cancel`}>Keep it</button></span>
        : <button onClick={() => setSure(true)} className="link-u text-vermilion" data-testid={`deck-${d.id}-share-revoke`}>Turn off link</button>}
    </span>
  );
};

const DeckRow = ({ d, onDuplicate, onChange }) => {
  const [confirm, setConfirm] = useState(false);
  const del = () => http.delete(`/admin/decks/${d.id}`).then(({ data }) => { toast(data.message); onChange(); }).catch((e) => toast(errText(e)));
  return (
    <li className="py-5 border-b border-rule" data-testid={`deck-${d.id}`}>
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <p className="display text-2xl" data-testid={`deck-${d.id}-company`}>{d.company}{d.example && <span className="ml-3 font-mono text-[10px] uppercase tracking-[0.14em] text-vermilion">Example</span>}</p>
        <p className="font-mono text-xs text-ink-2">{fmtDate(d.created_at)} · {d.slides} slides</p>
      </div>
      <p className="mt-1 text-sm text-ink-2">{[d.contact_name, d.industry, d.tools.join(", ")].filter(Boolean).join(" · ")}</p>
      <p className="mt-1 font-mono text-xs" data-testid={`deck-${d.id}-payback`}>{d.numbers.breakeven_month ? `Paid for itself in month ${d.numbers.breakeven_month}` : "No payback claimed"}</p>
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
        <button onClick={() => save(d, "pdf")} className="btn-ink !py-2" data-testid={`deck-${d.id}-pdf`}>Download PDF</button>
        <button onClick={() => save(d, "pptx")} className="btn-line !py-2" data-testid={`deck-${d.id}-pptx`}>Download PowerPoint</button>
        <button onClick={() => onDuplicate(d)} className="link-u text-sm" data-testid={`deck-${d.id}-duplicate`}>Duplicate and edit</button>
        <ShareLine d={d} onChange={onChange} />
        {confirm ? <span className="text-sm">Move to the 30-day trash? <button onClick={del} className="link-u text-vermilion" data-testid={`deck-${d.id}-delete-confirm`}>Delete</button>{" "}
          <button onClick={() => setConfirm(false)} className="link-u" data-testid={`deck-${d.id}-delete-cancel`}>Keep</button></span>
          : <button onClick={() => setConfirm(true)} className="link-u text-sm text-ink-2" data-testid={`deck-${d.id}-delete`}>Delete</button>}
      </div>
    </li>
  );
};

export const AdminDecks = () => {
  const [meta, setMeta] = useState(null);
  const [decks, setDecks] = useState(null);
  const [start, setStart] = useState(null);
  const top = useRef(null);
  const load = useCallback(() => http.get("/admin/decks").then((r) => setDecks(r.data)), []);
  useEffect(() => { http.get("/admin/decks/meta").then((r) => setMeta(r.data)); load(); }, [load]);
  const examples = () => http.post("/admin/decks/examples").then(() => { toast("Example decks ready."); load(); }).catch((e) => toast(errText(e)));
  const duplicate = (d) => { setStart({ ...d.inputs, company: d.example ? "" : d.inputs.company }); top.current?.scrollIntoView({ behavior: "smooth" }); };
  return (
    <div data-testid="admin-decks">
      <div ref={top} className="scroll-mt-24" />
      <Block n="·" title="Pitch decks" testid="admin-decks-builder">
        <p className="mb-6 max-w-2xl text-ink-2">Build a proposal from a prospect's own numbers and our stored prices. You get an editable PowerPoint and a PDF.</p>
        {meta ? <DeckBuilder meta={meta} start={start} onMade={load} /> : <p className="kicker">Loading…</p>}
      </Block>
      <Block n="·" title="Deck history" testid="admin-decks-history"
        right={<button onClick={examples} className="btn-line !py-2" data-testid="deck-make-examples">Make the two example decks</button>}>
        {decks === null ? <p className="kicker">Loading…</p> : decks.length === 0 ? <Empty testid="deck-history-empty">No decks yet. Fill in the form above.</Empty> : (
          <ul className="border-t border-ink">{decks.map((d) => <DeckRow key={d.id} d={d} onDuplicate={duplicate} onChange={load} />)}</ul>
        )}
      </Block>
    </div>
  );
};
