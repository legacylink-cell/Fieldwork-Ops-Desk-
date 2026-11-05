import React from "react";
import ReactDOM from "react-dom/client";
import "@/index.css";
import App from "@/App";

// Preview dev server only: its pre-rendered markup stays hidden until the CSS above has been injected.
document.getElementById("fw-dev-hide")?.remove();

// www and bare domain serve the same app; keep visitors on the API's own host so sign-in and every call work.
const apiHost = new URL(process.env.REACT_APP_BACKEND_URL).hostname;
const here = window.location.hostname;
if (here !== apiHost && (here === `www.${apiHost}` || `www.${here}` === apiHost)) {
  window.location.replace(`${window.location.protocol}//${apiHost}${window.location.pathname}${window.location.search}${window.location.hash}`);
}

const el = document.getElementById("root");
const app = (
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
// Hydrate only when the pre-rendered HTML is for this exact path (a static host may serve the home file for unknown paths).
const path = window.location.pathname.length > 1 ? window.location.pathname.replace(/\/+$/, "") : "/";
if (el.dataset.route === path && el.firstElementChild) {
  ReactDOM.hydrateRoot(el, app);
} else {
  el.textContent = "";
  ReactDOM.createRoot(el).render(app);
  requestAnimationFrame(() => document.documentElement.classList.remove("fw-other"));
}
