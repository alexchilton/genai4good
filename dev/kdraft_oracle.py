"""Diagnostic (not shipped): how much does draft SELECTION lose? Re-answers labelled rows with K sampled drafts per row and
logs every candidate, so draft pickers can be compared offline against the labels (best-of-K oracle vs pick_draft).

    python dev/kdraft_oracle.py --files dev/test_expected.jsonl,dev/test_expected_2.jsonl --k 8 --shard 0 --nshards 6 --out logs/kd_0.jsonl
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import agent
import catalog
import writer

ap = argparse.ArgumentParser()
ap.add_argument("--files", default="dev/test_expected.jsonl,dev/test_expected_2.jsonl")
ap.add_argument("--k", type=int, default=8)
ap.add_argument("--shard", type=int, default=0)
ap.add_argument("--nshards", type=int, default=1)
ap.add_argument("--out", required=True)
a = ap.parse_args()

REC = {}
_orig_pick = writer.pick_draft


def sampled(msgs, row, facts, verdict, budget, log=print, n=2):
    """writer.sampled_drafts with K seeds; every draft is logged with the checks it passed, the passing ones returned."""
    import re
    out = []
    for seed in range(1, a.k + 1):
        if not budget.ok():
            break
        raw = re.sub(r"\s+-\s+", " ", " ".join(writer.chat(msgs, budget, max_new=250, think=False, temperature=0.6, seed=seed).split()))
        t, dropped = writer._prune(raw, facts, row["Question"], row["Context"])
        t = " ".join(dict.fromkeys(writer.sentences(t)[:3]))
        ok = bool(t and not dropped and not writer.contradiction(t, facts) and writer.bound_numbers(t, facts, verdict) == t and not writer.wrong_order(t))
        REC.setdefault("samples", []).append({"seed": seed, "raw": raw, "text": t, "ok": ok})
        if ok and seed <= n:                     # the shipped pool (n=2) goes to the pipeline unchanged
            out.append(t)
    REC["facts"] = facts
    REC["verdict"] = verdict
    return out


def pick(cands, facts, log=print):
    REC["pool"] = list(cands)
    return _orig_pick(cands, facts, log)


writer.sampled_drafts = sampled
writer.pick_draft = pick
m = catalog.manifest()
rows = []
for f in a.files.split(","):
    rows += [dict(json.loads(l), _file=f) for l in open(catalog.ROOT / f)]
rows = rows[a.shard::a.nshards]
with open(a.out, "w") as fo:
    for r in rows:
        REC.clear()
        try:
            out = agent.answer(r, m, log=lambda *_: None)
        except Exception as e:
            print(r["ID"], "failed", type(e).__name__, e, flush=True)
            continue
        fo.write(json.dumps({"ID": r["ID"], "file": r["_file"], "Question": r["Question"], "expected": r["expected"],
                             "answer": out["answer"], "calls": out["calls"], "tokens": out["tokens"], **REC}, default=str) + "\n")
        fo.flush()
        print(r["ID"], out["calls"], len(REC.get("samples", [])), flush=True)
