import axios from "axios";

export const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
export const http = axios.create({ baseURL: API, timeout: 95000, withCredentials: true });

// First-party browser id: links anonymous audit and demo attempts to a lead once the same browser gives an email.
const browserId = () => {
  try {
    let b = localStorage.getItem("fw-bid");
    if (!b) { b = (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`).replace(/[^A-Za-z0-9_-]/g, ""); localStorage.setItem("fw-bid", b); }
    return b;
  } catch { return null; }
};
http.interceptors.request.use((cfg) => {
  const b = browserId();
  if (b) cfg.headers["X-Fw-Browser"] = b;
  return cfg;
});

const NO_REFRESH = /\/auth\/(login|register|refresh|logout|forgot|reset)/;
let refreshing = null;
http.interceptors.response.use(
  (r) => r,
  async (err) => {
    const cfg = err.config;
    if (err.response?.status === 401 && cfg && !cfg._retry && !NO_REFRESH.test(cfg.url || "")) {
      cfg._retry = true;
      try {
        refreshing = refreshing || http.post("/auth/refresh");
        await refreshing;
      } catch {
        refreshing = null;
        return Promise.reject(err);
      }
      refreshing = null;
      return http(cfg);
    }
    return Promise.reject(err);
  },
);

export const SEND_FAIL = "We couldn't send the email right now. Try again in a minute.";
export const NET_FAIL = "We couldn't reach Fieldwork. Check your connection and try again. If it keeps happening, email hello@fieldworkopsdesk.com.";

export function errText(e, fallback = "Something went wrong. Try again.") {
  if (e && !e.response && (e.request || e.code === "ERR_NETWORK" || e.code === "ECONNABORTED")) return NET_FAIL;
  const d = e?.response?.data?.detail;
  const st = e?.response?.status;
  if (!d) {
    if (st === 429) return SEND_FAIL;
    if (st >= 500) return `Something on our side failed (error ${st}). Try again in a minute. If it keeps happening, email hello@fieldworkopsdesk.com.`;
    return fallback;
  }
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((x) => x?.msg || "").filter(Boolean).join(" ") || fallback;
  if (d.errors) return Object.values(d.errors).join(" ");
  return d.msg || fallback;
}

export const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$/;
export const EMAIL_ERROR = "Enter a valid email so we can save your report";
export const LLM_ERROR = "Your report is taking longer than usual. Try again";

export const money = (n) => `$${Math.round(n).toLocaleString("en-US")}`;
export const money2 = (n) => `$${Number(n).toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`;
export const num = (n, d = 1) => Number(n).toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: d });
export const fmtDate = (iso) => (iso ? new Date(iso.length === 10 ? `${iso}T12:00:00` : iso).toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" }) : "-");
export const fmtMonth = (m) => new Date(`${m}-01T12:00:00`).toLocaleDateString("en-US", { month: "short", year: "2-digit" });
