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
import tools

OLLAMA = "http://127.0.0.1:11434/api/chat"
MODEL = "qwen3:1.7b"
MAX_CALLS, MAX_TOKENS, CODE_TRIES = 15, 12000, 6
CARD_BUDGET = 9000                              # characters of source cards per prompt
THINK = True                                    # thinking on for the code calls; the answer call writes prose only

CODE_SYS = """You answer questions about municipal data files by writing Python.
Write ONE python code block. It must set:
  FACTS = dict of the computed values needed to answer (numbers unrounded unless the context says otherwise, names, dates)
  EVIDENCE = list of strings "SRC_id | <original file name>, <exact locator> | <what it supports>"
Locators must be exact: sheet + cell for spreadsheets, column + key value for tables, layer + field=value for maps, page for PDFs.
Follow the Context's conventions (displayed vs stored values, rounding, CRS). Do not invent data. If the files cannot support an
answer, set FACTS["insufficient"] to the reason.
Every value in FACTS must be computed from a loader call; never type a number or date you have not read from a file.
""" + tools.API_DOC + """

EXAMPLE 1
QUESTION: Give the area of Liverpool zone 1912/A1 in hectares, rounded to two decimal places, in British National Grid metres.
SOURCES include [SRC_4b81bb5b1c48] zones-2026-06-23.geojson, layer with fields ['reference', 'name', ...]
```python
z = vector("SRC_4b81bb5b1c48")
row = z[z["reference"] == "1912/A1"]
area_ha = float(row.to_crs(27700).area.sum() / 10000)
FACTS = {"zone": "1912/A1", "area_ha": round(area_ha, 2), "crs": "EPSG:27700"}
EVIDENCE = [f"SRC_4b81bb5b1c48 | {name('SRC_4b81bb5b1c48')}, properties.reference=1912/A1 | zone geometry used for the area"]
```

EXAMPLE 2
QUESTION: What was the residential share of Helsinki's total energy use in 2024? Use stored cell values.
SOURCES include [SRC_d0ba40e73d2c] Paakaupunkiseudun_energiankulutus_1990_ja_2000-2024.xlsx, sheet 'Tulokset'
```python
hits = find_cells("SRC_d0ba40e73d2c", "2024")          # locate the 2024 column
col = "".join(ch for ch in hits[0].addr if ch.isalpha())
rows = {c.addr: c.shown for c in cells("SRC_d0ba40e73d2c")["Tulokset"].values() if c.addr.startswith("A")}
print(rows)                                             # row labels: find the Helsinki block, its total and residential rows
total = cell("SRC_d0ba40e73d2c", "Tulokset", col + "22").stored
resid = cell("SRC_d0ba40e73d2c", "Tulokset", col + "24").stored
FACTS = {"helsinki_residential_share_pct": 100 * resid / total}
EVIDENCE = [f"SRC_d0ba40e73d2c | {name('SRC_d0ba40e73d2c')}, sheet Tulokset, cell {col}22 | Helsinki total 2024",
            f"SRC_d0ba40e73d2c | {name('SRC_d0ba40e73d2c')}, sheet Tulokset, cell {col}24 | Helsinki residential 2024"]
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


def cards_for(source_ids, m):
    out, left = [], CARD_BUDGET
    per = max(600, CARD_BUDGET // max(1, len(source_ids)))
    for sid in source_ids:
        c = catalog.card(sid, m)[:per]
        out.append(c); left -= len(c)
        if left <= 0:
            break
    return "\n\n".join(out)


def run_code(code, timeout=120):
    g = {k: getattr(tools, k) for k in dir(tools) if not k.startswith("_")}
    import datetime, numpy as np, pandas as pd, geopandas as gpd, shapely
    g.update(pd=pd, np=np, gpd=gpd, shapely=shapely, datetime=datetime)
    buf = io.StringIO()

    def alarm(*_):
        raise TimeoutError(f"code ran longer than {timeout}s")
    signal.signal(signal.SIGALRM, alarm); signal.alarm(timeout)
    try:
        with contextlib.redirect_stdout(buf):
            exec(compile(code, "<model>", "exec"), g)
    finally:
        signal.alarm(0)
    if not re.search(r"\b(cell|cells|find_cells|table|vector|layers|pdf_pages|docx_paragraphs|docx_tables|text|zip_table|load_json)\(", code):
        raise ValueError("the code reads no file: every fact must come from a loader call such as table(...) or cell(...)")
    if "FACTS" not in g:
        raise ValueError("the code did not set FACTS")
    return g["FACTS"], list(g.get("EVIDENCE", [])), buf.getvalue()[-1500:]


def extract_code(text):
    m = re.findall(r"```(?:python)?\n(.*?)```", text, re.S)
    return m[-1] if m else text


def answer(row, m, log=print):
    budget = Budget()
    sids = json.loads(row["Source_IDs"])
    user = f"QUESTION: {row['Question']}\nCONTEXT: {row['Context']}\nSOURCES:\n{cards_for(sids, m)}"
    msgs = [{"role": "system", "content": CODE_SYS}, {"role": "user", "content": user}]
    facts, evidence, err = None, [], None
    for k in range(CODE_TRIES):
        if not budget.ok():
            break
        reply = chat(msgs, budget)
        code = extract_code(reply)
        try:
            facts, evidence, out = run_code(code)
            log(f"  try {k + 1}: ok {json.dumps(facts, default=str)[:300]}")
            break
        except Exception:
            err = traceback.format_exc(limit=2)[-1200:]
            log(f"  try {k + 1}: {err.strip().splitlines()[-1][:200]}")
            msgs += [{"role": "assistant", "content": reply},
                     {"role": "user", "content": f"That failed:\n{err}\nFix it. Reply with one corrected python block."}]
    if facts is None:
        facts = {"insufficient": "the computation failed: " + (err or "no budget").strip().splitlines()[-1][:200]}
    if budget.ok():
        text_ = chat([{"role": "system", "content": ANSWER_SYS},
                      {"role": "user", "content": f"QUESTION: {row['Question']}\nCONTEXT: {row['Context']}\n"
                                                  f"FACTS: {json.dumps(facts, default=str)[:3000]}"}], budget, 400, think=False).strip()
    else:
        text_ = "; ".join(f"{k}: {v}" for k, v in facts.items())
    return dict(answer=text_, evidence=[str(e) for e in evidence][:12], facts=facts, calls=budget.calls, tokens=budget.tokens)
