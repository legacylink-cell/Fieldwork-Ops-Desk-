import { useCallback, useState } from "react";
import * as D from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { calUrl, mountCal } from "@/lib/cal";

const Booker = ({ prefill }) => {
  const [failed, setFailed] = useState(false);
  const mount = useCallback((el) => {
    if (el) mountCal(el, prefill).catch(() => setFailed(true));
  }, [prefill]);
  if (failed) {
    return (
      <div className="py-16 flex flex-col items-center text-center" data-testid="booking-load-error">
        <p className="text-ink-2">The calendar didn't load here.</p>
        <a href={calUrl(prefill)} target="_blank" rel="noopener" className="btn-accent mt-4" data-testid="booking-open-new-tab">Open the booking page</a>
      </div>
    );
  }
  return (
    <div className="relative min-h-[560px]">
      <p className="absolute inset-x-0 top-24 text-center kicker" aria-hidden="true">Loading the calendar…</p>
      <div id="fieldwork-cal-inline" ref={mount} className="relative w-full" data-testid="booking-calendar" />
    </div>
  );
};

export default function BookingModal({ open, onOpenChange, prefill, returnFocus }) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-[60] bg-ink/70 data-[state=open]:animate-in data-[state=open]:fade-in-0" data-testid="booking-overlay" />
        <D.Content data-testid="booking-modal" onCloseAutoFocus={(e) => { e.preventDefault(); returnFocus(); }}
          className="fixed z-[61] inset-0 sm:inset-auto sm:left-1/2 sm:top-1/2 sm:-translate-x-1/2 sm:-translate-y-1/2 sm:w-[calc(100%-48px)] sm:max-w-[1120px] sm:max-h-[calc(100vh-32px)] overflow-y-auto overscroll-contain bg-paper sm:border sm:border-ink focus:outline-none data-[state=open]:animate-in data-[state=open]:fade-in-0 sm:data-[state=open]:zoom-in-95">
          <div className="sticky top-0 z-10 bg-paper flex items-start justify-between gap-6 px-5 sm:px-8 pt-5 sm:pt-7 pb-4 sm:pb-5 border-b border-rule">
            <div>
              <p className="kicker-accent">Discovery call</p>
              <D.Title className="display text-3xl sm:text-4xl mt-1" data-testid="booking-modal-title">Pick a time</D.Title>
              <D.Description className="mt-2 text-sm sm:text-base text-ink-2" data-testid="booking-modal-subtext">A 20-minute discovery call with a real person. No slides, no pitch deck.</D.Description>
            </div>
            <D.Close className="shrink-0 h-10 w-10 inline-flex items-center justify-center bg-ink text-paper hover:bg-vermilion transition-colors duration-200 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-vermilion"
              aria-label="Close" data-testid="booking-modal-close"><X size={18} /></D.Close>
          </div>
          <div className="px-1 sm:px-4 py-2 sm:py-4">{open && <Booker prefill={prefill} />}</div>
          <p className="px-5 sm:px-8 pt-2 pb-5 sm:pb-6 border-t border-rule font-mono text-[11px] uppercase tracking-[0.14em] text-ink-3" data-testid="booking-modal-footer">
            Times show in your time zone. You'll get a calendar invite by email.{" "}
            <a href="/faq" target="_blank" rel="noopener" className="link-u text-ink-2 normal-case tracking-normal text-xs" data-testid="booking-modal-faq-link">Questions first? Read the FAQ</a>
          </p>
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}
