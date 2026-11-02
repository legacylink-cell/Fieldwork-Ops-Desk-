import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Copy, Link2, Mail, Share2, ArrowRight } from "lucide-react";

export const copyText = async (t) => {
  try { await navigator.clipboard.writeText(t); return true; } catch {
    const el = document.createElement("textarea");
    el.value = t; el.setAttribute("readonly", ""); el.style.position = "fixed"; el.style.opacity = "0";
    document.body.appendChild(el); el.select();
    const ok = document.execCommand("copy"); el.remove(); return ok;
  }
};

export const RoiShare = ({ sentence, link, auditHref }) => {
  const [copied, setCopied] = useState("");
  const timer = useRef();
  useEffect(() => () => clearTimeout(timer.current), []);
  const copy = async (what, text) => {
    if (await copyText(text)) {
      setCopied(what);
      clearTimeout(timer.current);
      timer.current = setTimeout(() => setCopied(""), 2000);
    }
  };
  const [canShare, setCanShare] = useState(false);
  useEffect(() => setCanShare(!!navigator.share), []);
  const mailto = `mailto:?subject=${encodeURIComponent("Our automation estimate")}&body=${encodeURIComponent(`${sentence}\n\n${link}`)}`;
  const btn = "btn-line !py-2 !px-3 text-sm inline-flex items-center gap-2";
  return (
    <div className="mt-6 pt-5 border-t border-ink" data-testid="roi-share">
      <Link to={auditHref} className="btn-accent w-full sm:w-auto justify-center" data-testid="roi-audit-with-numbers">
        Get the full audit with these numbers <ArrowRight size={16} aria-hidden="true" />
      </Link>
      <p className="kicker mt-6">Share my savings</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" className={btn} onClick={() => copy("sentence", sentence)} data-testid="roi-copy-sentence">
          <Copy size={14} aria-hidden="true" /> {copied === "sentence" ? "Copied" : "Copy sentence"}</button>
        <button type="button" className={btn} onClick={() => copy("link", link)} data-testid="roi-copy-link">
          <Link2 size={14} aria-hidden="true" /> {copied === "link" ? "Copied" : "Copy link"}</button>
        <a href={mailto} className={btn} data-testid="roi-email-it"><Mail size={14} aria-hidden="true" /> Email it</a>
        {canShare && <button type="button" className={btn} data-testid="roi-native-share"
          onClick={() => navigator.share({ title: "Our automation estimate", text: sentence, url: link }).catch(() => {})}>
          <Share2 size={14} aria-hidden="true" /> Share</button>}
      </div>
      <p className="sr-only" role="status" aria-live="polite" data-testid="roi-copy-status">{copied ? "Copied" : ""}</p>
    </div>
  );
};
