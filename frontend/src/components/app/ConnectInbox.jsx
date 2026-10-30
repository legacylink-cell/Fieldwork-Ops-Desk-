import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Mail, ExternalLink } from "lucide-react";
import { http, errText, fmtDate } from "@/lib/api";
import { Block, Empty } from "@/components/app/Ui";
import { AddressRow, CopyBtn } from "@/components/app/LeadConnector";

const COPY = {
  drafts: { title: "Drafter inbox", what: "customer emails", filter: "from:(customer@example.com) or subject:(quote OR booking)", key: "drafts_email" },
  reviews: { title: "Review inbox", what: "new review notification emails from Google, Yelp and Facebook", filter: "from:(google.com OR yelp.com OR facebookmail.com) subject:review", key: "reviews_email" },
};

const Forwarding = ({ kind, address, fwd }) => (
  <details className="mt-4 border border-ink/30 p-4" data-testid={`inbox-${kind}-steps`}>
    <summary className="cursor-pointer font-medium">How to forward {COPY[kind].what}</summary>
    <div className="mt-3 grid md:grid-cols-2 gap-6 text-sm">
      <div><p className="kicker">Gmail</p><ol className="list-decimal pl-5 mt-2 space-y-1">
        <li>Settings, See all settings, Forwarding and POP/IMAP, Add a forwarding address: <span className="break-all">{address}</span>.</li>
        <li>Gmail sends a confirmation code. It appears on this page within a few minutes. Enter it in Gmail.</li>
        <li>Forward only some mail: Settings, Filters, Create a filter, for example <code className="break-all">{COPY[kind].filter}</code>, then Forward it to the address.</li>
        <li>Or forward a single email by hand any time.</li></ol></div>
      <div><p className="kicker">Outlook</p><ol className="list-decimal pl-5 mt-2 space-y-1">
        <li>Settings, Mail, Rules, Add new rule.</li>
        <li>Pick the condition, for example from a sender or subject includes.</li>
        <li>Action: Forward to <span className="break-all">{address}</span>. Save.</li>
        <li>Or forward a single email by hand any time.</li></ol></div>
    </div>
    {fwd?.code && <p className="mt-4 border border-vermilion p-3 text-sm" data-testid={`inbox-${kind}-code`}>Forwarding confirmation code: <b className="font-mono">{fwd.code}</b>{fwd.link && <> · <a href={fwd.link} target="_blank" rel="noreferrer" className="underline">confirm link</a></>}</p>}
  </details>
);

const Paste = ({ it, onDone }) => {
  const [text, setText] = useState(it.text || "");
  const [busy, setBusy] = useState(false);
  const go = async (e) => {
    e.preventDefault(); setBusy(true);
    try { const { data } = await http.post(`/portal/connect/inbox/item/${it.id}/text`, { text }); onDone(data); } catch (er) { toast(errText(er)); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={go} className="mt-3">
      <label htmlFor={`paste-${it.id}`} className="label">Full review text</label>
      <textarea id={`paste-${it.id}`} rows={4} value={text} onChange={(e) => setText(e.target.value)} className="w-full p-3 bg-sheet border border-ink/30 focus:border-vermilion outline-none" data-testid={`inbox-paste-${it.id}`} />
      <button disabled={busy || text.trim().length < 3} className="btn-accent mt-2" data-testid={`inbox-paste-submit-${it.id}`}>{busy ? "Writing…" : "Write reply"}</button>
    </form>
  );
};

const Item = ({ it, kind, onChange }) => {
  const mailto = `mailto:${encodeURIComponent(it.from_email)}?subject=${encodeURIComponent(it.subject.replace(/^(fwd?|fw):\s*/i, "").replace(/^(?!re:)/i, "Re: "))}&body=${encodeURIComponent(it.draft)}`;
  return (
    <li className="border-b border-rule py-4" data-testid={`inbox-item-${it.id}`}>
      <div className="flex flex-wrap justify-between gap-2 items-baseline">
        <p className="min-w-0"><b>{kind === "reviews" ? `${it.reviewer || "A customer"} on ${it.platform}` : it.from_name || it.from_email}</b>
          <span className="text-ink-2 text-sm"> {kind === "reviews" ? (it.stars ? `· ${it.stars} stars` : "") : `· ${it.subject}`}</span></p>
        <span className="font-mono text-xs text-ink-2">{fmtDate(it.created_at)} · <span data-testid={`inbox-status-${it.id}`}>{it.status}</span></span>
      </div>
      {kind === "reviews" && it.text && <p className="mt-2 text-sm text-ink-2 italic">"{it.text}"</p>}
      {it.note && <p className="mt-2 text-sm text-vermilion" data-testid={`inbox-note-${it.id}`}>{it.note}</p>}
      {it.draft && <p className="mt-3 p-3 bg-sheet border border-ink/20 whitespace-pre-wrap text-[15px]" data-testid={`inbox-draft-${it.id}`}>{it.draft}</p>}
      <div className="mt-3 flex flex-wrap gap-2">
        {it.draft && <CopyBtn text={it.draft} label="Copy reply" testid={`inbox-copy-${it.id}`} />}
        {kind === "drafts" && it.draft && <a href={mailto} className="btn-line !py-2 !px-3 text-sm inline-flex items-center gap-2" data-testid={`inbox-mailto-${it.id}`}><Mail size={14} aria-hidden="true" /> Reply in my email</a>}
        {kind === "reviews" && it.link && <a href={it.link} target="_blank" rel="noreferrer" className="btn-line !py-2 !px-3 text-sm inline-flex items-center gap-2" data-testid={`inbox-open-${it.id}`}><ExternalLink size={14} aria-hidden="true" /> Open review to post</a>}
      </div>
      {kind === "reviews" && it.partial && <Paste it={it} onDone={onChange} />}
    </li>
  );
};

export const ConnectInbox = ({ kind }) => {
  const [c, setC] = useState(null);
  const [items, setItems] = useState([]);
  const load = useCallback(() => {
    http.get("/portal/connect").then(({ data }) => setC(data)).catch(() => setC(false));
    http.get(`/portal/connect/inbox/${kind}`).then(({ data }) => setItems(data)).catch(() => {});
  }, [kind]);
  useEffect(() => { load(); }, [load]);
  if (!c) return null;
  const address = c[COPY[kind].key];
  return (
    <Block n="02" title={COPY[kind].title} testid={`inbox-${kind}`}>
      <p className="text-sm text-ink-2 mb-2">Forward {COPY[kind].what} to your private address and a reply is drafted here. You send or post it yourself; Fieldwork never sends {kind === "reviews" ? "or posts " : ""}for you.</p>
      <AddressRow label="Your private forwarding address" value={address} testid={`inbox-${kind}-address`} />
      <Forwarding kind={kind} address={address} fwd={(c.forwarding || {})[kind]} />
      {items.length === 0 ? <Empty>Nothing forwarded yet.</Empty> : (
        <ul className="mt-4" data-testid={`inbox-${kind}-list`}>{items.map((it) => <Item key={it.id} it={it} kind={kind} onChange={(d) => setItems(items.map((x) => (x.id === d.id ? d : x)))} />)}</ul>
      )}
    </Block>
  );
};
