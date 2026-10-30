import { useEffect, useState } from "react";
import { http } from "@/lib/api";

export const usePricingRules = () => {
  const [rules, setRules] = useState(null);
  useEffect(() => { http.get("/tools/pricing-rules").then(({ data }) => setRules(data)).catch(() => {}); }, []);
  return rules;
};

export const bundleShort = (r) => (r ? `${r.bundle_percent}% off every monthly price once you run ${r.bundle_min} or more.` : "Run several tools and every monthly price is discounted.");
export const bundleRule = (r) => (r
  ? `Run ${r.bundle_min} or more tools and every monthly price is ${r.bundle_percent}% off. Setup fees are never discounted.`
  : "Run several tools and every monthly price is discounted. Setup fees are never discounted.");
