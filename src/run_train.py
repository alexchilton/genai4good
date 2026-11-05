"""Answer the 9 Train questions and print each next to its reference. Rows go to logs/train_<tag>.jsonl.

    .venv/bin/python -u src/run_train.py --tag base
"""
import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent
import catalog

ap = argparse.ArgumentParser()
ap.add_argument("--tag", default="base")
a = ap.parse_args()
m = catalog.manifest()
train = pd.read_csv(catalog.RAW / "Train.csv", keep_default_na=False)
out = catalog.ROOT / f"logs/train_{a.tag}.jsonl"
with open(out, "w") as f:
    HELD = ("06ffb5b9", "3d9a1704")              # the two prompt examples; not scored
    for _, row in train.iterrows():
        if row.ID.startswith(HELD):
            continue
        t = time.time()
        print(f"== {row.ID[:8]} {row.Domain}: {row.Question[:150]}", flush=True)
        r = agent.answer(row, m)
        r.update(id=row.ID, reference=row.Answer, ref_evidence=row.Evidence, seconds=round(time.time() - t, 1))
        print(f"  ANSWER: {r['answer'][:400]}\n  REF:    {row.Answer[:400]}\n  calls {r['calls']} tokens {r['tokens']} {r['seconds']}s", flush=True)
        f.write(json.dumps(r, default=str) + "\n"); f.flush()
print("wrote", out)
