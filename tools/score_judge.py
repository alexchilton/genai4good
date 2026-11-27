"""Score the blind judge's grades (dev/labels/judge/out_*.jsonl) with the published Zindi rule and unblind them.

    python3 tools/score_judge.py
Element = 0.8 c + 0.2 c e; question = mean element; mean within case, then domain, three domains equal.
Prints TOTALS ONLY. Also prints the paired difference of every file against m10_final (the board file) with a
bootstrap interval over cases, and how many rows the judge left out.
"""
import collections, glob, json, random
from pathlib import Path
J = Path(__file__).resolve().parents[1] / "dev/labels/judge"
key = json.load(open(J / "key.json"))
lab = {json.loads(l)["ID"]: json.loads(l) for l in open(J.parent / "all.jsonl")}
q = collections.defaultdict(dict); ce = collections.defaultdict(lambda: [0.0, 0.0, 0]); bad = 0
for f in sorted(glob.glob(str(J / "out_*.jsonl"))):
    for l in open(f):
        g = json.loads(l); n = len(lab[g["ID"]]["expected"])
        for L, name in key[g["ID"]].items():
            c, e = g[L]["c"], g[L]["e"]
            if len(c) != n or len(e) != n: bad += 1; continue
            q[name][g["ID"]] = sum(.8 * a + .2 * a * b for a, b in zip(c, e)) / n
            ce[name][0] += sum(c) / n; ce[name][1] += sum(e) / n; ce[name][2] += 1


def zindi(s, cases=None):
    case = collections.defaultdict(list)
    for i, v in s.items():
        if cases is None or lab[i]["Case_ID"] in cases: case[lab[i]["Case_ID"]].append(v)
    dom = collections.defaultdict(list)
    for c, vs in case.items(): dom[lab[next(i for i in s if lab[i]["Case_ID"] == c)]["Domain"]].append(sum(vs) / len(vs))
    dm = {d: sum(v) / len(v) for d, v in dom.items()}
    return sum(dm.values()) / len(dm), dm


common = set.intersection(*(set(v) for v in q.values()))
print(f"graded rows per file: { {k: len(v) for k, v in q.items()} } | rows graded for all files {len(common)} | malformed {bad}")
for name in sorted(q, key=lambda k: -zindi({i: q[k][i] for i in common})[0]):
    z, dm = zindi({i: q[name][i] for i in common}); n = ce[name][2]
    print(f"{name:8s} judge {z:.3f} | " + ", ".join(f"{d} {v:.3f}" for d, v in sorted(dm.items())) + f" | mean c {ce[name][0] / n:.3f} e {ce[name][1] / n:.3f}")
cases = sorted({lab[i]["Case_ID"] for i in common}); rng = random.Random(0)
if "m10" in q:
    for name in q:
        if name == "m10": continue
        d0 = zindi({i: q[name][i] for i in common})[0] - zindi({i: q["m10"][i] for i in common})[0]; bs = []
        for _ in range(300):                                   # resample cases, compare row means on the drawn rows
            s = collections.Counter(rng.choice(cases) for _ in cases); ids = [i for i in common for _ in range(s[lab[i]["Case_ID"]])]
            bs.append(sum(q[name][i] - q["m10"][i] for i in ids) / len(ids))
        bs.sort()
        print(f"{name:8s} minus m10: {d0:+.3f} (row-mean bootstrap 90% {bs[15]:+.3f} .. {bs[284]:+.3f})")
