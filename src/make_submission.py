"""Answer every Test question and write the Zindi Markdown submission.

    .venv/bin/python -u src/make_submission.py --tag v1            # answers to logs/test_v1.jsonl, resumes if present
    .venv/bin/python -u src/make_submission.py --tag v1 --write    # submissions/v1.md from the jsonl (all 600 required)
    .venv/bin/python -u src/make_submission.py --tag fresh --questions new.csv [--write]   # fresh cases, same columns as Test.csv

Each answer is appended to the jsonl as it finishes, so a crash costs one question; --resume is the default.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalog

ap = argparse.ArgumentParser()
ap.add_argument("--tag", required=True)
ap.add_argument("--write", action="store_true")
ap.add_argument("--questions", default=None, help="CSV with the Test columns (default data/raw/Test.csv); for fresh cases")
ap.add_argument("--limit", type=int, default=0, help="answer only the first N missing questions (smoke runs)")
a = ap.parse_args()
ANSWER_CHARS = 600                                 # the longest answer paragraph v1 had (608) when it scored
EVIDENCE_CHARS = 240                               # the longest evidence line v1 had (240)
MAX_BYTES = 256 * 1024                             # Zindi: the submission file must be at most 256 KiB

test = pd.read_csv(a.questions or catalog.RAW / "Test.csv", keep_default_na=False)
out = catalog.ROOT / f"logs/test_{a.tag}.jsonl"
done = {}
if out.exists():
    for line in out.read_text().splitlines():
        r = json.loads(line); done[r["id"]] = r
print(f"RESUMED {len(done)} of {len(test)} answers from {out}" if done else f"no previous answers in {out}", flush=True)

if a.write:
    missing = [i for i in test.ID if i not in done]
    if missing:
        sys.exit(f"{len(missing)} Test questions have no answer yet, e.g. {missing[0]}")
    chunks = ["# Submission\n"]
    import tools
    src_ids = dict(zip(test.ID, test.Source_IDs))
    questions = dict(zip(test.ID, test.Question))
    import verdict
    for qid in test.ID:
        r = done[qid]
        # The answer is one paragraph: a model's own "- " bullets or "#" lines would read as evidence lines or headers.
        ans = " ".join(re.sub(r"^\s*(#+|[-*]|\d+\.)\s+", "", l).strip() for l in r["answer"].splitlines() if l.strip())
        ans = verdict.drop_stray_lead(questions[qid], ans) or "The supplied sources do not support an answer."
        ans = verdict.tidy_lead(questions[qid], ans)
        if len(ans) > ANSWER_CHARS:                # v7 (answers up to 9,467 chars, 455 kB) got Zindi's "unexpected error";
            cut = ans[:ANSWER_CHARS]               # v1 (max 608, 240 kB) scored. Cut at the last sentence end; the verdict
            end = cut.rfind(". ")                  # and result sentences come first, so the cut drops statistics only
            ans = cut[:end + 1] if end > ANSWER_CHARS // 3 else cut[:cut.rfind(" ")]
        ev = []
        for e in r["evidence"]:                    # exactly three fields: SOURCE_ID | locator | claim; no '|' inside a field
            sid, loc, claim = (e.replace("\n", " ").split(" | ", 2) + ["", ""])[:3]
            ev.append(" | ".join(x.replace("|", "/").strip() for x in (sid, loc, claim)))
        if not ev:                                 # never a placeholder ID: name the first cited source as consulted
            sid = json.loads(src_ids[qid])[0]
            ev = [f"{sid} | {tools.name(sid)} | consulted; no value in it supports a more specific answer"]
        ev = ev[:1]                                # one line per question: the same answers with 1-12 lines failed Zindi's
                                                   # scorer twice ("unexpected error"); with one line they scored 0.0997
        ev = [e if len(e) <= EVIDENCE_CHARS else e[:e.rfind(" ", 0, EVIDENCE_CHARS)] for e in ev]
        chunks.append(f"## {qid}\n\n{ans}\n\n### Evidence\n" + "\n".join(f"- {e}" for e in ev) + "\n")
    path = catalog.ROOT / f"submissions/{a.tag}.md"
    body = "\n".join(chunks)
    size = len(body.encode("utf-8"))
    if size > MAX_BYTES:                           # Zindi's only file requirement (2026-11-09): a larger file fails
        sys.exit(f"{a.tag}: {size:,} bytes, over the {MAX_BYTES:,}-byte limit by {size - MAX_BYTES:,}; nothing written")   # scoring
    path.write_text(body)
    print(f"{size:,} bytes of {MAX_BYTES:,} ({size / MAX_BYTES:.1%})")
    print("wrote", path, len(test), "answers")
    sys.exit(0)

import agent
m = catalog.manifest()
todo = [r for _, r in test.iterrows() if r.ID not in done]
if a.limit:
    todo = todo[:a.limit]
t0 = time.time()
with open(out, "a") as f:
    for k, row in enumerate(todo):
        t = time.time()
        print(f"== [{len(done) + k + 1}/{len(test)}] {row.ID[:8]} {row.Domain}: {row.Question[:120]}", flush=True)
        try:
            r = agent.answer(row, m)
        except Exception as e:                      # one broken question must not stop 600; it is recorded and visible
            print(f"  FAILED {type(e).__name__}: {str(e)[:200]}", flush=True)
            r = dict(answer="The supplied sources could not be processed for this question.", evidence=[], facts={"error": str(e)[:200]},
                     used=[], calls=0, tokens=0)
        r.update(id=row.ID, domain=row.Domain, seconds=round(time.time() - t, 1))
        print(f"  ANSWER: {r['answer'][:300]}\n  calls {r['calls']} tokens {r['tokens']} {r['seconds']}s "
              f"(elapsed {(time.time() - t0) / 60:.0f} min)", flush=True)
        f.write(json.dumps(r, default=str) + "\n"); f.flush()
print("done", flush=True)
