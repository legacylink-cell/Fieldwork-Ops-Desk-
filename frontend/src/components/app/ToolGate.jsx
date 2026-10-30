import { useEffect, useState } from "react";
import { http } from "@/lib/api";
import { ToolCard } from "@/pages/Billing";
import { VerifyGate, useUnverified } from "@/components/app/Trial";

const ON = ["active", "canceling", "trial", "included"];

export const ToolGate = ({ slug, children }) => {
  const [b, setB] = useState(null);
  const unverified = useUnverified();
  useEffect(() => { http.get("/billing").then(({ data }) => setB(data)).catch(() => setB({ tools: [] })); }, []);
  if (!b) return <p className="kicker mt-10">Loading…</p>;
  const t = b.tools.find((x) => x.slug === slug);
  if (t && ON.includes(t.status)) return children;
  if (unverified) return <VerifyGate testid={`${slug}-verify-gate`} />;
  return <div className="mt-10 max-w-xl border-t border-l border-ink" data-testid={`${slug}-locked`}>{t && <ToolCard t={t} />}</div>;
};

export const cur = (v, c = "USD") => (v === null || v === undefined ? "" : Number(v).toLocaleString("en-US", { style: "currency", currency: c }));

export const openPdf = async (url, testName) => {
  const { data } = await http.get(url, { responseType: "blob" });
  const href = URL.createObjectURL(new Blob([data], { type: "application/pdf" }));
  const a = document.createElement("a");
  a.href = href;
  a.target = "_blank";
  a.rel = "noopener";
  a.download = testName;
  a.click();
  setTimeout(() => URL.revokeObjectURL(href), 60000);
};
