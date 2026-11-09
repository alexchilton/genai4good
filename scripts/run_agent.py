"""Run the code agent over a split. Resumable (skips IDs with a finished record).

usage (from the repo root):
  G4G_RAW=data/raw G4G_CACHE=cache .venv-tools/bin/python -I scripts/run_agent.py --split Train --model teacher \
      --out runs/ta0_train --workers 9 [--ids a,b] [--limit N] [--max-turns 14] [--max-calls 15 --max-gen 12000]
"""
import argparse
import concurrent.futures as cf
import json
import os
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "src"))
from g4g import llm  # noqa: E402
from g4g.agent_code import solve, solve_best  # noqa: E402
from g4g.packs import pack, questions  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--split", default="Train")
ap.add_argument("--model", default="teacher")
ap.add_argument("--out", required=True)
ap.add_argument("--workers", type=int, default=8)
ap.add_argument("--ids", default="")
ap.add_argument("--domain", default="")
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--max-turns", type=int, default=14)
ap.add_argument("--max-calls", type=int, default=99)
ap.add_argument("--max-gen", type=int, default=10**9)
ap.add_argument("--call-tokens", type=int, default=16000)
ap.add_argument("--exec-timeout", type=float, default=180)
ap.add_argument("--dossier-chars", type=int, default=120000)
ap.add_argument("--max-out", type=int, default=8000)
ap.add_argument("--temperature", type=float, default=0.0)
ap.add_argument("--prefill-repair", action="store_true", help="H4: prefill a code fence after a no-action reply (vLLM only)")
ap.add_argument("--refusal-repair", action="store_true", help="H5: reject one access-refusal final with per-format helpers")
ap.add_argument("--contract", action="store_true", help="X1: token-aware final, number check, code-built evidence")
ap.add_argument("--premise", action="store_true", help="X2: code-run find() on quoted numbers before call 1")
ap.add_argument("--preload", action="store_true", help="X6: code preloads LAZ/raster/vector/GTFS + reader guards")
ap.add_argument("--csvdialect", action="store_true", help="X7: sniffed CSV dialects applied to pd.read_csv")
ap.add_argument("--entities", action="store_true", help="X8: code-run entity trace of the question before call 1")
ap.add_argument("--passages", action="store_true", help="X9: BM25 passages from long documents before call 1")
ap.add_argument("--typed", action="store_true", help="X14: IFC / SQLite parsed into DataFrames + profiles before call 1")
ap.add_argument("--absent", action="store_true", help="A3: one forced code search before accepting an absence answer")
ap.add_argument("--digest", action="store_true", help="X20: guide sentences bearing on the question, verbatim")
ap.add_argument("--lidar", action="store_true", help="X19: point-cloud + DSM-DTM brief per study polygon")
ap.add_argument("--graphx", action="store_true", help="X18: SQLite property-graph lookup of question terms + geometry")
ap.add_argument("--gtfsx",action="store_true", help="X17: GTFS places/routes resolved, trips between them")
ap.add_argument("--codes", action="store_true", help="X15: question phrases resolved against the pack's code lists")
ap.add_argument("--bestof", type=int, default=1, help="A5: up to K attempts within the question budget, decision model picks")
ap.add_argument("--no-prefill-repair", action="store_true", help="disable H4 (default on for vllm clients since E015)")
ap.add_argument("--order", default="file", help="file | weight (heaviest per-question weight first)")
a = ap.parse_args()

out = Path(a.out); (out / "rec").mkdir(parents=True, exist_ok=True)
qs = questions(a.split)
if a.ids:
    want = set(a.ids.split(","))
    qs = [q for q in qs if q["ID"] in want or q["ID"][:8] in want]
if a.domain:
    qs = [q for q in qs if q["Domain"] == a.domain]
if a.limit:
    qs = qs[: a.limit]
todo = [q for q in qs if not (out / "rec" / f"{q['ID']}.json").exists()]
print(f"{len(qs)} questions, {len(todo)} to do, workers={a.workers}", flush=True)
model = llm.make(a.model)
import hashlib, tarfile  # noqa: E402
_files = sorted(list((HERE / "src" / "g4g").glob("*.py")) + list((HERE / "scripts").glob("*.py")))
CODE_MD5 = hashlib.md5(b"".join(p.read_bytes() for p in _files)).hexdigest()
if not (out / "code_snapshot.tgz").exists():          # frozen snapshot of the exact code that produced this run
    with tarfile.open(out / "code_snapshot.tgz", "w:gz") as tf:
        for p in _files:
            tf.add(p, arcname=str(p.relative_to(HERE)))
    (out / "run_args.json").write_text(json.dumps({**vars(a), "code_md5": CODE_MD5}, indent=1), encoding="utf-8")
if a.model.startswith("vllm") and not a.no_prefill_repair:
    a.prefill_repair = True       # E015: +0.066 on diag, neutral on the holdout
code_src = str(HERE / "src")


def one(q):
    try:
        fn = solve if a.bestof <= 1 else (lambda *x, **y: solve_best(*x, k=a.bestof, **y))
        rec = fn(q, pack(q["Source_IDs"], q.get("_files")), model, out / "work" / q["ID"], code_src, max_turns=a.max_turns,
                    max_calls=a.max_calls, max_gen_tokens=a.max_gen, call_max_tokens=a.call_tokens,
                    exec_timeout=a.exec_timeout, dossier_chars=a.dossier_chars, max_out=a.max_out, temperature=a.temperature,
                    prefill_repair=a.prefill_repair, refusal_repair=a.refusal_repair,
                    contract=a.contract, premise=a.premise, preload=a.preload, csvdialect=a.csvdialect, entities=a.entities, passages=a.passages,
                    typed=a.typed, absent=a.absent, codes=a.codes, gtfsx=a.gtfsx, graphx=a.graphx, lidar=a.lidar, digest=a.digest)
    except Exception:
        rec = {"id": q["ID"], "status": "crash", "error": traceback.format_exc()[-2000:], "answer": "", "evidence": []}
    rec.update(case=q["Case_ID"], domain=q["Domain"], code_md5=CODE_MD5, model_spec=a.model)
    if rec.get("status") != "crash":
        (out / "rec" / f"{q['ID']}.json").write_text(json.dumps(rec, ensure_ascii=False, default=str), encoding="utf-8")
    else:
        (out / "crash").mkdir(exist_ok=True)
        (out / "crash" / f"{q['ID']}.json").write_text(json.dumps(rec, default=str), encoding="utf-8")
    return rec


t0 = time.time()
n = 0
with cf.ThreadPoolExecutor(a.workers) as ex:
    for rec in ex.map(one, todo):
        n += 1
        print(f"[{n}/{len(todo)} {time.time() - t0:.0f}s] {rec['id'][:8]} {rec.get('status')} calls={rec.get('calls')} "
              f"gen={rec.get('gen_tokens')} wall={rec.get('wall_s')} | {rec.get('answer', '')[:120]!r}", flush=True)
st = model.status() if hasattr(model, "status") else getattr(model, "usage", {})
print("done", json.dumps(st), flush=True)
