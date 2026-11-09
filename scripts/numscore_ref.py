"""LLM-free Test proxy (diagnostic): per question, share of numbers in the teacher reference answer (excluding numbers
given in the question) that the run's answer states at the reference's precision. Reports mean, the J1 mean on the
same IDs and per-question r when a judge file exists, and paired diffs vs another run.
usage: numscore_ref.py <ref run> <runA> [<runB> ...]  (judge file judge_vs_ta0_test.jsonl if present)"""
import json, re, sys, statistics as st
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from g4g.packs import questions
NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
def nums(s):
    out = []
    for x in NUM.findall(s or ""):
        t = x.replace(",", "")
        try: out.append((float(t), len(t.split(".")[1]) if "." in t else 0))
        except ValueError: pass
    return out
Q = {q["ID"]: q for q in questions("Test")}
ref = Path(sys.argv[1]); R = {}
for p in (ref / "rec").glob("*.json"):
    r = json.loads(p.read_text(encoding="utf-8")); R[r["id"]] = r.get("answer") or ""
def run_scores(d):
    out, J = {}, {}
    jf = d / "judge_vs_ta0_test.jsonl"
    if jf.exists():
        J = {json.loads(l)["id"]: json.loads(l).get("score") for l in open(jf, encoding="utf-8")}
    for p in (d / "rec").glob("*.json"):
        r = json.loads(p.read_text(encoding="utf-8")); i = r["id"]
        if i not in Q or i not in R: continue
        qn = {v for v, _ in nums(Q[i]["Question"])}
        lab = [(v, k) for v, k in nums(R[i]) if v not in qn and abs(v) not in (2023, 2024, 2025, 2026)]
        if not lab: continue
        got = [v for v, _ in nums(r.get("answer"))]
        out[i] = sum(any(abs(g - v) <= 0.5 * 10 ** -k + 1e-9 for g in got) for v, k in lab) / len(lab)
    return out, J
base = None
for d in map(Path, sys.argv[2:]):
    s, J = run_scores(d)
    line = f"{d.name:22s} n={len(s):3d} num={st.mean(s.values()):.3f}"
    pj = [(s[i], J[i]) for i in s if J.get(i) is not None]
    if len(pj) > 20:
        a, b = zip(*pj); line += f" | J1 {st.mean(b):.3f} r={st.correlation(a, b):.2f} (n={len(pj)})"
    if base:
        com = [i for i in s if i in base]
        line += f" | vs first: {st.mean(s[i] - base[i] for i in com):+.3f} on n={len(com)}"
    else:
        base = s
    print(line)
