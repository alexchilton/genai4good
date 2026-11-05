"""Answer one question: the model writes Python against tools.API_DOC, we run it, the model writes the answer.

Budget per question (challenge rule): at most 15 model calls and 12,000 generated tokens, counted here and enforced.
Loop: call 1..k writes code (retries see the traceback), the last call writes the answer from the computed facts.
"""
import contextlib
import io
import json
import re
import signal
import traceback
import urllib.request

import catalog
import retrieve
import tools

OLLAMA = "http://127.0.0.1:11434/api/chat"
MODEL = "qwen3:1.7b"
MAX_CALLS, MAX_TOKENS, CODE_TRIES = 15, 12000, 6
REF_BUDGET = 16000                              # characters of references per prompt
THINK = True                                    # thinking on for the code calls; the answer call writes prose only

CODE_SYS = """You answer questions about municipal data. Python has already found the relevant cells, rows and passages
and labelled them R1, R2, ... Write ONE short python block that computes the answer from them:
  v("R7")   -> the stored value of R7 (a number for numeric cells; a dict of column -> value for a table row)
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

ANSWER_SYS = """Write the final answer to the question in plain English, 1-3 sentences, using ONLY the computed facts.
Give every number the question asks for, with its unit and the rounding the question or context asks for.
Answer yes/no questions explicitly. If the facts say the data is insufficient, say what is missing.
Do not mention Python, code or the facts dictionary."""


class Budget:
    def __init__(self):
        self.calls = self.tokens = 0

    def ok(self):
        return self.calls < MAX_CALLS and self.tokens < MAX_TOKENS


def chat(messages, budget, max_new=3000, think=None):
    max_new = min(max_new, MAX_TOKENS - budget.tokens)
    body = {"model": MODEL, "messages": messages, "think": THINK if think is None else think, "stream": False,
            "options": {"temperature": 0, "seed": 0, "num_ctx": 16384, "num_predict": max_new}}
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

    def v(rid):
        return _ref(rid).value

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
    if not re.search(r'\b[vst]\("R\d+"\)', code) and "insufficient" not in g["FACTS"]:
        raise ValueError('the code reads no reference: every value must come from v("R.."), s("R..") or t("R..")')
    return g["FACTS"], used


def extract_code(text):
    m = re.findall(r"```(?:python)?\n(.*?)```", text, re.S)
    return m[-1] if m else text


def answer(row, m, log=print):
    budget = Budget()
    sids = json.loads(row["Source_IDs"])
    _, refs = retrieve.refs_for(row["Question"], row["Context"], sids)
    listing, left = [], REF_BUDGET
    for r in refs:
        line = f"{r.rid}: {r.text}"
        if left - len(line) < 0:
            break
        listing.append(line); left -= len(line)
    refs = refs[:len(listing)]                      # only the references the model was shown can be used
    user = f"QUESTION: {row['Question']}\nCONTEXT: {row['Context']}\nREFERENCES:\n" + "\n".join(listing)
    msgs = [{"role": "system", "content": CODE_SYS}, {"role": "user", "content": user}]
    facts, used, err = None, [], None
    for k in range(CODE_TRIES):
        if not budget.ok():
            break
        reply = chat(msgs, budget)
        try:
            facts, used = run_code(extract_code(reply), refs)
            log(f"  try {k + 1}: ok {json.dumps(facts, default=str)[:300]} USED {used}")
            break
        except Exception:
            err = traceback.format_exc(limit=1)[-800:]
            log(f"  try {k + 1}: {err.strip().splitlines()[-1][:200]}")
            msgs += [{"role": "assistant", "content": reply},
                     {"role": "user", "content": f"That failed:\n{err}\nFix it. Reply with one corrected python block."}]
    if facts is None:
        facts = {"insufficient": "the computation failed: " + (err or "no budget").strip().splitlines()[-1][:200]}
    by = {r.rid: r for r in refs}
    evidence = [f"{by[u].sid} | {by[u].locator} | {by[u].text.split(' = ')[0][:120]}" for u in used]
    if budget.ok():
        text_ = chat([{"role": "system", "content": ANSWER_SYS},
                      {"role": "user", "content": f"QUESTION: {row['Question']}\nCONTEXT: {row['Context']}\n"
                                                  f"FACTS: {json.dumps(facts, default=str)[:3000]}"}], budget, 400, think=False).strip()
    else:
        text_ = "; ".join(f"{k}: {v}" for k, v in facts.items())
    return dict(answer=text_, evidence=evidence[:12], facts=facts, used=used, nrefs=len(refs), calls=budget.calls, tokens=budget.tokens)
