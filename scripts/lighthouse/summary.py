import glob
import json
import os
import sys

d = sys.argv[1]
fails = {}
print(f"{'page':16} {'mode':8} perf a11y bp seo")
for f in sorted(glob.glob(f"{d}/*.json")):
    r = json.load(open(f))
    name, mode = os.path.basename(f)[:-5].rsplit(".", 1)
    c = r["categories"]
    s = [round((c[k]["score"] or 0) * 100) for k in ("performance", "accessibility", "best-practices", "seo")]
    print(f"{name:16} {mode:8} {s[0]:4} {s[1]:4} {s[2]:3} {s[3]:3}")
    for k in ("accessibility", "best-practices", "seo"):
        for ref in c[k]["auditRefs"]:
            a = r["audits"][ref["id"]]
            if a.get("score") is not None and a["score"] < 1 and ref.get("weight", 0) > 0:
                fails.setdefault(ref["id"], set()).add(name)
for k, v in fails.items():
    print("FAIL", k, sorted(v))
