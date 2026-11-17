"""Answer all 600 Test rows from the src of the current directory. Resumes: rows already in the output are skipped.
  python full600_shard.py <out.jsonl> <shard> <nshards>   (rows i with i % nshards == shard)"""
import sys, json, time
sys.path.insert(0, "src")
import pandas as pd, agent, catalog, textfacts, ops
out = sys.argv[1]; SH, NS = int(sys.argv[2]), int(sys.argv[3])
print("src", agent.__file__, "| _strip_running:", hasattr(textfacts, "_strip_running"), "| _one_column_per_number:", hasattr(ops, "_one_column_per_number"), flush=True)
t = pd.read_csv("data/raw/Test.csv")
try: done = {json.loads(l)["ID"] for l in open(out)}
except FileNotFoundError: done = set()
print("rows", len(t), "| already done (resumed)", len(done), flush=True); m = catalog.manifest(); n = 0; t00 = time.time()
for i, r in t.iterrows():
    if i % NS != SH or r.ID in done: continue
    t0 = time.time(); trace = []
    try: o = agent.answer(r.to_dict(), m, log=lambda *a: trace.append(" ".join(str(x) for x in a)))
    except Exception as e: o = {"answer": f"ERROR {e!r}", "evidence": []}
    rec = {"ID": r.ID, "Case_ID": r.Case_ID, "Domain": r.Domain, "Question": r.Question, "answer": o.get("answer"), "evidence": o.get("evidence"), "trace": trace, "seconds": round(time.time() - t0, 1)}
    open(out, "a").write(json.dumps(rec, default=str) + "\n"); n += 1
    if n % 25 == 0: print(f"{len(done) + n} of {len(t)} done, {(time.time() - t00) / n:.1f} s per row, last {r.ID[:8]}", flush=True)
print("ARM DONE", len(done) + n, flush=True)
