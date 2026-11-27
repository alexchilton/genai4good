"""Rescore runs/packs/<tag>/answers_*.jsonl with the current tools/packscore.py and print per-family means.

    python tools/rescore_packs.py runs/packs/u27 runs/packs/p_base ...
"""
import collections
import glob
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from packscore import score  # noqa: E402

for d in sys.argv[1:]:
    rs = [json.loads(l) for p in glob.glob(f"{d}/answers_*.jsonl") for l in open(p, encoding="utf-8")]
    by = collections.defaultdict(list); allv = []
    for r in rs:
        s = score(r["gold"], r["answer"])[0]
        if s is not None:
            by[r["Domain"]].append(s); allv.append(s)
    print(f"{d}: rows {len(rs)} scored {len(allv)} mean {sum(allv) / max(len(allv), 1):.3f} "
          + " ".join(f"{k}={sum(v) / len(v):.2f}" for k, v in sorted(by.items())))
