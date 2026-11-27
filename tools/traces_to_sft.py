"""Teacher traces (tools/run_packs.py --trace) -> SFT examples for tools/train_lora_sft.py.

    python tools/traces_to_sft.py --run runs/packs/t27_train --out runs/packs/sft_pipe.jsonl [--min-score 1.0]

Every model call of a row the teacher answered right (its answer holds every gold figure and the gold Yes/No) becomes one
example: the pipeline's own prompt, the teacher's reply. So the 3B learns each call it makes (table operations, guide
check, place/sheet picks, writer drafts), not only the writer. Rows the teacher got wrong are left out (rejection
sampling); rows with no gold figure and no Yes/No cannot be checked and are left out too.
"""
import argparse
import collections
import glob
import json
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--run", nargs="+", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--min-score", type=float, default=1.0)
a = ap.parse_args()

ok = {}                                          # (run dir, row) -> score: each pass is its own attempt
for d in a.run:
    for p in glob.glob(str(Path(d) / "answers_*.jsonl")):
        for l in open(p, encoding="utf-8"):
            r = json.loads(l)
            if r["score"] is not None and r["score"] >= a.min_score and not r["err"]:
                ok[(d, r["ID"])] = r["score"]


def kind(msgs):
    s = (msgs[0]["content"] if msgs and msgs[0]["role"] == "system" else msgs[0]["content"])[:60].lower()
    return " ".join(s.split()[:6])


n, kinds, seen = 0, collections.Counter(), set()
with open(a.out, "w", encoding="utf-8") as f:
    for d in a.run:
      for p in sorted(glob.glob(str(Path(d) / "trace_*.jsonl"))):
        for l in open(p, encoding="utf-8"):
            t = json.loads(l)
            if (d, t["row"]) not in ok or not t["response"].strip():
                continue
            msgs = t["messages"] + [{"role": "assistant", "content": t["response"]}]
            key = json.dumps(msgs, sort_keys=True)
            if key in seen:
                continue
            seen.add(key)
            k = kind(t["messages"]); kinds[k] += 1
            f.write(json.dumps({"id": f'{t["row"]}#{t["call"]}', "kind": k, "messages": msgs}, ensure_ascii=False) + "\n")
            n += 1
print(f"row attempts kept {len(ok)} ({len({k[1] for k in ok})} distinct rows), examples {n}")
for k, c in kinds.most_common():
    print(f"  {c:5d}  {k}")
