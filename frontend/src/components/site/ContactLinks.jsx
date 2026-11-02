import { Phone, Mail } from "lucide-react";
import { PHONE, LEGAL } from "@/lib/config";

// Tappable phone and email links, shared by the header, hero, footer, Contact page and homepage contact section.
export const PhoneLink = ({ testid, className = "", icon = true, iconOnly = false }) => (
  <a href={PHONE.href} className={`inline-flex items-center gap-2 ${className}`} data-testid={testid} aria-label={iconOnly ? `Call ${PHONE.display}` : undefined}>
    {(icon || iconOnly) && <Phone size={iconOnly ? 20 : 15} aria-hidden="true" />}{!iconOnly && PHONE.display}
  </a>
);

export const EmailLink = ({ testid, className = "", icon = true }) => (
  <a href={`mailto:${LEGAL.email}`} className={`inline-flex items-center gap-2 break-all ${className}`} data-testid={testid}>
    {icon && <Mail size={15} aria-hidden="true" />}{LEGAL.email}
  </a>
);
