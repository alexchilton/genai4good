"""Two full runs side by side (no model): labelled scores on both samples (tools/match.found2 on the answer text), the
mechanical metrics of dev/mine_run.py, and every changed answer for hand-reading.

    python dev/compare_runs.py A.jsonl B.jsonl [--show N]
"""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools")]
from match import found2

NUM = re.compile(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?(?!\w*_)")
LEAD = re.compile(r"(?:^|(?<=[.!?]\s))(Yes|No)\b[.,]", re.I)


def fl(t):
    out = []
    for x in NUM.findall(t or ""):
        try:
            v = float(x.replace(",", ""))
        except ValueError:
            continue
        if not re.fullmatch(r"(19|20)\d\d", x):
            out.append((v, len(x.split(".")[1]) if "." in x else 0))
    return out


def ev_ok(r):
    a = fl(r["answer"]); ev = r.get("evidence") or []
    if not a or not ev:
        return None
    have = [v for v, _ in fl(ev[0].split(" | ", 2)[-1])]
    return any(round(h, d) == round(v, d) or round(100 * h, d) == round(v, d) for v, d in a for h in have)


def load(p):
    return {json.loads(l)["id"]: json.loads(l) for l in open(p, encoding="utf8")}


A, B = load(sys.argv[1]), load(sys.argv[2])
labels = {}
for f, tag in (("dev/test_expected.jsonl", "old35"), ("dev/test_expected_2.jsonl", "fresh39")):
    for l in open(ROOT / f, encoding="utf8"):
        r = json.loads(l); labels[r["ID"]] = (tag, r["expected"] if isinstance(r["expected"], list) else [r["expected"]])
for tag in ("old35", "fresh39"):
    ids = [i for i, (t, _) in labels.items() if t == tag]
    sa = sum(sum(found2(e, A[i]["answer"]) for e in labels[i][1]) / len(labels[i][1]) for i in ids if i in A) / len(ids)
    sb = sum(sum(found2(e, B[i]["answer"]) for e in labels[i][1]) / len(labels[i][1]) for i in ids if i in B) / len(ids)
    moved = [(i[:8], [e for e in labels[i][1] if found2(e, A[i]["answer"])], [e for e in labels[i][1] if found2(e, B[i]["answer"])])
             for i in ids if i in A and i in B and [found2(e, A[i]["answer"]) for e in labels[i][1]] != [found2(e, B[i]["answer"]) for e in labels[i][1]]]
    print(f"{tag}: A {sa:.3f}  B {sb:.3f}  moved {moved}")
for name, f in (("evidence line 1 holds an answer number", lambda r: ev_ok(r) is True),
                ("evidence line 1 lacks every answer number", lambda r: ev_ok(r) is False),
                ("second Yes/No lead", lambda r: len(LEAD.findall(r["answer"])) > 1),
                ("answer bytes (sum)", None)):
    if f is None:
        print(f"{name}: A {sum(len(r['answer']) for r in A.values())}  B {sum(len(r['answer']) for r in B.values())}")
    else:
        print(f"{name}: A {sum(map(f, A.values()))}  B {sum(map(f, B.values()))}")
ch = [i for i in A if i in B and A[i]["answer"] != B[i]["answer"]]
ce = [i for i in A if i in B and (A[i].get("evidence") or [""])[0] != (B[i].get("evidence") or [""])[0]]
print(f"answers changed {len(ch)} of {len(A)}; first evidence line changed {len(ce)}")
n = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 0
for i in ch[:n]:
    print(f"\n### {i}\nA: {A[i]['answer'][:500]}\nB: {B[i]['answer'][:500]}")
