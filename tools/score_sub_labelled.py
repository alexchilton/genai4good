"""Score finished submission files against the hand-labelled Test rows. Prints TOTALS ONLY (no question, answer or label text).

    python3 tools/score_sub_labelled.py subs/a.md subs/archive/b.md ...
Same rule as src/run_answers.py (found(): every expected element must appear in the answer text; row score = share found).
This scores the FILE that would be uploaded, not a fresh run of its code.
"""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
src = (ROOT / "src/run_answers.py").read_text()
exec("import re\n" + src[src.index("def found("):src.index("m = catalog.manifest()")])


def parse(path):
    S, cur = {}, None
    for l in open(path):
        m = re.match(r"^## ([0-9a-f]{8}-[0-9a-f-]{27})\s*$", l)
        if m: cur = m.group(1); S[cur] = ""; continue
        if cur: S[cur] += l
    return S


for lab in ["dev/test_expected.jsonl", "dev/test_expected_2.jsonl"]:
    rows = [json.loads(l) for l in open(ROOT / lab)]
    for f in sys.argv[1:]:
        S = parse(f); tot = 0.0; miss = 0
        for r in rows:
            t = S.get(r["ID"])
            if t is None: miss += 1; continue
            got = [found(e, t) for e in r["expected"]]; tot += sum(got) / len(got)
        print(f"{lab} ({len(rows)} rows) | {f}: {tot / len(rows):.3f}  (IDs missing from file: {miss})")
