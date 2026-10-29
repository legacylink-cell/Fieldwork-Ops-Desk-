import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { http } from "@/lib/api";

const AuthCtx = createContext(null);

export const AuthProvider = ({ children }) => {
  const [user, setUserState] = useState(null);
  const version = useRef(0);
  const setUser = useCallback((u) => { version.current += 1; setUserState(u); }, []);
  const check = useCallback(async () => {
    const v = version.current;
    let next;
    try { next = (await http.get("/auth/session")).data.user || false; } catch { next = false; }
    // A login/logout that happened meanwhile wins over this stale check.
    if (v === version.current) setUserState(next);
  }, []);
  useEffect(() => {
    // Returning from Google: AuthCallback exchanges the session first.
    if (window.location.hash?.includes("session_id=")) return;
    check();
  }, [check]);
  const logout = async () => {
    try { await http.post("/auth/logout"); } catch { /* cookie cleared anyway */ }
    setUser(false);
  };
  return <AuthCtx.Provider value={{ user, setUser, check, logout }}>{children}</AuthCtx.Provider>;
};

export const useAuth = () => useContext(AuthCtx);
export const homeFor = (u) => (u?.role === "admin" ? "/admin" : "/portal");
