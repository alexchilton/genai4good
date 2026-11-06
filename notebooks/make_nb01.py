"""Build notebooks/01_one_question_end_to_end.ipynb: one Train question through the real pipeline, every step shown.

    .venv/bin/python notebooks/make_nb01.py
    jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.kernel_name=genai4good \
        --ExecutePreprocessor.timeout=1800 notebooks/01_one_question_end_to_end.ipynb
"""
import json
from pathlib import Path

md = lambda s: {"cell_type": "markdown", "metadata": {}, "source": s.strip("\n").splitlines(True)}
code = lambda s: {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s.strip("\n").splitlines(True)}

CELLS = [
md("""
# One question, end to end: what Python does, what the model sees, what comes out

This notebook runs **one Train question** through the same code that writes our submission (`src/agent.py`, `src/ops.py`, `src/guides.py`).
It records every step, so you can see:

- what goes **in** (the question, its context, the files it cites),
- what **Python** computes on its own (passages, tables, numbers),
- the exact text that goes **into the model**, and the model's exact reply,
- what comes **out** (the answer and the evidence line in the submission file).

Nothing here is a mock-up: the cells call the real functions and the real model (qwen3:1.7b through Ollama).
"""),
md("""
## 0. The problem and the data

**The task.** Each question asks about municipal data (energy workbooks, bus statistics, tree registers, maps).
Each question cites its own files. We return a short answer in English plus one evidence line: `SOURCE_ID | where in the file | what it supports`.

**The rules that shape the design** (StarterNotebook, cells 10-11):

| rule | what it means for us |
|---|---|
| one generative model, at most 3B parameters, processes Test material | qwen3:1.7b (2.03B) does all the language work |
| at most 15 model calls per question | we use 2-3 (sometimes up to 8 when the free-code path retries) |
| at most 12,000 generated tokens per question | counted after every call, enforced in `agent.Budget` |

A 1.7B model is bad at arithmetic and at reading big tables. So **Python reads the files and does every sum**; the model only
**chooses** what to compute (from lists Python gives it) and **writes** the sentences.

The flow for one question:
"""),
code("""
import subprocess
from IPython.display import Image, display
DOT = r'''
digraph G { rankdir=TB; node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11];
  q   [label="Question + Context + Source_IDs\\n(one row of Test.csv)", fillcolor="#e8eef7"];
  p1  [label="Python: guide passages P1..Pn\\n(guides.passages)", fillcolor="#e9f5e9"];
  p2  [label="Python: tables from the files\\n+ predicate list + numbers\\n(ops.case_tables, candidate_predicates)", fillcolor="#e9f5e9"];
  m1  [label="MODEL call 1: plan\\nJSON, every field an enum\\n(which op, table, column, rows)", fillcolor="#fde9d9"];
  p3  [label="Python: run the plan\\n+ year-to-year changes\\n-> facts as sentences (ops.execute, fact_lines)", fillcolor="#e9f5e9"];
  m2  [label="MODEL call 2: guide check\\nverdict + passage id + reason", fillcolor="#fde9d9"];
  m3  [label="MODEL call 3: answer\\n1-4 sentences from the facts only", fillcolor="#fde9d9"];
  out [label="Submission: answer paragraph\\n+ one evidence line (make_submission.py)", fillcolor="#e8eef7"];
  fc  [label="fallback if the plan finds nothing:\\nMODEL writes Python over R1..Rn refs,\\nretried on errors", fillcolor="#f3f3f3", fontsize=10];
  q -> p1 -> p2 -> m1 -> p3 -> m2 -> m3 -> out; p3 -> fc [style=dashed, label=" no facts", fontsize=9]; fc -> m2 [style=dashed]; }'''
png = subprocess.run(["dot", "-Tpng", "-Gdpi=110"], input=DOT.encode(), capture_output=True).stdout
display(Image(png))
"""),
md("""
Green boxes are Python, orange boxes are the model. The model never sees a whole file and never types a number into the answer that Python did not compute.

### The data: one row of Train.csv

Train.csv has 9 questions **with** the official answer (Test.csv has 600 without). Columns:

| column | meaning |
|---|---|
| ID | question id; the submission uses it as the heading |
| Case_ID | the case the question belongs to (questions of one case share files) |
| Domain | buildings_energy, transport, urban_greenery, ... |
| Question | what the user asks |
| Context | how to compute it (stored vs displayed values, rounding) |
| Source_IDs | JSON list of the files the question may use |
| Answer, Evidence | Train only: the official answer and evidence |
"""),
code("""
import json, sys, textwrap
from pathlib import Path
import pandas as pd
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT / "src"))
import agent, catalog, guides, ops, tools

train = pd.read_csv(catalog.RAW / "Train.csv", keep_default_na=False)
row = train[train.ID.str.startswith("0b7af6de")].iloc[0]
for col in ("ID", "Domain", "Question", "Context", "Source_IDs", "Answer", "Evidence"):
    print(f"{col:>10}: " + textwrap.fill(str(row[col]), 110, subsequent_indent=" " * 12))
"""),
md("""
The files behind the two Source_IDs (`SourceManifest.csv` maps an id to a file):
"""),
code("""
man = catalog.manifest()
for sid in json.loads(row.Source_IDs):
    print(sid, "->", tools.name(sid))
"""),
md("""
## 1. Run the real pipeline once, with a recorder on every step

The recorder wraps four functions. It changes nothing they do; it only keeps a copy of their inputs and outputs:

| wrapped function | what it records |
|---|---|
| `guides.passages` | the guide text Python cut into numbered passages |
| `ops.case_tables` | the tables Python built from the files |
| `ops.execute` | every operation the plan asked for, and its result |
| `agent.chat` | every model call: system prompt, user prompt, output format, reply, tokens |

One run takes 1-3 minutes on a laptop (three model calls).
"""),
code("""
REC = {"chat": [], "passages": [], "tables": [], "execute": []}
_chat, _passages, _tables, _execute = agent.chat, guides.passages, ops.case_tables, ops.execute

def chat(messages, budget, max_new=3000, think=None, fmt=None):
    before = budget.tokens
    reply = _chat(messages, budget, max_new, think, fmt)
    REC["chat"].append(dict(system=messages[0]["content"], user=messages[-1]["content"], fmt=fmt,
                            think=think, reply=reply, tokens=budget.tokens - before))
    return reply

def passages(*a, **k):
    out = _passages(*a, **k); REC["passages"].append(out); return out

def case_tables(*a, **k):
    out = _tables(*a, **k); REC["tables"].append(out); return out

def execute(op, tables):
    out = _execute(op, tables); REC["execute"].append((op, out)); return out

agent.chat, guides.passages, ops.case_tables, ops.execute = chat, passages, case_tables, execute
result = agent.answer(row, man, log=lambda *_: None)
agent.chat, guides.passages, ops.case_tables, ops.execute = _chat, _passages, _tables, _execute
print(f"model calls: {result['calls']}   generated tokens: {result['tokens']}   (limits: 15 calls, 12,000 tokens)")
"""),
md("""
## 2. Python, step 1: the guide passages

Most questions come with a guide (a README, a data dictionary, a methods note). Python splits it into passages and numbers them.
The model later answers "which passage settles this?" by id, so it can only point at text that exists.
"""),
code("""
ps = REC["passages"][0]
print(len(ps), "passages")
for p in ps[:12]:
    print(f"{p.pid} [{p.locator}]\\n    " + textwrap.shorten(p.text, 300))
"""),
md("""
## 3. Python, step 2: tables, predicates and numbers

Python opens every cited file and turns it into small tables: a CSV is one table, a spreadsheet block (a header row plus the rows under it) is one table,
a map layer is one table with an area column added. It then lists:

- **predicates**: every `table.column == 'value'` pair whose value appears in the question (for a sheet, every row label),
- **numbers**: every number written in the question.

These lists become **enums** in the model's output format. The model cannot name a column, a row or a number that is not on them.
"""),
code("""
tables = REC["tables"][0]
print(len(tables), "tables built from the files\\n")
print(ops.describe(tables)[:3000])
"""),
code("""
shown, preds = ops.candidate_predicates(tables, row.Question)
print(len(shown), "predicates shown in the prompt (values the question's words match):"); print("\\n".join(shown[:20]))
print(len(preds), "predicates the output format allows (also every sheet row label)")
print("\\nnumbers in the question:", ops.numbers(row.Question))
"""),
md("""
## 4. Model, call 1: the plan

This is exactly what the model receives. The system prompt lists the operations; the user prompt carries the question, the guide passages,
the table descriptions and the predicate list. The output format is a JSON schema: Ollama only lets the model produce JSON that fits it.
"""),
code("""
def show(title, text, limit=None):
    text = str(text)
    cut = limit is not None and len(text) > limit
    print("=" * 30, title, f"({len(text):,} characters{', first ' + format(limit, ',') + ' shown' if cut else ''})", "=" * 30)
    print(text[:limit] if cut else text)
    print()

c1 = REC["chat"][0]
show("SYSTEM PROMPT", c1["system"])
show("USER PROMPT", c1["user"], 6000)
"""),
code("""
s = c1["fmt"]["properties"]["ops"]["items"]["properties"]
print("output format: up to", c1["fmt"]["properties"]["ops"]["maxItems"], "operations; each operation picks from these lists:")
for k in ("op", "table", "field", "where"):
    e = s[k].get("enum") or s[k]["items"]["enum"]
    print(f"  {k:>6}: {len(e):>3} choices, e.g. {e[:6]}")
show("MODEL REPLY (the plan)", json.dumps(json.loads(c1["reply"]), indent=1))
print("tokens generated by this call:", c1["tokens"])
"""),
md("""
## 5. Python, step 3: run the plan, add the changes, write the facts

Python runs each operation on the table it names. It adds the year-to-year changes itself (difference and percent change, on stored and on displayed values),
because a small model subtracts badly. When the same change exists in several blocks (one per city), Python names the winner first
("Across Helsinki, Espoo, Vantaa ...: largest difference ..."), leaving out a block that is the sum of the others.
For "per", "ratio" or "average" questions it adds the quotients of the single values it read.
Numbers are printed at the decimals the Context asks for. The result is written as plain sentences: this text is what the answer model reads.
"""),
code("""
for op, r in REC["execute"]:
    print("OP ", json.dumps(op)[:220])
    print(" ->", json.dumps(r.get("value", r.get("error")), default=str)[:300], "\\n")
"""),
code("""
show("COMPUTED FACTS, as the answer model will read them", agent.facts_text(result["facts"]), 4000)
"""),
md("""
## 6. Model, call 2: the guide check

A second call reads the computed facts next to the guide passages and returns a verdict, the id of the passage that settles it, and one sentence.
If the question has a yes/no part, the verdict is one of `yes`, `no`, `cannot_determine`; otherwise it can only be `numbers_only`
(the 1.7B model returned `partly` on 6 of 8 Train answers, including questions that only ask for numbers).
"Could you compare ...?" is a request, not a yes/no question. The passage id is an enum of the real ids, so the model cannot invent a source.
"""),
code("""
c2 = REC["chat"][1]
show("SYSTEM PROMPT", c2["system"])
show("USER PROMPT", c2["user"], 4000)
show("MODEL REPLY", c2["reply"])
"""),
md("""
## 7. Model, call 3: the answer

The last call gets the question, the computed facts and the guide check, and writes 1-4 sentences. For a yes/no question Python decides the first word
from the guide check and writes it itself in front of the model's text (the model ignored a `LEAD WITH` instruction on 2 of 3 Train yes/no questions),
so the model only fills in the numbers and the reason.
"""),
code("""
c3 = REC["chat"][-1]
show("SYSTEM PROMPT", c3["system"])
show("USER PROMPT", c3["user"], 4000)
show("MODEL REPLY = OUR ANSWER", c3["reply"])
"""),
md("""
## 8. Out: the submission entry, next to the official answer

`make_submission.py` writes one block per question: the answer as one paragraph and **exactly one** evidence line
(Zindi's scorer failed twice on files with several evidence lines per question).
That line is the one holding most of the answer's numbers, so it names the cells the numbers came from.
"""),
code("""
ev = result["evidence"][0] if result["evidence"] else "(none)"
print(f"## {row.ID}\\n\\n{result['answer']}\\n\\n### Evidence\\n- {ev}")
print("\\n--- official Train answer ---\\n" + row.Answer)
"""),
md("""
**Reading this run** (temperature 0, seed 0, so a rerun gives the same text):
the totals are right (+1,964.06 GWh, +8.07% at the Context's two decimals; Python computed both from the stored cells Z9 and AA9),
the lead word is right ("No.", written by Python from the guide check), and the evidence line names the reference's cells Z9 and AA9.
The residential half is wrong: the plan read the heating-type rows of T1 (`Kaukolämpö`, district heating; `Öljylämmitys`, oil heating)
where the question needs the housing row of T2 (`Asuminen`, listed in T2's rows in the prompt), so no residential change is in the facts,
and the model then wrote "increased by the same 1,964.06 GWh", contradicting its own "No.".
That is a model-side error in call 1: mapping "residential" to the Finnish row label is the language step the 1.7B model missed.
The facts are 11,419 characters and the answer call reads the first 3,500, which is why Python's comparison and change sentences come first.
"""),
code("""
pd.DataFrame([dict(call=i + 1, purpose=p, think=c["think"], tokens=c["tokens"], prompt_chars=len(c["system"]) + len(c["user"]))
              for i, (c, p) in enumerate(zip(REC["chat"], ["plan", "guide check", "answer"] + ["free code"] * 10))])
"""),
md("""
## 9. Who does what

| step | done by | why |
|---|---|---|
| open files, cut guides into passages, build tables | Python | deterministic; a 1.7B model cannot read a 30-column workbook |
| choose the operation, table, column and rows | model (call 1) | the language part: matching "metropolitan-area total" to a row label; constrained to Python's lists |
| sums, counts, differences, percentages | Python | exact; the model never does arithmetic |
| does the guide change the answer? | model (call 2) | reading a caveat is language work; the passage id is constrained |
| the sentences | model (call 3) | from Python's fact sentences only |
| the first word of a yes/no answer | Python | from the guide check, written in front of the model's text |
| which city or row wins a comparison | Python | the model named the wrong city when it had to compare four changes itself |
| the submission file | Python | one evidence line per question: the one holding the answer's numbers |

When the plan finds nothing (no table, or no operation that runs), the fallback is older: the model writes a short Python block over numbered
references `R1..Rn` (cells, rows, passages Python selected), Python runs it, and a traceback goes back to the model for up to 6 retries.
"""),
]

for i, c in enumerate(CELLS):
    c["id"] = f"c{i:02d}"
nb = {"cells": CELLS, "metadata": {"kernelspec": {"display_name": "genai4good (.venv)", "language": "python", "name": "genai4good"},
                                   "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
out = Path(__file__).with_name("01_one_question_end_to_end.ipynb")
out.write_text(json.dumps(nb, indent=1))
print("wrote", out)
