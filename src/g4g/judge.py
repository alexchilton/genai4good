"""J1 local judge: the published rubric applied by the teacher model against a reference answer.

score(question) = mean over required elements of (0.8 c + 0.2 c e), c, e in {0, 0.5, 1}.
Elements are derived from the reference answer (the hidden key has a predefined list; we approximate it).
Never used to build training data from Test material."""
from __future__ import annotations

import json
import re

RUBRIC = """You are the grader of a municipal data question-answering challenge. You compare a SUBMITTED answer with a
checked REFERENCE answer and its reference evidence.

Step 1. Split the REFERENCE into its required answer elements: the distinct facts/verdicts/numbers that answer the
question (typically 1-4; a yes/no verdict is an element; each requested number is an element; a stated reason is an
element only if the question asks for it or the reference treats it as the key explanation).
Step 2. For each element give:
  correctness: 1 = correct (equivalent wording accepted; numbers must match the reference at the reported precision,
     within rounding of the last digit; same unit and same geographic/temporal scope), 0.5 = partially correct
     (right direction but imprecise, or only part of a compound element), 0 = wrong or missing.
     Unsupported or contradictory statements relevant to the element (e.g. giving two conflicting values, hedging
     between readings, or adding a wrong claim about it) prevent full credit: at most 0.5.
  evidence: 1 = the submitted evidence lines identify the source location(s) that support the element (file + cell /
     record / feature / page / section; matching the reference evidence or an equivalent location), 0.5 = incomplete
     (right file but vague or partial locator), 0 = missing, irrelevant or wrong.
Reply with JSON only:
{"elements": [{"element": "...", "correctness": 1, "evidence": 1, "why": "short"}]}"""


def build(q: dict, ref_answer: str, ref_evidence, cand_answer: str, cand_evidence) -> list[dict]:
    if isinstance(ref_evidence, list):
        ref_evidence = "\n".join(ref_evidence)
    if isinstance(cand_evidence, list):
        cand_evidence = "\n".join(cand_evidence)
    u = (f"QUESTION: {q['Question']}\nCONTEXT: {q.get('Context', '')}\n\nREFERENCE ANSWER: {ref_answer}\n"
         f"REFERENCE EVIDENCE:\n{ref_evidence}\n\nSUBMITTED ANSWER: {cand_answer or '(blank)'}\n"
         f"SUBMITTED EVIDENCE:\n{cand_evidence or '(none)'}")
    return [{"role": "system", "content": RUBRIC}, {"role": "user", "content": u}]


def parse(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return {"elements": [], "score": None, "error": "nojson"}
    try:
        d = json.loads(m.group(0))
    except Exception:
        return {"elements": [], "score": None, "error": "badjson"}
    els = d.get("elements") or []
    vals = []
    for e in els:
        try:
            c = float(e.get("correctness", 0)); ev = float(e.get("evidence", 0))
        except Exception:
            c, ev = 0.0, 0.0
        vals.append(0.8 * c + 0.2 * c * ev)
    d["score"] = sum(vals) / len(vals) if vals else None
    d["corr"] = sum(float(e.get("correctness", 0) or 0) for e in els) / len(els) if els else None
    return d


def judge(model, q, ref_answer, ref_evidence, cand_answer, cand_evidence, max_tokens=6000) -> dict:
    text = model.chat(build(q, ref_answer, ref_evidence, cand_answer, cand_evidence), max_tokens=max_tokens)
    return parse(text)
