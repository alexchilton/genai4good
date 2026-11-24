"""Run the pipeline on the invented packs (runs/s*/.../cons.jsonl, runs/d1/*_cons.jsonl: questions with gold answers
over files the 27B teacher made up, or over Train sources; no Test material) and score each answer against its gold.

    python -u tools/run_packs.py --rows rows.jsonl --out out_dir --shard 0 --nshards 8 [--trace]

Two uses: a large gold-answer dev set (the 127 dev/labelled rows are too few to see a model change), and, with
--trace, a JSONL of every model call (llm.LLM_TRACE) for distilling the whole pipeline into the 3B.
Rows need ID, Question, Context, Source_IDs (list or JSON string), Answer (gold), and either _files
([{id, name, path}]) or Source_IDs already in the manifest.
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--rows", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--shard", type=int, default=0)
ap.add_argument("--nshards", type=int, default=1)
ap.add_argument("--trace", action="store_true")
a = ap.parse_args()

out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
rows = [json.loads(l) for l in open(a.rows, encoding="utf-8")]
rows = [r for i, r in enumerate(rows) if i % a.nshards == a.shard]

# the packs' files go into an extra manifest before catalog is imported (tools.py caches the manifest)
man = out / f"manifest_{a.shard}.csv"
with open(man, "w", encoding="utf-8") as f:
    f.write("Source_ID,File,Original_File\n")
    seen = set()
    for r in rows:
        for x in r.get("_files", []):
            if x["id"] not in seen:
                seen.add(x["id"]); f.write(f'{x["id"]},"{x["path"]}","{x["name"]}"\n')
os.environ["EXTRA_MANIFEST"] = str(man)
if a.trace:
    os.environ["LLM_TRACE"] = str(out / f"trace_{a.shard}.jsonl")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import agent      # noqa: E402
import catalog    # noqa: E402
import llm        # noqa: E402

NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def gold_numbers(text):
    """The gold answer's figures that carry information: decimals and numbers of 2+ digits, years kept only when the
    answer is mostly dates is not worth the trouble, so 4-digit years 1900-2099 are left out."""
    out = []
    for x in NUM.findall(text):
        v = x.replace(",", "")
        if "." not in v and len(v.lstrip("-")) < 2:
            continue
        if re.fullmatch(r"(19|20)\d\d", v):
            continue
        out.append(v)
    return list(dict.fromkeys(out))


def hit(v, text):
    dec = len(v.split(".")[1]) if "." in v else 0
    want = abs(float(v))
    for x in NUM.findall(text):
        try:
            n = abs(float(x.replace(",", "")))
        except ValueError:
            continue
        if round(n, dec) == round(want, dec):
            return True
    return False


def lead(text):
    m = re.match(r"\s*(yes|no)\b", text, re.I)
    return m.group(1).lower() if m else None


m = catalog.manifest()
res = open(out / f"answers_{a.shard}.jsonl", "a", encoding="utf-8")
done = set()
for l in open(out / f"answers_{a.shard}.jsonl", encoding="utf-8"):
    try:
        done.add(json.loads(l)["ID"])
    except Exception:
        pass
for r in rows:
    if r["ID"] in done:
        continue
    row = dict(r)
    if not isinstance(row["Source_IDs"], str):
        row["Source_IDs"] = json.dumps(row["Source_IDs"])
    llm.ROW = r["ID"]
    t = time.time()
    try:
        o = agent.answer(row, m, log=lambda *_: None)
        ans, ev, calls, toks, err = o["answer"], o["evidence"], o["calls"], o["tokens"], ""
    except Exception as e:
        ans, ev, calls, toks, err = "", [], 0, 0, f"{type(e).__name__}: {str(e)[:200]}"
    gold = r.get("Answer", "")
    gn = gold_numbers(gold)
    got = [hit(v, ans) for v in gn]
    gl, al = lead(gold), lead(ans)
    parts = got + ([gl == al] if gl else [])
    score = sum(parts) / len(parts) if parts else None
    res.write(json.dumps({"ID": r["ID"], "Domain": r.get("Domain"), "family": r.get("family"), "score": score,
                          "gold_nums": gn, "nums_hit": got, "gold_lead": gl, "lead": al, "answer": ans,
                          "evidence": ev, "gold": gold, "calls": calls, "tokens": toks, "err": err,
                          "secs": round(time.time() - t, 1)}, ensure_ascii=False) + "\n")
    res.flush()
    print(f"{r['ID']} {score if score is None else round(score, 2)} {ans[:160]!r}", flush=True)
