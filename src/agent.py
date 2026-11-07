"""Answer one question: the model writes Python against tools.API_DOC, we run it, the model writes the answer.

Budget per question (challenge rule): at most 15 model calls and 12,000 generated tokens, counted here and enforced.
Loop: call 1..k writes code (retries see the traceback), the last call writes the answer from the computed facts.
"""
import contextlib
import io
import json
import os
import re
import signal
import traceback
import urllib.request

import catalog
import compose
import guides
import ops
import retrieve
import tools

OLLAMA = "http://127.0.0.1:11434/api/chat"
MODEL = os.getenv("MUNICIPAL_QA_MODEL", "qwen3:1.7b")      # one generative checkpoint, <= 3B total parameters
MAX_CALLS, MAX_TOKENS, CODE_TRIES = 15, 12000, 6
REF_BUDGET = 16000                              # characters of references per prompt
RESERVE = 1200                                  # tokens kept for the guide check and the answer after the code calls
THINK = True                                    # code calls think (Train 2026-11-06: off scored 0/8, on 2/8); guide and answer calls do not

CODE_SYS = """You answer questions about municipal data. Python has already found the relevant cells, rows and passages
and labelled them R1, R2, ... Write ONE short python block that computes the answer from them:
  v("R7")   -> the stored value of R7 (a number for numeric cells; a dict of column -> value for a table row or a
               feature, which also holds area_m2 / area_ha / area_km2 / length_m when it has a geometry; for a
               "column" reference a dict with n_rows, n_distinct, n_null, n_blank_or_null, counts {value: n} and,
               for numbers, sum / mean / min / max)
  s("R7")   -> the displayed value of R7 parsed as a number (use when the context says "as visibly formatted/displayed")
  t("R7")   -> the text of R7 (a guide passage, a note, a row) to quote as the reason for a yes/no or a caveat
For "Can we / Is that / Should we / Does X mean Y" questions, look for the guide or note passage that settles it and set
FACTS = {"verdict": "yes" or "no", "reason": t("R..")} with that passage in USED.
It must set FACTS (dict: every number, name and date the answer needs, unrounded unless the question says otherwise)
and USED (list of the R-ids the answer depends on). Use only the R-ids given; never type a value yourself.
If the references cannot answer the question, set FACTS = {"insufficient": "<what is missing>"} and USED to the R-ids
that show it.

EXAMPLE
QUESTION: What was the residential share of Helsinki's total energy use in 2024? Use stored cell values.
REFERENCES:
R4: [Tulokset!A15] row 'Helsinki' col 'Helsinki' = 'Helsinki'
R5: [Tulokset!AA15] row 'Helsinki' col '2024' = '2024' (stored 2024)
R18: [Tulokset!A22] row 'Yhteensä' col 'Helsinki' = 'Yhteensä'
R19: [Tulokset!AA22] row 'Yhteensä' col '2024' = '14,673' (stored 14673.107)
R22: [Tulokset!A24] row 'Asuminen' col 'Helsinki' = 'Asuminen'
R23: [Tulokset!AA24] row 'Asuminen' col '2024' = '6,669' (stored 6669.376)
```python
total = v("R19")          # Yhteensä = total
resid = v("R23")          # Asuminen = housing / residential
FACTS = {"helsinki_residential_share_pct": 100 * resid / total, "year": 2024}
USED = ["R19", "R23"]
```"""

GUIDE_SYS = """You check a question about municipal data against the guide passages that come with the data.
Many questions carry a premise or a plan ("Can we...", "Is that enough...", "Does X mean Y...", "A colleague says...").
The guide often says why it is wrong, what the data does not establish, or which rule applies.
Every guide sentence has an id like P2.3. Return JSON with:
  verdict:  the answer to the yes/no part of the question, judged by the guide and the computed facts
  passage:  the id of the passage that settles it, or "none"
  sentence: the id of the ONE sentence that states the rule or caveat, or "none"; it is quoted word for word in the answer"""

ANSWER_SYS = """Write the final answer to the question in plain English: 1-4 plain sentences, no lists, no numbering.
Use ONLY the computed facts and the guide check; never introduce a number that is not in the computed facts.
If the user message says LEAD WITH, start with exactly that word, then the numbers, then the reason from the guide.
Give every number the question asks for, with its unit and the rounding the question or context asks for.
If something the question needs is missing from both, say exactly what is missing.
Do not mention Python, code, references, passages or the facts dictionary."""


class Budget:
    def __init__(self):
        self.calls = self.tokens = 0

    def ok(self):
        return self.calls < MAX_CALLS and self.tokens < MAX_TOKENS


def _can_think():
    """Whether the model has a thinking mode (Ollama's capabilities); a model without one gets no think flag."""
    req = urllib.request.Request(OLLAMA.replace("/api/chat", "/api/show"), json.dumps({"model": MODEL}).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return "thinking" in json.load(r).get("capabilities", [])


CAN_THINK = _can_think()


def chat(messages, budget, max_new=3000, think=None, fmt=None):
    max_new = max(1, min(max_new, MAX_TOKENS - budget.tokens))
    body = {"model": MODEL, "messages": messages, "think": CAN_THINK and (THINK if think is None else think), "stream": False,
            "options": {"temperature": 0, "seed": 0, "num_ctx": 16384, "num_predict": max_new}}
    if fmt is not None:
        body["format"] = fmt
    req = urllib.request.Request(OLLAMA, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        out = json.load(r)
    budget.calls += 1
    budget.tokens += int(out.get("eval_count", 0))
    return out["message"]["content"]


def run_code(code, refs, timeout=60):
    by = {r.rid: r for r in refs}

    def _ref(rid):
        if rid not in by:
            raise KeyError(f"{rid} does not exist; the references are {', '.join(list(by)[:60])}")
        return by[rid]

    def v(rid):                                   # a passage or a column list has no value: its text instead
        r = _ref(rid)
        return r.text if r.value is None else r.value

    def s(rid):
        x = re.sub(r"[^0-9.\-]", "", _ref(rid).text.split(" = ", 1)[-1].split(" (stored")[0].replace(",", ""))
        return float(x)
    import datetime, numpy as np, pandas as pd
    def t(rid):
        return _ref(rid).text

    g = {"v": v, "s": s, "t": t, "np": np, "pd": pd, "datetime": datetime}
    g.update({k: getattr(tools, k) for k in ("table", "vector", "cells", "cell", "layers")})

    def alarm(*_):
        raise TimeoutError(f"code ran longer than {timeout}s")
    signal.signal(signal.SIGALRM, alarm); signal.alarm(timeout)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(code, "<model>", "exec"), g)
    finally:
        signal.alarm(0)
    if "FACTS" not in g:
        raise ValueError("the code did not set FACTS")
    used = [u for u in g.get("USED", []) if u in by]
    if not used and "insufficient" not in g["FACTS"]:
        raise ValueError("USED is empty: list the R-ids the answer depends on")
    if not re.search(r"""\b[vst]\(\s*["']R\d+["']\s*\)""", code) and "insufficient" not in g["FACTS"]:
        raise ValueError('the code reads no reference: every value must come from v("R.."), s("R..") or t("R..")')
    return g["FACTS"], used


def extract_code(text):
    m = re.findall(r"```(?:python)?\n(.*?)```", text, re.S)
    return m[-1] if m else text


DECIMALS = {}
WORD_N = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


def context_decimals(text):
    """'to two decimal places' -> 2; facts are printed at the reporting precision the Context asks for."""
    m = re.search(r"\bto (zero|one|two|three|four|five|\d) decimal", text, re.I)
    return None if not m else (int(m.group(1)) if m.group(1).isdigit() else WORD_N[m.group(1).lower()])


def answer(row, m, log=print):
    budget = Budget()
    d = context_decimals(row["Question"] + " " + row["Context"])
    DECIMALS.clear(); DECIMALS.update({"n": d} if d is not None else {})
    sids = json.loads(row["Source_IDs"])
    op_facts, op_evidence, _ = ops.plan_and_run(row, sids, chat, budget, guides.passages(row["Question"], row["Context"], sids), log)
    facts, used, failed = op_facts or {}, [], not op_facts   # no free-form code: with no table the guide check answers
    evidence = list(op_evidence)
    yes_no = bool(YES_NO.search(row["Question"]))
    check = guide_check(row, sids, facts, budget, log, yes_no)
    if check.get("passage_obj") is not None:
        p = check["passage_obj"]
        evidence.append(f"{p.sid} | {p.locator} | {p.text[:120]}")
    VERDICT = {"yes": "Yes.", "no": "No.", "cannot_determine": "The supplied data cannot settle this."}
    lead = VERDICT.get(check.get("verdict"), "") if yes_no else ""
    reason = str(check.get("reason", "")).strip() if (yes_no or check.get("passage_obj") is not None) else ""
    text_ = compose.answer_text(facts, row["Question"], DECIMALS.get("n", 2), lead, reason)   # Python writes the answer
    evidence = order_evidence(evidence, text_)
    check.pop("passage_obj", None)
    return dict(answer=text_, evidence=evidence[:12], facts=facts, used=used, nrefs=0, code_failed=failed,
                guide=check, calls=budget.calls, tokens=budget.tokens)


YES_NO = re.compile(r"(^|[.?!]\s+|,\s*(and\s+|but\s+|or\s+)?|\b(and|but)\s+)(can|could|is|are|was|were|does|do|did|should|would|will|has|have|may|must)\b(?!\s+(you|we)\s+(please\s+)?(compare|give|tell|list|show|provide|calculate|report|explain|check|summari[sz]e|confirm|estimate|work)\b)[^?]*\?", re.I)
# "Could you compare ...?" is a request, not a yes/no question (2e0fb2b9 got a "No." lead from it)


def _nums(text):
    return [x.replace(",", "") for x in re.findall(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?", text)]


def order_evidence(evidence, answer):
    """The evidence line that reaches Zindi is the first one: put first the line holding most of the answer's numbers
    (each compared at the answer's own decimals); ties keep the operation order."""
    want = [(float(x), len(x.split(".")[1]) if "." in x else 0) for x in _nums(answer)]
    def hits(line):
        have = [float(x) for x in _nums(line.split(" | ", 1)[-1])]
        return sum(any(round(h, d) == round(v, d) or round(100 * h, d) == round(v, d) for h in have) for v, d in want)
    return sorted(evidence, key=lambda e: -hits(e)) if want else evidence


def facts_text(facts):
    """Typed-operation facts as Python-written sentences; free-code facts as slimmed JSON."""
    if any(k.startswith("result_") or k in ("changes_between_the_cells_read", "quotients_of_the_values_read") for k in facts):
        return "\n".join(ops.fact_lines(facts, DECIMALS.get("n", 4)))
    return json.dumps(slim(facts), default=str)


def slim(x, depth=0):
    """Facts for a prompt: long strings cut, big dicts and lists shortened, so the numbers stay inside the budget."""
    if isinstance(x, dict):
        items = list(x.items())[:40]
        return {k: slim(v, depth + 1) for k, v in items if not (isinstance(v, str) and len(v) > 300)}
    if isinstance(x, (list, tuple)):
        return [slim(v, depth + 1) for v in list(x)[:30]]
    if isinstance(x, str):
        return x[:200]
    return x


def _sentences(text):
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(\"'])", text) if len(x.strip()) > 2]


def guide_check(row, sids, facts, budget, log=print, yes_no=True):
    """One JSON call: verdict, the settling guide passage (an enum of the passage ids) and a one-sentence reason."""
    ps = guides.passages(row["Question"], row["Context"], sids)
    if not ps or not budget.ok():
        return {"verdict": "numbers_only" if (facts or not yes_no) else "cannot_determine", "reason": "", "passage": "none", "n_passages": len(ps)}
    sent = {f"{p.pid}.{k}": x for p in ps for k, x in enumerate(_sentences(p.text), 1)}   # the reason is quoted, never written
    schema = {"type": "object", "properties": {
        "verdict": {"type": "string", "enum": ["yes", "no", "cannot_determine"] if yes_no else ["numbers_only"]},
        "passage": {"type": "string", "enum": [p.pid for p in ps] + ["none"]},
        "sentence": {"type": "string", "enum": list(sent) + ["none"]}}, "required": ["verdict", "passage", "sentence"]}
    user = (f"QUESTION: {row['Question']}\nCONTEXT: {row['Context']}\n"
            f"COMPUTED FACTS: {facts_text(facts)[:1500] if facts else 'none'}\nGUIDE PASSAGES:\n"
            + "\n".join(f"{p.pid} [{p.locator}]:\n" + "\n".join(f"  {i}: {x}" for i, x in sent.items() if i.startswith(p.pid + "."))
                        for p in ps))
    try:
        out = json.loads(chat([{"role": "system", "content": GUIDE_SYS}, {"role": "user", "content": user}], budget, 300,
                              think=False, fmt=schema))
    except Exception as e:
        log(f"  guide check failed: {type(e).__name__}: {str(e)[:120]}")
        return {"verdict": "cannot_determine", "reason": "", "passage": "none", "n_passages": len(ps)}
    by = {p.pid: p for p in ps}
    out["reason"] = sent.get(out.get("sentence"), "")
    if out.get("passage") in (None, "none") and out.get("sentence") in sent:   # the sentence names its passage
        out["passage"] = out["sentence"].rsplit(".", 1)[0]
    out["passage_obj"] = by.get(out.get("passage"))
    out["n_passages"] = len(ps)
    log(f"  guide: {out.get('verdict')} {out.get('passage')} {str(out.get('reason'))[:160]}")
    return out
