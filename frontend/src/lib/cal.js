import { CAL_LINK } from "@/lib/config";

const NS = "fieldwork";
const ORIGIN = "https://app.cal.com";
const SRC = `${ORIGIN}/embed/embed.js`;
const UTM = "fieldwork-site";

export const CAL_UI = {
  theme: "light",
  hideEventTypeDetails: false,
  layout: "month_view",
  cssVarsPerTheme: {
    light: {
      "cal-brand": "#BF3A1D",
      "cal-brand-emphasis": "#A8321A",
      "cal-brand-text": "#FFFFFF",
      "cal-bg": "#F3EEE4",
      "cal-bg-muted": "#EBE4D6",
      "cal-bg-subtle": "#EBE4D6",
      "cal-bg-emphasis": "#E2D8C6",
      "cal-border": "rgba(20, 19, 18, 0.18)",
      "cal-border-subtle": "rgba(20, 19, 18, 0.12)",
      "cal-border-emphasis": "rgba(20, 19, 18, 0.35)",
      "cal-border-booker": "rgba(20, 19, 18, 0.18)",
      "cal-text": "#141312",
      "cal-text-default": "#141312",
      "cal-text-emphasis": "#141312",
      "cal-text-subtle": "#5C564E",
      "cal-text-muted": "#6A6258",
    },
  },
};

export const calUrl = ({ name, email } = {}) => {
  const u = new URL(`https://cal.com/${CAL_LINK}`);
  Object.entries({ name, email, utm_source: UTM }).forEach(([k, v]) => v && u.searchParams.set(k, v));
  return u.toString();
};

export const auditContact = () => {
  try { return JSON.parse(sessionStorage.getItem("fw-audit-contact")) || {}; } catch { return {}; }
};

let ready;
// Cal.com's official loader snippet, run on first use only.
const loadCal = () => {
  if (ready) return ready;
  ready = new Promise((resolve, reject) => {
    /* eslint-disable */
    (function (C, A, L) { let p = function (a, ar) { a.q.push(ar); }; let d = C.document; C.Cal = C.Cal || function () { let cal = C.Cal; let ar = arguments; if (!cal.loaded) { cal.ns = {}; cal.q = cal.q || []; d.head.appendChild(d.createElement("script")).src = A; cal.loaded = true; } if (ar[0] === L) { const api = function () { p(api, arguments); }; const namespace = ar[1]; api.q = api.q || []; if (typeof namespace === "string") { cal.ns[namespace] = cal.ns[namespace] || api; p(cal.ns[namespace], ar); p(cal, ["initNamespace", namespace]); } else p(cal, ar); return; } p(cal, ar); }; })(window, SRC, "init");
    /* eslint-enable */
    window.Cal("init", NS, { origin: ORIGIN });
    const s = document.querySelector(`script[src="${SRC}"]`);
    if (s) {
      s.addEventListener("load", () => resolve(window.Cal.ns[NS]));
      s.addEventListener("error", () => { ready = null; reject(new Error("Booking calendar failed to load")); });
    } else resolve(window.Cal.ns[NS]);
  });
  return ready;
};

export const mountCal = (el, { name, email } = {}) => loadCal().then((cal) => {
  const config = { layout: "month_view", theme: "light", utm_source: UTM, "metadata[utm_source]": UTM };
  if (name) config.name = name;
  if (email) config.email = email;
  cal("inline", { elementOrSelector: el, calLink: CAL_LINK, config });
  cal("ui", CAL_UI);
  return cal;
});
