// Public data baked into pre-rendered pages at build time; components start from it, then refresh after load.
const store = () => (typeof window !== "undefined" ? window.__FW_DATA__ : globalThis.__FW_DATA__) || {};
export const preloaded = (key) => store()[key];
export const PRELOAD_KEYS = ["/tools/catalog", "/tools/pricing-rules", "/catalog"];
