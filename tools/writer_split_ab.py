"""Writer, one ask at a time: does the 3B keep more parts of a multi-part question when it writes each ask separately?
Same fact list as the run; diagnosis harness (not in the pipeline yet).
    MUNICIPAL_QA_MODEL=qwen2.5-3b-trim .venv/bin/python -u tools/writer_split_ab.py scratch/full600_branch.jsonl <WRITER|OK> <arm>
arm 'base*' = no split; 'append*' = whole answer, plus a short write for each ask whose relevant fact's numbers are missing (the same harness, for a like-for-like baseline). Asks = the question's sentences that end in '?' or start with an instruction verb; 1 ask -> the normal writer.
Each ask gets write_answer() with that ask as the question (Context and facts unchanged); answers joined in order,
the yes/no verdict only on the ask that carries it. Prints complete rows, element share and calls per question.
"""
import csv, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
import llm, writer
from common import sentences
from match import found2
run, which, arm = sys.argv[1], sys.argv[2], sys.argv[3]
TEST = {r["ID"]: r for r in csv.DictReader(open(ROOT / "data/raw/Test.csv"))}
blame = {json.loads(l)["ID"]: json.loads(l) for l in open(ROOT / f"scratch/blame_{Path(run).stem}.jsonl")}
lab = {json.loads(l)["ID"]: json.loads(l) for l in open(ROOT / "dev/labels/all.jsonl")}
rows = [d for d in map(json.loads, open(run)) if blame.get(d["ID"], {}).get("row") == which]
VERB = re.compile(r"^(Give|Show|Say|List|Name|State|Explain|Report|Tell|Identify|Compute|Calculate|Provide|Include)\b")
YN = re.compile(r"^(Is|Are|Was|Were|Do|Does|Did|Can|Could|Should|Would|Will|Has|Have|May|Must)\b")


def asks(q):
    s = [x.strip() for x in sentences(q)]
    a = [x for x in s if x.endswith("?") or VERB.match(x)]
    return a if len(a) > 1 else [q]


ok = el = n_el = calls = multi = 0
out = open(ROOT / f"scratch/writer_split_{arm}_{which}.jsonl", "w")
for d in rows:
    fb = next(t for t in d["trace"] if t.lstrip().startswith("facts:"))
    fl = [x.strip() for x in fb.splitlines()[1:] if re.match(r"\s*F\d+\.", x)]
    v = re.match(r"^(Yes|No)\b", d["answer"]); verdict = v.group(1) if v else ""
    A = [TEST[d["ID"]]["Question"]] if arm.startswith("base") else asks(TEST[d["ID"]]["Question"]); multi += len(A) > 1; b = llm.Budget(); parts = []
    if arm.startswith("append"):                 # the whole answer first; an ask whose relevant fact's numbers are not in it gets one more short write, appended
        text = writer._write_whole(TEST[d["ID"]], fl, verdict, b, d["answer"], log=lambda *_: None)
        for q in (A if len(A) > 1 else []):
            hit = writer.relevant_fact("\n".join(fl), q); nums = writer._nums(hit or "")
            if hit and nums and not set(nums) & set(writer._nums(text)) and b.ok():
                row = dict(TEST[d["ID"]]); row["Question"] = q
                add = writer._write_whole(row, fl, "", b, "", log=lambda *_: None)
                if add: text = text + " " + add
    else:
        for k, q in enumerate(A):
            row = dict(TEST[d["ID"]]); row["Question"] = q
            vd = verdict if (len(A) == 1 or (YN.match(q) and verdict and not any(p.startswith(verdict) for p in parts))) else ""
            parts.append(writer._write_whole(row, fl, vd, b, "", log=lambda *_: None))
        text = " ".join(p for p in parts if p)
    got = [found2(e, text) for e in lab[d["ID"]]["expected"]]; ok += all(got); el += sum(got); n_el += len(got); calls += b.calls
    out.write(json.dumps({"ID": d["ID"], "asks": len(A), "text": text, "got": got, "calls": b.calls}) + "\n"); out.flush()
print(f"{arm} on {which} rows ({len(rows)}, {multi} split into >1 ask): complete {ok}/{len(rows)}, elements {el}/{n_el} ({el / max(n_el, 1):.1%}), writer calls/question {calls / len(rows):.1f}", flush=True)
