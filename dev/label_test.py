"""Append hand-computed expected answers for a seeded Test sample to dev/test_expected.jsonl (never submitted).

    .venv/bin/python dev/label_test.py '<json {id_prefix: [expected...]}>'

The sample is 10% of each domain (seed 7). Each label was computed with Python from the cited sources; the
note says how. run_answers.py scores the pipeline against this file like any Dev set.
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
test = pd.read_csv(ROOT / "data/raw/Test.csv", keep_default_na=False)
out = ROOT / "dev/test_expected.jsonl"
have = {json.loads(l)["ID"] for l in open(out)} if out.exists() else set()
with open(out, "a") as f:
    for pre, (exp, note) in json.loads(sys.argv[1]).items():
        r = test[test.ID.str.startswith(pre)].iloc[0]
        if r.ID in have:
            continue
        f.write(json.dumps(dict(ID=r.ID, Domain=r.Domain, Question=r.Question, Context=r.Context, Source_IDs=r.Source_IDs,
                                expected=exp, note=note)) + "\n")
print(sum(1 for _ in open(out)), "labelled")
