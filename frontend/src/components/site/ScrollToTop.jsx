import { useEffect, useLayoutEffect, useRef } from "react";
import { useLocation, useNavigationType } from "react-router-dom";

const saved = new Map();
const top = () => window.scrollTo({ top: 0, left: 0, behavior: "instant" });

// New page: start at the top. Back/Forward: restore where you were. Hash links and query-only updates are left alone.
export const ScrollToTop = () => {
  const { pathname, hash, key } = useLocation();
  const nav = useNavigationType();
  const prev = useRef({ pathname, key });

  useEffect(() => {
    if ("scrollRestoration" in window.history) window.history.scrollRestoration = "manual";
    const save = () => saved.set(prev.current.key, window.scrollY);
    window.addEventListener("scroll", save, { passive: true });
    return () => window.removeEventListener("scroll", save);
  }, []);

  useLayoutEffect(() => {
    const was = prev.current;
    prev.current = { pathname, key };
    if (was.pathname === pathname && nav !== "POP") return;
    if (nav === "POP") {
      const y = saved.get(key);
      if (y === undefined) return;
      let tries = 0;
      const restore = () => {
        window.scrollTo({ top: y, left: 0, behavior: "instant" });
        if (Math.abs(window.scrollY - y) > 2 && tries++ < 20) setTimeout(restore, 50);
      };
      restore();
      return;
    }
    if (!hash) top();
  }, [pathname, hash, key, nav]);

  return null;
};
