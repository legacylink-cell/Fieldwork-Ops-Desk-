import { useState } from "react";
import { Link } from "react-router-dom";
import { http, errText } from "@/lib/api";
import { PageHero } from "@/components/site/Bits";
import { BookCall } from "@/components/site/BookCall";
import { ChatPanel } from "@/components/app/ChatPanel";

export default function TryIt() {
  const [url, setUrl] = useState("");
  const [demo, setDemo] = useState(null);
  const [left, setLeft] = useState(10);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const build = async (e) => {
    e.preventDefault(); setBusy(true); setErr(""); setDemo(null);
    try { const { data } = await http.post("/demo", { url }); setDemo(data); setLeft(data.messages_left); }
    catch (ex) { setErr(errText(ex)); } finally { setBusy(false); }
  };
  const send = async (message) => {
    try { const { data } = await http.post(`/demo/${demo.demo_id}/chat`, { message }); setLeft(data.messages_left); return data.reply; }
    catch (ex) { if (ex.response?.status === 429) setLeft(0); throw new Error(errText(ex)); }
  };

  return (
    <div data-testid="try-page">
      <PageHero n="09" label="Try it" testid="try-hero"
        title={<>Paste your website. <em className="font-normal">Talk to it.</em></>}
        intro="We'll read a few pages of your site and build a temporary assistant that answers from them. It lasts 24 hours and takes 10 questions." />
      <section className="wrap grid grid-cols-1 lg:grid-cols-12 gap-10">
        <form onSubmit={build} className="lg:col-span-5" data-testid="try-form">
          <label htmlFor="try-url" className="label">Business website</label>
          <input id="try-url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="yourbusiness.com" className="field" data-testid="try-url-input" />
          <button disabled={busy || !url.trim()} className="btn-accent mt-6 w-full sm:w-auto" data-testid="try-build-button">{busy ? "Reading the site…" : "Build my demo"}</button>
          {err && <div className="mt-5" data-testid="try-error"><p className="err" data-testid="try-error-message">{err}</p>
            {err.toLowerCase().includes("discovery call") && <BookCall className="btn-ink mt-4" testid="try-book-call">Book a 20-minute discovery call</BookCall>}</div>}
          {demo && <p className="mt-5 font-mono text-xs text-ink-2" data-testid="try-pages-read">Read {demo.pages_read} page{demo.pages_read === 1 ? "" : "s"} from {demo.company}.</p>}
        </form>
        <div className="lg:col-span-6 lg:col-start-7">
          {demo ? <ChatPanel key={demo.demo_id} name={`${demo.name} · ${demo.company}`} greeting={demo.greeting} onSend={send} disabled={left <= 0}
            testid="try-chat" footer={<span data-testid="try-messages-left">{left} of 10 messages left</span>} />
            : <div className="border border-dashed border-ink/40 h-[480px] flex items-center justify-center p-8 text-center text-ink-2">Your demo assistant appears here.</div>}
        </div>
      </section>
    </div>
  );
}
