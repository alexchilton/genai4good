"""Merge all Test labels into dev/labels/all.jsonl: dev/test_expected*.jsonl + dev/labels/part_*.jsonl.
A question labelled twice (cases split across parts) keeps the union of its elements (case-insensitive for strings).
Prints counts, duplicates and the IDs whose duplicate labels differ.
"""
import collections, glob, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
L, seen = {}, collections.Counter(); differ = []
for f in sorted(glob.glob(str(ROOT / "dev/test_expected*.jsonl"))) + sorted(glob.glob(str(ROOT / "dev/labels/part_*.jsonl"))):
    for l in open(f):
        r = json.loads(l); i = r["ID"]; seen[i] += 1; r.setdefault("confidence", "high")
        if i not in L: L[i] = r; continue
        old = L[i]
        if json.dumps(old["expected"]) != json.dumps(r["expected"]): differ.append(i[:8])
        keys = {str(e).lower() for e in old["expected"]}
        old["expected"] += [e for e in r["expected"] if str(e).lower() not in keys]
        if r["confidence"] == "low": old["confidence"] = "low"
import csv
case = {r["ID"]: r["Case_ID"] for r in csv.DictReader(open(ROOT / "data/raw/Test.csv"))}
for r in L.values(): r.setdefault("Case_ID", case[r["ID"]])
(ROOT / "dev/labels/all.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in L.values()))
c = collections.Counter(r["confidence"] for r in L.values())
print(f"dev/labels/all.jsonl: {len(L)} questions ({c['high']} high, {c['low']} low); labelled twice {sum(v > 1 for v in seen.values())}, differing {len(differ)} {differ}")
