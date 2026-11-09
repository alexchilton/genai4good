"""Run the pipeline on synthetic set 2 and score each answer: every expected number at its decimals, and for yes/no
families the opening verdict word. Prints a family x split table; the dev / held-out gap is the over-specialisation.

    python -u run_synth2.py <src dir> <out.jsonl> [dev|held|both]
"""
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, sys.argv[1])
import pandas as pd
import catalog

_orig = catalog.manifest


def manifest():
    m = _orig().reset_index()
    s = pd.read_csv(HERE / "manifest.csv", keep_default_na=False)
    s["File"] = [str(HERE / "files" / Path(f).name) for f in s.File]
    return pd.concat([m, s], ignore_index=True).set_index("Source_ID")


catalog.manifest = manifest
import tools
tools.manifest = manifest; tools._m.cache_clear()
import agent


def found(expected, text):
    if isinstance(expected, str):
        return re.search(r"(?<![\w])" + re.escape(expected.lower()) + r"(?![\w])", text.lower()) is not None
    dec = len(str(expected).split(".")[1]) if "." in str(expected) else 0
    nums = [float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*(?:\.\d+)?", text)]
    return any(round(n, dec) == round(abs(float(expected)), dec) or round(n, dec) == round(float(expected), dec) for n in nums)


splits = {"dev": ["dev"], "held": ["held"], "both": ["dev", "held"]}[sys.argv[3] if len(sys.argv) > 3 else "both"]
m = manifest(); out = open(sys.argv[2], "w")
for sp in splits:
    for r in (json.loads(l) for l in open(HERE / f"{sp}.jsonl")):
        t = time.time()
        a = agent.answer(r, m, log=lambda *_: None)
        nums = [found(e, a["answer"]) for e in r["expected"]]
        first = (re.match(r"\W*(\w+)", a["answer"]) or [None, ""])[1].lower()
        v_ok = (first == r["verdict"].lower()) if r["verdict"] else None
        rec = dict(ID=r["ID"], split=sp, family=r["family"], wording=r["wording"], town=r["town"], numbers=sum(nums) / len(nums),
                   verdict_ok=v_ok, answer=a["answer"], facts=str(a.get("facts"))[:3000], evidence=a.get("evidence", [])[:3],
                   calls=a.get("calls"), tokens=a.get("tokens"), seconds=round(time.time() - t, 1))
        out.write(json.dumps(rec) + "\n"); out.flush()
        print(f"{r['ID']} {r['family']:15s} w{r['wording']} num {rec['numbers']:.2f} verdict {v_ok} | {a['answer'][:160]}", flush=True)
out.close()
R = pd.read_json(sys.argv[2], lines=True)
R["score"] = R.apply(lambda x: x.numbers if x.verdict_ok is None or pd.isna(x.verdict_ok) else (0.5 * x.numbers + 0.5 * float(x.verdict_ok)), axis=1)
print(R.pivot_table(index="family", columns="split", values="score", aggfunc="mean").round(3).to_string())
print(R.groupby("split").score.mean().round(3).to_string())
