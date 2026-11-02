import { lazy, Suspense, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { auditContact, calUrl } from "@/lib/cal";

const BookingModal = lazy(() => import("@/components/site/BookingModal"));

const usePrefill = (fromAudit) => {
  const { user } = useAuth() || {};
  if (user) return { name: user.name, email: user.email };
  return fromAudit ? auditContact() : {};
};

export const FaqLink = ({ testid, className = "" }) => (
  <Link to="/faq" className={`link-u text-sm text-ink-2 self-center whitespace-nowrap ${className}`} data-testid={testid}>Questions first? Read the FAQ</Link>
);

export const BookCall = ({ children, className, testid, fromAudit = false, faq = true }) => {
  const prefill = usePrefill(fromAudit);
  const [open, setOpen] = useState(false);
  const [mounted, setMounted] = useState(false);
  const ref = useRef(null);
  return (
    <>
      <a ref={ref} href={calUrl(prefill)} target="_blank" rel="noopener" className={className} data-testid={testid}
        onClick={(e) => { e.preventDefault(); setMounted(true); setOpen(true); }}>
        {children}
      </a>
      {faq && <FaqLink testid={`${testid}-faq-link`} />}
      {mounted && <Suspense fallback={null}><BookingModal open={open} onOpenChange={setOpen} prefill={prefill} returnFocus={() => ref.current?.focus()} /></Suspense>}
    </>
  );
};
