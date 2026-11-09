"""Paired per-main-format diff of two runs on Test (main = largest non-guide file). usage: by_format.py runs/A runs/B [judge]"""
import json, sys
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from g4g.packs import questions, pack
a, b = Path(sys.argv[1]), Path(sys.argv[2]); jf = sys.argv[3] if len(sys.argv) > 3 else "judge_vs_ta0_test.jsonl"
ld = lambda r: {json.loads(l)["id"]: json.loads(l).get("score") for l in open(r / jf, encoding="utf-8")}
A, B = ld(a), ld(b)
fm = {}
for q in questions("Test"):
    s = [x for x in pack(q["Source_IDs"]) if x.ext not in ("md", "txt") or True]
    s = [x for x in s if not x.name.lower().endswith(("guide.md", "guide.txt", "readme.md", "readme.txt", "metadata.json"))] or s
    fm[q["ID"]] = max(s, key=lambda x: x.path.stat().st_size if x.path.exists() else 0).ext
d = defaultdict(list)
for i in A:
    if i in B and A[i] is not None and B[i] is not None:
        d[fm.get(i, "?")].append(B[i] - A[i])
for k, v in sorted(d.items(), key=lambda kv: -len(kv[1])):
    print(f"{k:8s} n={len(v):3d}  B-A={sum(v)/len(v):+.3f}  W/L {sum(x>0 for x in v)}/{sum(x<0 for x in v)}")
