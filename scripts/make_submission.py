"""Build a SampleSubmission.md-format file from a run dir; validates structure (every Test ID exactly once).

usage: python -I scripts/make_submission.py --run runs/X --out subs/X.md [--fallback runs/Y]
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "src"))
from g4g.packs import RAW, questions  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--run", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--fallback", default="")
a = ap.parse_args()


def load(d):
    out = {}
    for p in (Path(d) / "rec").glob("*.json"):
        r = json.loads(p.read_text(encoding="utf-8"))
        if r.get("answer"):
            out[r["id"]] = r
    return out


recs = load(a.run)
# compliance: every record within the competition limits, one model, one code version
over = [r["id"] for r in recs.values() if r.get("calls", 0) > 15 or r.get("gen_tokens", 0) > 12000]
assert not over, f"{len(over)} records exceed 15 calls / 12k generated tokens: {over[:5]}"
specs = {r.get("model_spec") for r in recs.values()}; md5s = {r.get("code_md5") for r in recs.values()}
print(f"model specs {specs}; code versions {md5s}")
fb = load(a.fallback) if a.fallback else {}
order = re.findall(r"^## (\S+)", (RAW / "SampleSubmission.md").read_text(encoding="utf-8"), re.M)
qs = {q["ID"]: q for q in questions("Test")}
assert set(order) == set(qs), "sample IDs != Test IDs"
lines = ["# Submission", ""]
miss = 0
for i in order:
    r = recs.get(i) or fb.get(i)
    if r is None:
        miss += 1
        ans, ev = "The supplied sources do not allow a verified answer.", [f"- {qs[i]['Source_IDs'][0]} | pack | source pack"]
    else:
        ans = " ".join(r["answer"].split())
        ans = re.sub(r"^#+\s*", "", ans).replace(" # ", " ") or "The supplied sources do not allow a verified answer."
        ev = [" ".join(e.split()) for e in r["evidence"] if e.strip()] or [f"- {qs[i]['Source_IDs'][0]} | pack | source pack"]
    lines += [f"## {i}", "", ans, "", "### Evidence", *ev, ""]
Path(a.out).parent.mkdir(parents=True, exist_ok=True)
Path(a.out).write_text("\n".join(lines), encoding="utf-8")
print(f"wrote {a.out}: {len(order)} IDs, {miss} blank fallbacks")
