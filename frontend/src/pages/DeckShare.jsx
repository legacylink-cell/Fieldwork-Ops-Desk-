import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Download } from "lucide-react";
import { http, fmtDate } from "@/lib/api";

const API = process.env.REACT_APP_BACKEND_URL;
const mb = (n) => (n < 1048576 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1048576).toFixed(1)} MB`);

const Btn = ({ href, name, label, size, primary, testid }) => (
  <a href={href} download={name} className={`${primary ? "btn-ink" : "btn-line"} w-full sm:w-auto justify-center !py-4 !px-7 text-base`} data-testid={testid}>
    <Download className="w-4 h-4" aria-hidden />{label}<span className="font-mono text-xs opacity-70">{mb(size)}</span>
  </a>
);

export default function DeckShare() {
  const { token } = useParams();
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    const m = document.createElement("meta");
    m.name = "robots";
    m.content = "noindex, nofollow";
    document.head.appendChild(m);
    http.get(`/decks/s/${token}`).then(({ data }) => { setD(data); document.title = `${data.title} | Fieldwork`; })
      .catch(() => setErr("This link has expired or was turned off. Ask Fieldwork for a new one."));
    return () => m.remove();
  }, [token]);
  const base = `${API}/api/decks/s/${token}`;
  return (
    <main className="min-h-screen bg-paper text-ink px-5 py-10 sm:px-10 sm:py-14" data-testid="deck-share-page">
      <div className="max-w-5xl mx-auto">
        <p className="display text-2xl">Fieldwork <span className="font-mono text-[10px] tracking-[0.2em] text-vermilion align-middle">OPS DESK</span></p>
        {err ? <p className="mt-16 display text-3xl" data-testid="deck-share-error">{err}</p> : !d ? <p className="mt-16 kicker" data-testid="deck-share-loading">Loading the proposal…</p> : (
          <>
            <p className="mt-12 kicker">A proposal from Fieldwork</p>
            <h1 className="mt-3 display text-4xl sm:text-5xl lg:text-6xl font-medium" data-testid="deck-share-title">{d.title}</h1>
            <p className="mt-4 text-ink-2" data-testid="deck-share-meta">{[d.contact_name && `Prepared for ${d.contact_name}`, fmtDate(d.created_at), `${d.slides} slides`].filter(Boolean).join(" · ")}</p>
            <div className="mt-8 flex flex-col sm:flex-row gap-3">
              <Btn href={`${base}/pdf?download=1`} name={d.files.pdf.name} label="Download PDF" size={d.files.pdf.size} primary testid="deck-share-download-pdf" />
              <Btn href={`${base}/pptx?download=1`} name={d.files.pptx.name} label="Download PowerPoint" size={d.files.pptx.size} testid="deck-share-download-pptx" />
            </div>
            <a href={`${base}/pdf`} target="_blank" rel="noreferrer" className="mt-4 inline-block link-u text-sm" data-testid="deck-share-open-pdf">Or open the PDF in your browser</a>
            <img src={`${base}/preview.png`} alt={`First slide of ${d.title}`} className="mt-10 w-full border border-ink bg-sheet" data-testid="deck-share-preview" />
            <p className="mt-6 text-sm text-ink-2">Numbers in this proposal are estimates. Your results will vary. This link works until {fmtDate(d.expires_at)}.</p>
          </>
        )}
      </div>
    </main>
  );
}
