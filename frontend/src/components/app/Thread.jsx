import { useEffect, useRef, useState } from "react";
import { fmtDate } from "@/lib/api";

const time = (iso) => `${fmtDate(iso)}, ${new Date(iso).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })}`;

export const Thread = ({ messages, me, onSend, testid = "thread", placeholder = "Write a message…", onDelete }) => {
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [messages.length]);
  const send = async (e) => {
    e.preventDefault();
    if (!body.trim()) return;
    setBusy(true);
    try { await onSend(body.trim()); setBody(""); } finally { setBusy(false); }
  };
  return (
    <div className="border border-ink bg-sheet" data-testid={testid}>
      <ol className="max-h-[480px] overflow-y-auto p-4 sm:p-6 space-y-4" data-testid={`${testid}-messages`}>
        {messages.length === 0 && <li className="text-ink-2" data-testid={`${testid}-empty`}>No messages yet. Ask us anything. A person on the team reads every one.</li>}
        {messages.map((m) => {
          const mine = m.sender === me;
          return (
            <li key={m.id} className={`flex ${mine ? "justify-end" : "justify-start"}`} data-testid={`${testid}-message-${m.id}`}>
              <div className={`max-w-[85%] sm:max-w-[70%] p-4 ${mine ? "bg-ink text-paper" : "bg-paper border border-rule"}`}>
                <p className={`font-mono text-[10px] uppercase tracking-[0.14em] ${mine ? "text-paper/60" : "text-ink-3"}`}>
                  {m.sender === "admin" ? (m.sender_name || "Fieldwork team") : (m.sender_name || "Client")} · {time(m.created_at)}
                  {onDelete && <button onClick={() => onDelete(m)} className="ml-3 underline underline-offset-2 normal-case tracking-normal" data-testid={`${testid}-delete-${m.id}`}>Delete</button>}
                </p>
                <p className="mt-2 whitespace-pre-wrap break-words leading-relaxed">{m.body}</p>
              </div>
            </li>
          );
        })}
        <li ref={end} />
      </ol>
      <form onSubmit={send} className="border-t border-ink p-4 sm:p-5 flex flex-col sm:flex-row gap-3">
        <textarea value={body} onChange={(e) => setBody(e.target.value)} placeholder={placeholder} rows={2}
          className="field !text-base flex-1 resize-y" data-testid={`${testid}-input`} />
        <button type="submit" disabled={busy || !body.trim()} className="btn-accent sm:self-end" data-testid={`${testid}-send-button`}>
          {busy ? "Sending…" : "Send"}
        </button>
      </form>
    </div>
  );
};
