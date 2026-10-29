import { Navigate, useLocation } from "react-router-dom";
import { useAuth, homeFor } from "@/context/AuthContext";

export const RequireRole = ({ role, children }) => {
  const { user } = useAuth();
  const loc = useLocation();
  if (user === null) return <div className="wrap py-24 kicker" data-testid="auth-checking">Checking your session…</div>;
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(loc.pathname + loc.search)}`} replace />;
  if (user.role !== role) return <Navigate to={homeFor(user)} replace />;
  return children;
};
