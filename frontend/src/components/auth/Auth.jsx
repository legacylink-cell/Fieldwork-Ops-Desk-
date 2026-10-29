import { useEffect, useRef } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { http, API } from "@/lib/api";
import { useAuth, homeFor } from "@/context/AuthContext";

export const GOOGLE_PENDING = "fw_google_pending";
export const NEXT_KEY = "fw_next";

export const startGoogle = async (next) => {
  if (next) sessionStorage.setItem(NEXT_KEY, next); else sessionStorage.removeItem(NEXT_KEY);
  const mode = await http.get("/auth/google/config").then(({ data }) => data.mode).catch(() => "managed");
  if (mode === "direct") {
    sessionStorage.removeItem(NEXT_KEY);
    window.location.href = `${API}/auth/google/start${next ? `?next=${encodeURIComponent(next)}` : ""}`;
    return;
  }
  sessionStorage.setItem(GOOGLE_PENDING, "1");
  // REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
  const redirectUrl = window.location.origin + "/portal";
  window.location.href = `https://auth.emergentagent.com/?redirect=${encodeURIComponent(redirectUrl)}`;
};

export const AuthCallback = () => {
  const nav = useNavigate();
  const { setUser } = useAuth();
  const done = useRef(false);
  useEffect(() => {
    if (done.current) return;
    done.current = true;
    const sid = new URLSearchParams(window.location.hash.slice(1)).get("session_id");
    const next = sessionStorage.getItem(NEXT_KEY);
    sessionStorage.removeItem(NEXT_KEY);
    sessionStorage.removeItem(GOOGLE_PENDING);
    http.post("/auth/google/session", { session_id: sid })
      .then(({ data }) => {
        setUser(data.user);
        nav(next || homeFor(data.user), { replace: true, state: { user: data.user } });
      })
      .catch(() => {
        setUser(false);
        nav("/login?error=google", { replace: true });
      });
  }, [nav, setUser]);
  return <div className="wrap py-24 kicker" data-testid="auth-callback">Signing you in…</div>;
};

export const RequireRole = ({ role, children }) => {
  const { user } = useAuth();
  const loc = useLocation();
  if (user === null) return <div className="wrap py-24 kicker" data-testid="auth-checking">Checking your session…</div>;
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(loc.pathname + loc.search)}`} replace />;
  if (user.role !== role) return <Navigate to={homeFor(user)} replace />;
  return children;
};
