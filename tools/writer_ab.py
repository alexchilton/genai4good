"""Prompt or model? Re-run ONLY the writer on the exact fact list a run gave it, for rows the blame tool marked WRITER
(value in the facts, never in a draft). Diagnosis only: never submitted.
    MUNICIPAL_QA_MODEL=<ollama model> .venv/bin/python -u tools/writer_ab.py scratch/full600_branch.jsonl <arm-name>
Prints, per arm, how many WRITER rows now carry every expected element, and the element share. Rows to scratch/writer_ab_<arm>.jsonl.
"""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
import llm, writer
from match import found2
run, arm = sys.argv[1], sys.argv[2]
blame = {json.loads(l)["ID"]: json.loads(l) for l in open(ROOT / f"scratch/blame_{Path(run).stem}.jsonl")}
lab = {json.loads(l)["ID"]: json.loads(l) for l in open(ROOT / "dev/labels/all.jsonl")}
import csv; TEST = {r["ID"]: r for r in csv.DictReader(open(ROOT / "data/raw/Test.csv"))}
rows = [json.loads(l) for l in open(run)]; rows = [d for d in rows if blame.get(d["ID"], {}).get("row") == "WRITER"]
out = open(ROOT / f"scratch/writer_ab_{arm}.jsonl", "w"); ok = el = n_el = 0
print(f"arm {arm}: model {llm.MODEL}, {len(rows)} WRITER rows", flush=True)
for d in rows:
    fb = next(t for t in d["trace"] if t.lstrip().startswith("facts:"))
    fl = [re.sub(r"^\s+", "", x) for x in fb.splitlines()[1:] if re.match(r"\s*F\d+\.", x)]
    row = TEST[d["ID"]]                                                 # the full Test row, as the pipeline passes it
    v = re.match(r"^(Yes|No)\b", d["answer"]); verdict = v.group(1) if v else ""
    text = writer._write_whole(row, fl, verdict, llm.Budget(), d["answer"], log=lambda *_: None)
    got = [found2(e, text) for e in lab[d["ID"]]["expected"]]; ok += all(got); el += sum(got); n_el += len(got)
    out.write(json.dumps({"ID": d["ID"], "text": text, "got": got}) + "\n"); out.flush()
print(f"arm {arm}: rows now complete {ok}/{len(rows)}, elements {el}/{n_el} ({el / max(n_el, 1):.1%})", flush=True)
