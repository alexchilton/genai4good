"""Structural diff of a submission vs SampleSubmission.md (headings, ID set/order, section markers, odd chars, sizes)."""
import re, sys, collections
sub, samp = open(sys.argv[1], encoding="utf-8").read(), open(sys.argv[2], encoding="utf-8-sig").read()
def info(t):
    ids = re.findall(r"^## (\S+)\s*$", t, re.M)
    return {"bytes": len(t.encode()), "first_line": t.splitlines()[0][:60], "n_ids": len(ids), "uniq": len(set(ids)),
            "h1": len(re.findall(r"^# ", t, re.M)), "h3_evidence": len(re.findall(r"^### Evidence\s*$", t, re.M)),
            "other_h": collections.Counter(re.findall(r"^(#+ ?\S*)", t, re.M)).most_common(6),
            "crlf": "\r\n" in t, "nonascii": len(re.findall(r"[^\x00-\x7f]", t)), "pipes_per_ev": None, "ids": ids}
a, b = info(sub), info(samp)
for k in a:
    if k != "ids": print(f"{k:12s} sub={a[k]!s:60.60s} sample={b[k]!s:.60s}")
print("same ID order:", a["ids"] == b["ids"], "| missing:", len(set(b["ids"]) - set(a["ids"])), "| extra:", len(set(a["ids"]) - set(b["ids"])))
blocks = re.split(r"^## ", sub, flags=re.M)[1:]
bad = [x.split("\n")[0] for x in blocks if "### Evidence" not in x]
print("blocks without ### Evidence:", len(bad), bad[:3])
evl = [l for l in sub.splitlines() if l.startswith("- ")]
print("evidence lines", len(evl), "| without 2 pipes:", sum(l.count("|") < 2 for l in evl), "| longest answer chars:",
      max(len(x) for x in blocks))
