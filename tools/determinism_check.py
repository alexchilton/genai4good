"""Two runs of the same commit on the same rows must write the same answers (standing rule: a candidate is one full
deterministic run). Compares answer and evidence per ID between two run outputs and exits 1 on any difference.

usage: python tools/determinism_check.py RUN_A RUN_B [--fields answer,evidence] [--show 5]
RUN_* is a .jsonl file or a directory of *.jsonl files (tools/run_packs.py answers_*.jsonl, run logs test_*.jsonl);
each record needs an ID (or id) field."""
import argparse
import json
import sys
from pathlib import Path


def load(p):
    p = Path(p)
    files = sorted(p.glob("*.jsonl")) if p.is_dir() else [p]
    out = {}
    for f in files:
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                out[str(r.get("ID", r.get("id")))] = r
    return out


def compare(a, b, fields):
    only = sorted(set(a) ^ set(b))
    diff = [i for i in sorted(set(a) & set(b)) if any(a[i].get(f) != b[i].get(f) for f in fields)]
    return only, diff


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("a"); ap.add_argument("b")
    ap.add_argument("--fields", default="answer,evidence"); ap.add_argument("--show", type=int, default=5)
    x = ap.parse_args(argv)
    fields = x.fields.split(",")
    a, b = load(x.a), load(x.b)
    only, diff = compare(a, b, fields)
    print(f"DETERMINISM {len(set(a) & set(b))} common rows, {len(diff)} differ, {len(only)} in one run only")
    for i in diff[:x.show]:
        for f in fields:
            if a[i].get(f) != b[i].get(f):
                print(f"  {i} {f}:\n    A {str(a[i].get(f))[:200]!r}\n    B {str(b[i].get(f))[:200]!r}")
    return 1 if diff or only else 0


if __name__ == "__main__":
    sys.exit(main())
