import React from "react";
import ReactDOM from "react-dom/client";
import "@/index.css";
import App from "@/App";

// www and bare domain serve the same app; keep visitors on the API's own host so sign-in and every call work.
const apiHost = new URL(process.env.REACT_APP_BACKEND_URL).hostname;
const here = window.location.hostname;
if (here !== apiHost && (here === `www.${apiHost}` || `www.${here}` === apiHost)) {
  window.location.replace(`${window.location.protocol}//${apiHost}${window.location.pathname}${window.location.search}${window.location.hash}`);
}

const root = ReactDOM.createRoot(document.getElementById("root"));
root.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
