"""Score the ANSWER TEXT end to end: every expected element must appear in the answer the pipeline writes.

    .venv/bin/python -u src/run_answers.py [--files dev/dev_record.jsonl,dev/dev_record_nofile.jsonl,dev/dev_synth.jsonl]

run_dev.py checks that the numbers reach the facts; this checks that they reach the answer (Zindi scores the answer).
A number matches when the answer contains it at the expected decimals (thousands separators ignored); a string matches
as a whole word, case-insensitive.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent
import catalog

ap = argparse.ArgumentParser()
ap.add_argument("--files", default="dev/dev_record.jsonl,dev/dev_record_nofile.jsonl,dev/dev_synth.jsonl")
a = ap.parse_args()


def found(expected, text):
    if isinstance(expected, str):
        return re.search(r"(?<![\w])" + re.escape(expected.lower()) + r"(?![\w])", text.lower()) is not None
    if expected == 0 and re.search(r"\b(no|none|zero|not any)\b", text, re.I):
        return True                               # "No trees have a felled date" states 0 (dev07, dev11)
    dec = len(str(expected).split(".")[1]) if "." in str(expected) else 0
    nums = [float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*(?:\.\d+)?", text)]
    return any(round(n, dec) == round(abs(float(expected)), dec) or round(n, dec) == round(float(expected), dec)
               for n in nums)                     # "decreased by 302.40" states -302.4 with a word for the sign


m = catalog.manifest(); scores = {}
for f in a.files.split(","):
    rows = [json.loads(l) for l in open(catalog.ROOT / f)]; tot = 0.0
    for r in rows:
        t = time.time(); out = agent.answer(r, m, log=lambda *_: None)
        got = [found(e, out["answer"]) for e in r["expected"]]; tot += sum(got) / len(got)
        print(f"{r['ID']} {'OK ' if all(got) else 'BAD'} expected {r['expected']} | {out['answer'][:220]} ({time.time() - t:.0f}s)", flush=True)
    scores[f] = tot / len(rows)
    print(f"ANSWER SCORE {f}: {scores[f]:.3f} over {len(rows)}", flush=True)
