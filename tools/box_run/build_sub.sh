#!/bin/bash
# usage: build_sub.sh <arm>  -> logs/test_box_<arm>.jsonl, submissions/box_<arm>.md, scratch/box_<arm>_final.md, label score
set -e; ARM=$1; R=/Users/alexchilton/PycharmProjects/genai4good; cd $R
.venv/bin/python - "$ARM" <<'PY'
import json, sys, glob
arm = sys.argv[1]; recs = {}
for f in sorted(glob.glob(f"logs/box_run1/{arm}_s*.jsonl")):
    for l in open(f):
        r = json.loads(l); r["id"] = r.pop("ID"); recs[r["id"]] = r
with open(f"logs/test_box_{arm}.jsonl", "w") as o:
    for r in recs.values(): o.write(json.dumps(r, default=str) + "\n")
print(arm, "rows", len(recs), "errors", sum(str(r["answer"]).startswith("ERROR") for r in recs.values()))
PY
OLLAMA_URL=${OLLAMA_URL:-http://127.0.0.1:11434} .venv/bin/python -W ignore src/make_submission.py --tag box_$ARM --write
.venv/bin/python tools/finalize_sub.py submissions/box_$ARM.md scratch/box_${ARM}_final.md --sample data/raw/SampleSubmission.md --test data/raw/Test.csv
.venv/bin/python tools/score_sub_labelled.py subs/archive/m10_final.md scratch/box_${ARM}_final.md
