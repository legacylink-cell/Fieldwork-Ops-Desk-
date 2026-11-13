import { useEffect, useState } from "react";
import { http } from "@/lib/api";
import { preloaded } from "@/lib/preload";

export const usePricingRules = () => {
  const [rules, setRules] = useState(() => preloaded("/tools/pricing-rules") || null);
  useEffect(() => { http.get("/tools/pricing-rules").then(({ data }) => setRules(data)).catch(() => {}); }, []);
  return rules;
};

export const useToolCatalog = (fallback = null) => {
  const [tools, setTools] = useState(() => preloaded("/tools/catalog") || fallback);
  useEffect(() => { http.get("/tools/catalog").then(({ data }) => setTools(data)).catch(() => setTools((t) => t || [])); }, []);
  return tools;
};

export const bundleShort = (r) => (r ? `${r.bundle_percent}% off every monthly price once you run ${r.bundle_min} or more.` : "Run several tools and every monthly price is discounted.");
export const bundleRule = (r) => (r
  ? `Run ${r.bundle_min} or more tools and every monthly price is ${r.bundle_percent}% off. Done-for-you setup is never discounted.`
  : "Run several tools and every monthly price is discounted. Done-for-you setup is never discounted.");
