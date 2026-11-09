"""Rescore a synth2 run against the current dev/held expected values (no model calls)."""
import json, re, sys
import pandas as pd
sys.argv += []
from importlib.util import spec_from_file_location
def found(expected, text):
    if isinstance(expected, str):
        return re.search(r"(?<![\w])" + re.escape(expected.lower()) + r"(?![\w])", text.lower()) is not None
    dec = len(str(expected).split(".")[1]) if "." in str(expected) else 0
    nums = [float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*(?:\.\d+)?", text)]
    return any(round(n, dec) == round(abs(float(expected)), dec) or round(n, dec) == round(float(expected), dec) for n in nums)
E = {}
for sp in ("dev", "held"):
    for l in open(f"{sp}.jsonl"):
        r = json.loads(l); E[r["ID"]] = r
R = pd.read_json(sys.argv[1], lines=True)
R["numbers"] = [sum(found(e, a) for e in E[i]["expected"]) / len(E[i]["expected"]) for i, a in zip(R.ID, R.answer)]
R["score"] = R.apply(lambda x: x.numbers if x.verdict_ok is None or pd.isna(x.verdict_ok) else (0.5 * x.numbers + 0.5 * float(x.verdict_ok)), axis=1)
print(R.pivot_table(index="family", columns="split", values="score", aggfunc="mean").round(3).to_string())
print(R.groupby("split").score.mean().round(3).to_string())
