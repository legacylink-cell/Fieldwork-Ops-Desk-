import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { http, errText } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";

export default function VerifyEmail() {
  const [params] = useSearchParams();
  const { user } = useAuth();
  const [state, setState] = useState({ busy: true });
  const ran = useRef(false);
  useEffect(() => {
    if (ran.current) return;
    ran.current = true;
    http.post("/auth/verify", { token: params.get("token") || "" })
      .then(({ data }) => setState({ ok: true, msg: data.message }))
      .catch((e) => setState({ ok: false, msg: errText(e) }));
  }, [params]);
  return (
    <section className="wrap py-20 sm:py-28 max-w-3xl" data-testid="verify-email-page">
      <p className="kicker"><span className="text-vermilion">Account</span> &nbsp;/&nbsp; Verify your email</p>
      {state.busy ? <p className="display text-4xl mt-6" data-testid="verify-email-loading">Checking your link…</p> : (
        <>
          <h1 className="display text-4xl sm:text-5xl lg:text-6xl mt-6" data-testid="verify-email-title">{state.ok ? "You're in." : "Almost there."}</h1>
          <p className={`mt-6 text-lg ${state.ok ? "" : "border-l-2 border-vermilion pl-4"}`} data-testid="verify-email-message">{state.msg}</p>
          <Link to={user ? "/portal" : "/login?next=/portal"} className="btn-accent mt-10 inline-flex" data-testid="verify-email-continue">
            {user ? "Go to portal" : "Sign in"}
          </Link>
        </>
      )}
    </section>
  );
}
