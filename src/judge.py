"""LLM-as-judge for Train and synthetic answers (Fable's design, docs/ideas/fable-judge-2026-11-07.md).

Python matches every number and date at the reference's decimals. A local Ollama model (qwen3-coder:30b, free) does two
things only: call 1 lists the reference's required elements before it sees the candidate; call 2 grades the verdict,
winner and reason elements with a quoted span, which Python checks is a substring of the candidate. Any number in the
candidate that the reference lacks, or any contradiction, caps the question at 0.5. Never run on Test: the rules allow
one generative model on Test material.

    .venv/bin/python -u src/judge.py logs/train_<tag>.jsonl [--labels right_id,right_id,...]

Writes logs/judge_<tag>.jsonl; prints one line per row, the mean, and with --labels the calibration check
(every hand-right row >= 0.75, every hand-wrong row <= 0.5).
"""
import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

OLLAMA = "http://localhost:11434/api/chat"
MODEL = "qwen3-coder:30b"
SYS1 = """You list the required elements of a reference answer to a question about municipal data.
Each element is one checkable thing: a number with its unit and what it measures, a date, a Yes/No verdict, a named
winner, or a reason or caveat. Copy numbers exactly as written. Do not add elements the reference does not state.
Do not list the period the question already names (a year, "year ending March 2025") as an element, and do not list
how a value was computed (which file, grid, coordinate system or survey) unless the question asks for it.
List a Yes/No verdict only when the reference itself says Yes or No."""
SCHEMA1 = {"type": "object", "properties": {"elements": {"type": "array", "items": {"type": "object", "properties": {
    "id": {"type": "string"}, "kind": {"type": "string", "enum": ["number", "date", "verdict", "winner", "reason"]},
    "text": {"type": "string"}, "value": {"type": "string"}, "unit": {"type": "string"}},
    "required": ["id", "kind", "text", "value", "unit"]}}}, "required": ["elements"]}
SYS2 = """You grade a candidate answer against required elements. For each element return 1, 0.5 or 0 and the exact
span of the candidate that supports the grade. Grade meaning, not wording. Fluent, confident or complete prose earns
nothing by itself. An element with no supporting span is 0. A verdict is 1 only when the candidate gives the same
Yes/No; a winner is 1 only when the candidate names the same one for the same measure; a reason is 1 when the candidate
states the same mechanism in any words, 0.5 for a weaker true version, 0 when absent or contradicted.
Also list every claim the candidate makes that the reference states differently (a different number, winner, verdict
or reason). Something the candidate leaves out is NOT a contradiction; method details such as which file or grid was
used are not contradictions unless the candidate names a different one. A true extra detail the reference does not
mention is not a contradiction. Return an empty list when there are none."""
SCHEMA2 = {"type": "object", "properties": {
    "grades": {"type": "array", "items": {"type": "object", "properties": {
        "id": {"type": "string"}, "c": {"type": "number", "enum": [0, 0.5, 1]}, "span": {"type": "string"}},
        "required": ["id", "c", "span"]}},
    "contradictions": {"type": "array", "items": {"type": "string"}}}, "required": ["grades", "contradictions"]}
MONTHS = "january february march april may june july august september october november december".split()


def chat(system, user, schema):
    body = {"model": MODEL, "stream": False, "format": schema, "options": {"temperature": 0, "seed": 0, "num_ctx": 8192},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    req = urllib.request.Request(OLLAMA, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.loads(json.load(r)["message"]["content"])


def nums(text):
    """Numbers in a text with their decimals: '1,964.06' -> (1964.06, 2). Dates are read as day, month and year."""
    return [(float(x.replace(",", "")), len(x.split(".")[1]) if "." in x else 0)
            for x in re.findall(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?", text)]


def has_number(value, candidate):
    got = nums(value)
    if not got:
        return False
    v, dec = got[0]
    return any(round(abs(c), dec) == round(abs(v), dec) or round(100 * abs(c), dec) == round(abs(v), dec)
               for c, _ in nums(candidate))


def has_date(value, candidate):
    """'20 April 2018' or '2018-04-20' in either text: compare (day, month, year)."""
    def dmy(s):
        out = set()
        for d, m, y in re.findall(r"\b(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", s):
            if m.lower() in MONTHS:
                out.add((int(d), MONTHS.index(m.lower()) + 1, int(y)))
        for y, m, d in re.findall(r"\b(\d{4})-(\d{2})-(\d{2})\b", s):
            out.add((int(d), int(m), int(y)))
        return out
    want = dmy(value)
    return bool(want) and want <= dmy(candidate)


def judge(question, reference, candidate):
    els = chat(SYS1, f"QUESTION: {question}\nREFERENCE: {reference}", SCHEMA1)["elements"]
    qn = {v for v, _ in nums(question)}
    yes_no = re.match(r"\s*(yes|no)\b", reference, re.I)    # a verdict only when the reference opens with one ('no CSV-only
                                                              # references' is not a verdict: 1bbb3964, calibration)
    els = [e for e in els                         # Python enforces the rubric's exclusions (calibration 2026-11-07)
           if not (e["kind"] in ("number", "date") and nums(e["value"] or e["text"])
                   and all(v in qn for v, _ in nums(e["value"] or e["text"])))]     # the question's own period
    for e in els:                                 # a "verdict" the reference does not open with is a finding: grade it as
        if e["kind"] == "verdict" and not yes_no:  # a reason ('no CSV-only references', 1bbb3964)
            e["kind"] = "reason"
    grades = {}
    for e in els:
        if e["kind"] == "number":
            grades[e["id"]] = 1.0 if has_number(e["value"] or e["text"], candidate) else 0.0
        elif e["kind"] == "date":
            grades[e["id"]] = 1.0 if has_date(e["value"] or e["text"], candidate) else 0.0
    rest = [e for e in els if e["id"] not in grades]
    contradictions = []
    if rest:
        checked = " ; ".join(f"{e['id']} {e['text']} {'found' if grades[e['id']] else 'missing'}" for e in els if e["id"] in grades)
        todo = " ; ".join(f"{e['id']} {e['kind']} \"{e['text']}\"" for e in rest)
        g = chat(SYS2, f"QUESTION: {question}\nREFERENCE: {reference}\nCANDIDATE: {candidate}\nELEMENTS TO GRADE: {todo}\n"
                       f"NUMBERS ALREADY CHECKED BY PYTHON: {checked or 'none'}", SCHEMA2)
        for x in g["grades"]:
            if x["id"] in {e["id"] for e in rest}:
                span = str(x.get("span", "")).strip()
                ok = span and span.lower() in candidate.lower()    # a grade needs a span the candidate really holds
                grades[x["id"]] = float(x["c"]) if ok else 0.0
        contradictions = g.get("contradictions", [])
    for e in rest:
        grades.setdefault(e["id"], 0.0)
    ref_vals = [v for v, _ in nums(reference)] + [v for e in els for v, _ in nums(e["value"])]
    q_vals = [v for v, _ in nums(question)]
    extra = [f"{c:g}" for c, d in nums(candidate)                      # a candidate number the reference lacks
             if not (d == 0 and 1900 <= c <= 2100)                              # a year is a period, not a claim
             and not any(abs(abs(c) - abs(r)) <= 0.5 * 10 ** -d or abs(100 * c - r) <= 0.005 for r in ref_vals + q_vals)]
    if not grades:
        return dict(elements=els, grades=grades, extra_numbers=[], contradictions=[], correctness=None)   # nothing to grade
    c = sum(grades.values()) / len(grades)
    if extra or contradictions:
        c = min(c, 0.5)
    return dict(elements=els, grades=grades, extra_numbers=extra, contradictions=contradictions, correctness=round(c, 3))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("--labels", default=None)
    a = ap.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import catalog
    import pandas as pd
    rows = [json.loads(l) for l in open(a.run)]
    tr = pd.read_csv(catalog.RAW / "Train.csv", keep_default_na=False)
    q = dict(zip(tr.ID, tr.Question))
    out = Path(a.run).with_name(Path(a.run).name.replace("train_", "judge_", 1))
    right = set(a.labels.split(",")) if a.labels else None
    res, bad = [], 0
    with open(out, "w") as f:
        for r in rows:
            v = judge(r.get("question") or q.get(r["id"], ""), r["reference"], r["answer"])
            if v["correctness"] is None:
                print(f"{r['id'][:8]} NO ELEMENTS: the judge listed nothing gradable", flush=True); bad += right is not None
                f.write(json.dumps(dict(id=r["id"], **v)) + "\n"); continue
            res.append(v["correctness"])
            miss = [e["text"][:50] for e in v["elements"] if v["grades"].get(e["id"], 0) < 1]
            tag = ""
            if right is not None:
                hand = any(r["id"].startswith(x) for x in right)
                ok = v["correctness"] >= 0.75 if hand else v["correctness"] <= 0.5
                bad += not ok
                tag = f" hand={'right' if hand else 'wrong'} {'agree' if ok else 'DISAGREE'}"
            print(f"{r['id'][:8]} c={v['correctness']:.2f}{tag} | missing: {'; '.join(miss)[:160]} | extra: {v['extra_numbers'][:5]}"
                  f" | contra: {'; '.join(v['contradictions'])[:120]}", flush=True)
            f.write(json.dumps(dict(id=r["id"], **v)) + "\n")
    print(f"judge {MODEL}: mean correctness {sum(res) / max(len(res), 1):.3f} over {len(res)}"
          + (f"; {bad} disagreement(s) with the hand labels" if right is not None else "") + f" -> {out}")


if __name__ == "__main__":
    main()
