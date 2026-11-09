"""Paired comparison of two judged runs on common IDs: mean difference, W/L, case-bootstrap 95 % CI; optional subset.
usage: python -I scripts/paired.py runs/A runs/B [--judge judge_vs_ta0_test.jsonl] [--split Test]
       [--exclude-ids runs/d1/test_diag150.jsonl] [--only-ids file]"""
import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "src"))
from g4g.packs import questions  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("a"); ap.add_argument("b")
ap.add_argument("--judge", default="judge_vs_ta0_test.jsonl")
ap.add_argument("--split", default="Test")
ap.add_argument("--exclude-ids", default="")
ap.add_argument("--only-ids", default="")
a = ap.parse_args()


def ids_of(f):
    if not f:
        return None
    txt = Path(f).read_text(encoding="utf-8")
    return {json.loads(l)["ID"] for l in txt.splitlines() if l.strip()} if f.endswith(".jsonl") else set(txt.split())


def load(run):
    out = {}
    for l in (Path(run) / a.judge).read_text(encoding="utf-8").splitlines():
        d = json.loads(l)
        if d.get("score") is not None:
            out[d["id"]] = d["score"]
    return out


qs = {q["ID"]: q for q in questions(a.split)}
A, B = load(a.a), load(a.b)
common = set(A) & set(B) & set(qs)
ex, only = ids_of(a.exclude_ids), ids_of(a.only_ids)
if ex:
    common -= ex
if only is not None:
    common &= only
case = defaultdict(list)
for i in common:
    case[qs[i]["Case_ID"]].append(A[i] - B[i])
diffs = [A[i] - B[i] for i in common]
n = len(diffs)
if not n:
    sys.exit("no common judged ids")
w = sum(d > 0 for d in diffs); l_ = sum(d < 0 for d in diffs)
keys = list(case)
rng = random.Random(0)
boots = []
for _ in range(2000):
    s = [x for k in (rng.choice(keys) for _ in keys) for x in case[k]]
    boots.append(sum(s) / len(s))
boots.sort()
ma = sum(A[i] for i in common) / n; mb = sum(B[i] for i in common) / n
print(f"n={n} cases={len(keys)}  A={ma:.3f} B={mb:.3f}  diff={ma - mb:+.3f}  CI95 [{boots[50]:+.3f}, {boots[1949]:+.3f}]"
      f"  W/L {w}/{l_}  changed {sum(d != 0 for d in diffs)}")
