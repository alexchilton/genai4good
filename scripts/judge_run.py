"""Judge a run against references. Train: the published references. Otherwise: --ref <run dir> (diagnostic only).

usage: python -I scripts/judge_run.py --run runs/ta0_train --split Train [--ref runs/X] [--workers 16]
Writes <run>/judge[_vs_<ref>].jsonl and prints the per-domain table, LB-weighted (case -> domain -> mean of domains).
"""
import argparse
import concurrent.futures as cf
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "src"))
from g4g import judge as J  # noqa: E402
from g4g.packs import questions  # noqa: E402
from g4g.teacher import Teacher  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--run", required=True)
ap.add_argument("--split", default="Train")
ap.add_argument("--ref", default="")
ap.add_argument("--workers", type=int, default=16)
ap.add_argument("--tag", default="")
ap.add_argument("--judge-model", default="teacher", help="teacher | fl:<hf model> (second judge family)")
ap.add_argument("--ids-file", default="", help="judge only these IDs (one per line)")
ap.add_argument("--seed-from", default="", help="copy this run's existing judge file (same mode) into the content cache, then exit")
a = ap.parse_args()

run = Path(a.run)
qs = {q["ID"]: q for q in questions(a.split)}
recs = {}
for p in (run / "rec").glob("*.json"):
    r = json.loads(p.read_text(encoding="utf-8"))
    recs[r["id"]] = r
refs = {}
if a.ref:
    for p in (Path(a.ref) / "rec").glob("*.json"):
        r = json.loads(p.read_text(encoding="utf-8"))
        if r.get("status") == "ok" and r.get("answer"):
            refs[r["id"]] = (r["answer"], r["evidence"])
else:
    refs = {i: (q["Answer"], q["Evidence"]) for i, q in qs.items() if q.get("Answer")}
ids = [i for i in recs if i in refs]
if a.ids_file:
    keep = set(open(a.ids_file).read().split())
    ids = [i for i in ids if i in keep]
name = "judge" + (f"_vs_{Path(a.ref).name}" if a.ref else "") + (f"_{a.tag}" if a.tag else "") + ".jsonl"
outp = run / name
done = {}
if outp.exists():
    for l in outp.read_text(encoding="utf-8").splitlines():
        d = json.loads(l)
        if d.get("score") is not None:
            done[d["id"]] = d
from g4g import llm  # noqa: E402
t = llm.make(a.judge_model) if a.judge_model != "teacher" else Teacher()


import hashlib, threading  # noqa: E401,E402
# Content cache shared by all runs: an identical (judge mode, question, reference, answer, evidence) is never judged
# (paid for) twice. Mode = model + thinking setting, so judges are never mixed.
MODE = f"{getattr(t, 'model', a.judge_model)}|{json.dumps(getattr(t, 'extra', {}).get('thinking'))}"
CACHE = Path("runs") / f"judge_cache_{hashlib.sha1(MODE.encode()).hexdigest()[:10]}.jsonl"
cache, clock = {}, threading.Lock()
if CACHE.exists():
    for l in CACHE.read_text(encoding="utf-8").splitlines():
        try:
            c = json.loads(l); cache[c["key"]] = c["d"]
        except Exception:
            pass


def ckey(i):
    r = recs[i]
    ev = r.get("evidence") or []
    s = json.dumps([MODE, i, refs[i][0], refs[i][1], r.get("answer", ""), ev], ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(s.encode()).hexdigest()


def one(i):
    r = recs[i]
    ev = r.get("evidence") or []
    k0 = ckey(i)
    if k0 in cache:
        d = dict(cache[k0]); d["id"] = i; d["cached"] = True
        return d
    d = {"elements": [], "score": None, "error": "not run"}
    for k in range(3):
        try:
            d = J.judge(t, qs[i], refs[i][0], refs[i][1], r.get("answer", ""), ev)
        except Exception as e:
            d = {"elements": [], "score": None, "error": f"{type(e).__name__}: {e}"[:200]}
        if d.get("score") is not None:
            break
    d["id"] = i
    if d.get("score") is not None:
        with clock:
            cache[k0] = d
            with open(CACHE, "a", encoding="utf-8") as fc:
                fc.write(json.dumps({"key": k0, "d": d}, ensure_ascii=False) + "\n")
    return d


if a.seed_from:                                   # copy existing judgments of THIS run (same judge mode!) into the cache
    n = 0
    with open(CACHE, "a", encoding="utf-8") as fc:
        for l in open(run / a.seed_from, encoding="utf-8"):
            d = json.loads(l); i = d.get("id")
            if d.get("score") is not None and i in recs and i in refs and ckey(i) not in cache:
                cache[ckey(i)] = d; n += 1
                fc.write(json.dumps({"key": ckey(i), "d": d}, ensure_ascii=False) + "\n")
    print(f"seeded {n} judgments from {run / a.seed_from} into {CACHE.name}")
    sys.exit(0)

todo = sorted(i for i in ids if i not in done)    # fixed order: arms judged one after another share prompt prefixes
with cf.ThreadPoolExecutor(a.workers) as ex, open(outp, "a", encoding="utf-8") as fo:
    for d in ex.map(one, todo):
        done[d["id"]] = d
        fo.write(json.dumps(d, ensure_ascii=False) + "\n"); fo.flush()
print(f"  cache: {sum(1 for i in todo if done.get(i, {}).get('cached'))}/{len(todo)} reused ({CACHE.name})")

# LB-style aggregation over judged questions: question -> case mean -> domain mean -> mean of domains
case = defaultdict(list); dom_of = {}
for i, d in done.items():
    if d.get("score") is None:
        continue
    q = qs[i]; case[q["Case_ID"]].append(d["score"]); dom_of[q["Case_ID"]] = q["Domain"]
dom = defaultdict(list)
for c, v in case.items():
    dom[dom_of[c]].append(sum(v) / len(v))
print(f"judged {sum(len(v) for v in case.values())}/{len(ids)}  ({outp.name})")
for k, v in sorted(dom.items()):
    print(f"  {k:18s} cases={len(v):3d} score={sum(v) / len(v):.4f}")
if dom:
    print(f"  LB-weighted: {sum(sum(v) / len(v) for v in dom.values()) / len(dom):.4f}")
if hasattr(t, "status"):
    st_ = t.status()
    print(f"  judge usage: {st_['calls']} calls, {st_['prompt_tokens']} prompt + {st_['completion_tokens']} "
          f"completion tokens, est. cost ${st_['cost']:.3f}")
