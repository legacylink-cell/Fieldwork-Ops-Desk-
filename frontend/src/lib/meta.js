import { useEffect, useState } from "react";
import { http } from "@/lib/api";

let cached;
let pending;

// true in preview, false in production, undefined while loading.
export const useTestTools = () => {
  const [v, setV] = useState(cached);
  useEffect(() => {
    if (cached !== undefined) return;
    pending = pending || http.get("/meta").then(({ data }) => { cached = !!data.test_tools; return cached; }).catch(() => false);
    pending.then(setV);
  }, []);
  return v;
};
