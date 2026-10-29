import { useEffect, useRef, useState } from "react";

export const ChatPanel = ({ name, greeting, accent = "#E5482B", onSend, disabled, footer, testid = "chat" }) => {
  const [msgs, setMsgs] = useState([{ role: "bot", text: greeting }]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef(null);
  useEffect(() => { setMsgs([{ role: "bot", text: greeting }]); }, [greeting]);
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [msgs.length, busy]);
  const send = async (e) => {
    e.preventDefault();
    const t = text.trim();
    if (!t || busy) return;
    const history = msgs.slice(1).map((m) => ({ role: m.role, text: m.text }));
    setMsgs((m) => [...m, { role: "visitor", text: t }]);
    setText(""); setBusy(true);
    try {
      const reply = await onSend(t, history);
      setMsgs((m) => [...m, { role: "bot", text: reply }]);
    } catch (err) {
      setMsgs((m) => [...m, { role: "note", text: err.message || "Something went wrong — try again." }]);
    } finally { setBusy(false); }
  };
  return (
    <div className="border border-ink bg-white flex flex-col h-[480px]" data-testid={testid}>
      <div className="px-4 py-3 text-white" style={{ background: accent }} data-testid={`${testid}-header`}>
        <p className="font-semibold" data-testid={`${testid}-name`}>{name}</p>
        <p className="text-xs opacity-80">Usually replies in a few seconds</p>
      </div>
      <ol className="flex-1 overflow-y-auto p-4 space-y-3 bg-[#FAF8F4]">
        {msgs.map((m, i) => (
          <li key={i} className={`flex ${m.role === "visitor" ? "justify-end" : "justify-start"}`}>
            <p className={`max-w-[85%] px-3 py-2 text-sm leading-relaxed whitespace-pre-wrap break-words ${m.role === "visitor" ? "text-white" : m.role === "note" ? "border border-dashed border-ink-3 text-ink-2 bg-white" : "bg-white border border-rule"}`}
              style={m.role === "visitor" ? { background: accent } : undefined} data-testid={`${testid}-message-${m.role}`}>{m.text}</p>
          </li>
        ))}
        {busy && <li className="text-sm text-ink-3" data-testid={`${testid}-typing`}>{name} is typing<span className="blink">…</span></li>}
        <li ref={end} />
      </ol>
      <form onSubmit={send} className="flex border-t border-ink">
        <input value={text} onChange={(e) => setText(e.target.value)} disabled={disabled} placeholder="Type a question…" maxLength={1000}
          className="flex-1 min-w-0 px-4 py-3 outline-none text-[15px] bg-white" data-testid={`${testid}-input`} />
        <button type="submit" disabled={disabled || busy || !text.trim()} className="px-5 font-semibold text-white disabled:opacity-50" style={{ background: accent }} data-testid={`${testid}-send`}>Send</button>
      </form>
      {footer && <div className="px-4 py-2 border-t border-rule text-xs font-mono text-ink-2">{footer}</div>}
    </div>
  );
};
