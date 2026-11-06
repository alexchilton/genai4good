"""Score the record-operation layer on the dev set: every expected element must appear in the computed facts.

    .venv/bin/python -u src/run_dev.py [--file dev/dev_record.jsonl]

Numbers match when the computed value rounds to the expected one at the expected number of decimals; strings match
case-insensitively. Deterministic and free: no judge model.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent
import catalog
import guides
import ops

ap = argparse.ArgumentParser()
ap.add_argument("--file", default="dev/dev_record.jsonl")
a = ap.parse_args()


def leaves(x):
    if isinstance(x, dict):
        for v in x.values():
            yield from leaves(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from leaves(v)
    else:
        yield x


def matches(expected, facts):
    vals = list(leaves(facts))
    if isinstance(expected, str):
        return any(isinstance(v, str) and v.strip().lower() == expected.lower() for v in vals)
    dec = len(str(expected).split(".")[1]) if "." in str(expected) else 0
    return any(isinstance(v, (int, float)) and not isinstance(v, bool) and round(float(v), dec) == round(float(expected), dec) for v in vals)


rows = [json.loads(l) for l in open(catalog.ROOT / a.file)]
total = 0.0
for r in rows:
    t = time.time(); b = agent.Budget()
    sids = json.loads(r["Source_IDs"])
    ps = guides.passages(r["Question"], r["Context"], sids)
    facts, ev, plan = ops.plan_and_run(r, sids, agent.chat, b, ps, log=lambda *_: None)
    got = [matches(e, facts) for e in r["expected"]]
    total += sum(got) / len(got)
    print(f"{r['ID']} {'OK ' if all(got) else 'BAD'} {sum(got)}/{len(got)} expected {r['expected']} | {r['Question'][:70]}\n"
          f"     plan {json.dumps(plan)[:260]}\n     facts {json.dumps(facts, default=str)[:260]}  ({b.calls} call, {time.time() - t:.0f}s)",
          flush=True)
print(f"DEV SCORE {total / len(rows):.3f} over {len(rows)} questions")
