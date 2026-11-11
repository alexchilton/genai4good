"""Offline comparison of draft pickers on dev/kdraft_oracle.py logs (labelled rows, run_answers.found per element).

    python dev/kdraft_analyse.py logs/kd_*.jsonl
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import writer

ARGV = [a for a in sys.argv[1:] if not a.startswith("--")]


def found(expected, text):                       # run_answers.found (importing run_answers runs it)
    if isinstance(expected, str):
        return re.search(r"(?<![\w])" + re.escape(expected.lower()) + r"(?![\w])", text.lower()) is not None
    if expected == 0 and re.search(r"\b(no|none|zero|not any)\b", text, re.I):
        return True
    dec = len(str(expected).split(".")[1]) if "." in str(expected) else 0
    nums = [float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*(?:\.\d+)?", text)]
    return any(round(n, dec) == round(abs(float(expected)), dec) or round(n, dec) == round(float(expected), dec) for n in nums)


def score(r, t):
    return sum(found(e, t) for e in r["expected"]) / len(r["expected"])


def lead(t):
    m = re.match(r"\s*(yes|no)\b", t, re.I)
    return m.group(1).lower() if m else ""


def nums(t):
    return {round(float(x), 2) for x in writer._nums(t) if x not in ("-",)}


def jac(a, b):
    return len(a & b) / len(a | b) if a | b else 1.0


def mbr(cands):
    feats = [(nums(t), writer._content(t), lead(t)) for t in cands]
    def u(i):
        return sum(0.5 * jac(feats[i][0], feats[j][0]) + 0.3 * jac(feats[i][1], feats[j][1]) + 0.2 * (feats[i][2] == feats[j][2])
                   for j in range(len(cands)) if j != i)
    hard = lambda i: (not writer.REFUSE.search(cands[i]), not writer.wrong_order(cands[i]))
    return cands[max(range(len(cands)), key=lambda i: (hard(i), u(i), i))]


rows = [json.loads(l) for f in ARGV for l in open(f)]
tot = {k: 0.0 for k in ("shipped", "pick_K", "mbr_K", "oracle_pool2", "oracle_K", "oracle_all")}
n = 0
diff = []
for r in rows:
    if "pool" not in r:
        continue
    n += 1
    pool = r["pool"]                             # what the shipped pick saw (n=2 samples + feedback drafts + greedy)
    greedy = pool[-1]
    have = set(writer._nums(r["facts"])) & set(writer._nums(greedy))
    extra = [s["text"] for s in r["samples"] if s["ok"] and s["seed"] > 2 and have <= set(writer._nums(s["text"]))]
    big = extra + pool
    allc = big + [s["text"] for s in r["samples"] if not s["ok"] and s["text"]]
    v = r.get("verdict") or ""
    fin = lambda t: t if not v or t.lower().startswith(v.lower()) else f"{v}. {t}"
    sc = {"shipped": score(r, r["answer"]),
          "pick_K": score(r, fin(writer.pick_draft(big, r["facts"], log=lambda *_: None))),
          "mbr_K": score(r, fin(mbr(big))),
          "oracle_pool2": max(score(r, fin(t)) for t in pool),
          "oracle_K": max(score(r, fin(t)) for t in big),
          "oracle_all": max(score(r, fin(t)) for t in allc)}
    for k in tot:
        tot[k] += sc[k]
    if sc["mbr_K"] != sc["shipped"] or sc["oracle_K"] > sc["shipped"]:
        diff.append((r["ID"][:8], {k: round(x, 2) for k, x in sc.items()}, len(big)))
print(f"rows with a pool: {n} of {len(rows)}")
for k, x in tot.items():
    print(f"{k:13s} {x / max(n, 1):.3f}")
for d in diff:
    print(*d)
