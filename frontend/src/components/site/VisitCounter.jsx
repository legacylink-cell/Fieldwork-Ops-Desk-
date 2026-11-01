import { useEffect, useRef } from "react";
import { useLocation } from "react-router-dom";
import { API } from "@/lib/api";

const PRIVATE = /^\/(admin|portal|login|register|signup|reset-password|verify|forgot)(\/|$)/;

// Cookie-less page-load counter: sends only the path. The server keeps a daily number per page section.
export const VisitCounter = () => {
  const { pathname } = useLocation();
  const last = useRef(null);
  useEffect(() => {
    if (last.current === pathname || PRIVATE.test(pathname)) return;
    last.current = pathname;
    fetch(`${API}/visit`, { method: "POST", keepalive: true, credentials: "include", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path: pathname }) }).catch(() => {});
  }, [pathname]);
  return null;
};
