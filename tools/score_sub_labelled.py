"""Score finished submission files against the hand-labelled Test rows. Prints TOTALS ONLY (no question, answer or label text).

    python3 tools/score_sub_labelled.py subs/a.md subs/archive/b.md ...
Same rule as src/run_answers.py (found(): every expected element must appear in the answer text; row score = share found).
This scores the FILE that would be uploaded, not a fresh run of its code.
"""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools")); from match import found2 as found      # format-tolerant, same for every file


def parse(path):
    S, cur = {}, None
    for l in open(path):
        m = re.match(r"^## ([0-9a-f]{8}-[0-9a-f-]{27})\s*$", l)
        if m: cur = m.group(1); S[cur] = ""; continue
        if cur: S[cur] += l
    return S


import collections
for lab in ["dev/labels/all.jsonl"]:
    rows = [json.loads(l) for l in open(ROOT / lab)]
    for f in sys.argv[1:]:
        S = parse(f); miss = 0; case = collections.defaultdict(list); dom_of = {}; flat = []
        for r in rows:
            t = S.get(r["ID"])
            if t is None: miss += 1; v = 0.0
            else: got = [found(e, t) for e in r["expected"]]; v = sum(got) / len(got)
            case[r["Case_ID"]].append(v); dom_of[r["Case_ID"]] = r["Domain"]; flat.append(v)
        dom = collections.defaultdict(list)
        for c, vs in case.items(): dom[dom_of[c]].append(sum(vs) / len(vs))
        dm = {d: sum(v) / len(v) for d, v in dom.items()}
        print(f"{f}: rows {sum(flat) / len(flat):.3f} | Zindi-shaped (case -> domain -> mean) {sum(dm.values()) / len(dm):.3f} | " + ", ".join(f"{d} {v:.3f}" for d, v in sorted(dm.items())) + f" | missing {miss}")
