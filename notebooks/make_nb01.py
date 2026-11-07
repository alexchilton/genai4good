"""Build notebooks/01_one_question_end_to_end.ipynb: one Train question through the real pipeline, every step shown.

    .venv/bin/python notebooks/make_nb01.py
    jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.kernel_name=genai4good \
        --ExecutePreprocessor.timeout=1800 notebooks/01_one_question_end_to_end.ipynb

Rebuilt 2026-11-07 for the `fix` pipeline (Python ranks sheets and computes, the 3B picks and writes, Python checks).
"""
import json
from pathlib import Path

md = lambda s: {"cell_type": "markdown", "metadata": {}, "source": s.strip("\n").splitlines(True)}
code = lambda s: {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s.strip("\n").splitlines(True)}

CELLS = [
md("""
# One question, end to end: what Python does, what the model sees, what comes out

This notebook runs **one Train question** through the same code that writes our submission
(`src/agent.py`, `src/ops.py`, `src/facts.py`, `src/ground.py`, `src/guides.py`).
It records every step, so you can see:

- what goes **in** (the question, its context, the files it cites),
- what **Python** decides on its own (which sheets, which numbers, which winner),
- the exact text that goes **into the model**, and the model's exact reply,
- what **Python** removes from the reply, and what comes **out**.

Nothing here is a mock-up: the cells call the real functions and the real model (qwen2.5:3b through Ollama).
The errors we hit on the way, and what fixed each one, are in `docs/lessons/small-model-answers-2026-11-07.md`.
"""),
md("""
## 0. The problem, the rules and the design

**The task.** Each question asks about municipal data (energy workbooks, bus statistics, tree registers, maps) and cites its own files.
We return a short answer in English plus one evidence line: `SOURCE_ID | where in the file | what it supports`.
Zindi scores 0.8 x answer correctness + 0.2 x evidence.

**The rules that shape the design** (StarterNotebook):

| rule | what it means for us |
|---|---|
| one generative model, 3B class, processes Test material | qwen2.5:3b does all the language work |
| at most 15 model calls per question | we use 3-6 |
| at most 12,000 generated tokens per question | we use 300-600; input length is not limited |

**The design.** A 3B model cannot be the calculator, the judge and the writer at once. So:

1. **Python** reads the files, ranks the sheets and computes every number.
2. The **model** makes small picks among a few labels Python offers (the places compared, a translated row label, one of 2-4 tables).
3. **Python** writes a numbered fact list and names the winners.
4. The **model** writes 1-3 sentences from the facts, after four invented worked examples.
5. **Python** drops any sentence with a number that is not in the facts, and puts the Yes/No word first.
"""),
code("""
import subprocess
from IPython.display import Image, display
DOT = r'''
digraph G { rankdir=TB; node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11];
  q   [label="Question + Context + Source_IDs", fillcolor="#e8eef7"];
  p1  [label="Python: tables from the files;\\nsheets ranked by their measure\\n(ops.case_tables)", fillcolor="#e9f5e9"];
  m1  [label="MODEL: plan\\n(JSON, every field an enum)", fillcolor="#fde9d9"];
  p2  [label="Python: run the plan, changes,\\nratios with units, winners", fillcolor="#e9f5e9"];
  m2  [label="MODEL: small picks\\n(row labels, places, table)", fillcolor="#fde9d9"];
  p3  [label="Python: numbered fact list F1..Fn\\n+ code definitions and notes", fillcolor="#e9f5e9"];
  m3  [label="MODEL: writer, 4 worked examples\\n1-3 sentences from the facts", fillcolor="#fde9d9"];
  p4  [label="Python: drop sentences with numbers\\nnot in the facts; Yes/No first", fillcolor="#e9f5e9"];
  out [label="Submission: answer + one evidence line", fillcolor="#e8eef7"];
  q -> p1 -> m1 -> p2 -> m2 -> p3 -> m3 -> p4 -> out; }'''
png = subprocess.run(["dot", "-Tpng", "-Gdpi=110"], input=DOT.encode(), capture_output=True).stdout
display(Image(png))
"""),
md("""
Green boxes are Python, orange boxes are the model.

### The data: one row of Train.csv

Train.csv has 9 questions **with** the official answer (Test.csv has 600 without). Columns:

| column | meaning |
|---|---|
| ID | question id; the submission uses it as the heading |
| Domain | buildings_energy, transport, urban_greenery, ... |
| Question | what the user asks |
| Context | how to compute it (stored vs displayed values, rounding) |
| Source_IDs | JSON list of the files the question may use |
| Answer, Evidence | Train only: the official answer and evidence |

This run uses **41108499**: an average distance per bus journey, which needs two sheets out of 151 blocks, a division,
and the units from the rows above each table. Change `QID` to run another Train question.
"""),
code("""
import json, re, sys, textwrap
from pathlib import Path
import pandas as pd
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT / "src"))
import agent, catalog, facts, ground, guides, ops, retrieve, tools

QID = "41108499"
train = pd.read_csv(catalog.RAW / "Train.csv", keep_default_na=False)
row = train[train.ID.str.startswith(QID)].iloc[0]
for col in ("ID", "Domain", "Question", "Context", "Answer", "Evidence"):
    print(f"{col:>10}: " + textwrap.fill(str(row[col]), 110, subsequent_indent=" " * 12))
man = catalog.manifest()
print(f"\\n{len(json.loads(row.Source_IDs))} cited files:", ", ".join(sorted({tools.name(s) for s in json.loads(row.Source_IDs)})))
"""),
md("""
## 1. Run the real pipeline once, with a recorder on every step

The recorder wraps `agent.chat` (every model call) and keeps the pipeline's own log lines. It changes nothing the code does.
"""),
code("""
REC, LOG = [], []
_chat = agent.chat

def chat(messages, budget, max_new=3000, think=None, fmt=None):
    before = budget.tokens
    reply = _chat(messages, budget, max_new, think, fmt)
    REC.append(dict(system=messages[0]["content"], messages=messages, fmt=fmt, reply=reply, tokens=budget.tokens - before))
    return reply

def job(c):
    s = c["system"]
    if s.startswith("You match the words"): return "pick"
    if s == agent.WRITE_SYS: return "writer"
    if "operation" in s.lower() and "plan" in s.lower(): return "plan"
    return "guide check"

agent.chat = chat
result = agent.answer(row, man, log=LOG.append)
agent.chat = _chat
print(f"model calls: {result['calls']}   generated tokens: {result['tokens']}   (limits: 15 calls, 12,000 tokens)")
pd.DataFrame([dict(call=i + 1, job=job(c), tokens=c["tokens"], prompt_chars=sum(len(m["content"]) for m in c["messages"]))
              for i, c in enumerate(REC)])
"""),
md("""
## 2. Python: tables, and which sheets get the 8 slots

Python turns every sheet block (a header row and the rows under it) into a table. The bus workbooks give 151 blocks; the plan sees 8.
Python ranks them itself; a 3B model picking among 20 long titles chose the wrong sheet 3 times in 3 (lessons, rows 22-25).

The rank key, in order:
1. **measure score**: the sheet's measure is its title before "on / by / for / in"; +1 per measure word the question has, -1 per one it lacks,
   0 when under half matches (another language). "Passenger kilometres" scores 2 for a passenger-kilometre question; "Vehicle kilometres" scores 0.
2. **named places**: places the question names (England, London) found in the block.
3. word counts, as a tie-break.
"""),
code("""
sids = json.loads(row.Source_IDs)
tables = ops.case_tables(retrieve.named_files(row.Question, row.Context, sids), retrieve.metric_crs(row.Question + " " + row.Context),
                         row.Question + " " + row.Context, measure_question=row.Question)
qs, names = ops._stems(row.Question), ops._names(row.Question)
print("question measure words (5-letter stems):", sorted(qs)[:25])
print("named places:", sorted(names), "\\n")
pd.DataFrame([dict(slot=t.tid, measure_score=ops._measure_score(t, qs), places=ops._name_hits(t, names),
                   sheet=t.locator.split(", block")[0], measure=re.split(r"\\s(?:on|by|for|in)\\s|\\(|:|,", ops.sheet_title(t), maxsplit=1)[0][:45])
              for t in tables])
"""),
md("""
## 3. Model: the plan

This is exactly what the model receives. The output format is a JSON schema: Ollama only lets the model produce JSON that fits it,
so every table, column and row it names is one Python listed.
"""),
code("""
def show(title, text, limit=None):
    text = str(text)
    cut = limit is not None and len(text) > limit
    print("=" * 25, title, f"({len(text):,} characters{', first ' + format(limit, ',') + ' shown' if cut else ''})", "=" * 25)
    print(text[:limit] if cut else text)
    print()

plan = next(c for c in REC if job(c) == "plan")
show("SYSTEM PROMPT", plan["system"], 2500)
show("USER PROMPT", plan["messages"][-1]["content"], 3000)
show("MODEL REPLY (the plan)", json.dumps(json.loads(plan["reply"]), indent=1))
"""),
md("""
## 4. Python: run the plan, then compute what the plan cannot

The operations run on the tables they name. Python then adds what a 3B model gets wrong:

- **changes** between two periods (difference, percent, ratio), on stored and on displayed values;
- **winners** of a comparison ("largest change in ...: Helsinki");
- **ratio of two measures** for "X per Y" questions: the two best measures that hold the named place and year, divided, with the units read from
  the rows above each table ("Passenger kilometres (billions)", "Passenger journeys (millions)").
"""),
code("""
for l in LOG:
    if l.lstrip().startswith("op "):
        print(l[:260])
rm = result["facts"].get("ratio_of_two_measures", {})
for k, v in rm.items():
    print(f"\\nRATIO {k}: {v['numerator']} x {v['units'].split(' / ')[0]} / ({v['denominator']} x {v['units'].split(' / ')[1]}) = {v['value']:.4f}")
    print("   from", v["sheets"])
"""),
md("""
## 5. Model: the small picks

Each pick offers a short list of labels Python built and asks which ones the question means. Few-shot examples (invented places)
show the pattern. Python then corrects the place pick with what the question names verbatim.
"""),
code("""
for c in REC:
    if job(c) == "pick":
        q = c["messages"][-1]["content"]
        print(textwrap.shorten(q.split("\\n")[1], 120), "->", c["reply"][:300])
for l in LOG:
    if "pick" in l or "places after" in l:
        print("LOG", l.strip()[:250])
"""),
md("""
## 6. Python: the fact list the writer reads

Numbered lines, each naming its place, its measure, its periods and its numbers at the Context's decimals.
A shorthand code the question names comes with its definition, and the workbook note for the question's year.
"""),
code("""
i = next(i for i, l in enumerate(LOG) if l.lstrip().startswith("facts:"))
print(LOG[i].strip())
"""),
md("""
## 7. Model: the writer, and Python's check

The writer sees four invented worked examples (question, facts, a good answer), then this question's facts.
Without the examples the same code wrote 2 of 8 Train answers right; with them 6 of 8 (lessons, ablation).
Python then drops every sentence whose number (with its sign) is not in the facts, keeps at most three sentences,
and writes the Yes/No word first when the question asks one.
"""),
code("""
w = [c for c in REC if job(c) == "writer"]
print(len(agent.WRITE_SHOTS), "worked examples; the first one:\\n")
print(textwrap.indent(agent.WRITE_SHOTS[0][0][:900], "   | "), "\\n   -> ", agent.WRITE_SHOTS[0][1], "\\n")
show("WRITER REPLY", w[-1]["reply"])
for l in LOG:
    if l.lstrip().startswith("write:"):
        print("Python's check:", l.strip()[:400])
"""),
md("""
## 8. Out: the submission entry, next to the official answer
"""),
code("""
ev = result["evidence"][0] if result["evidence"] else "(none)"
print(f"## {row.ID}\\n\\n{result['answer']}\\n\\n### Evidence\\n- {ev}")
print("\\n--- official Train answer ---\\n" + row.Answer)
print("--- official evidence ---\\n" + row.Evidence)
"""),
md("""
## 9. Who does what

| step | done by | why |
|---|---|---|
| open files, build tables, rank the sheets | Python | 151 blocks; the 3B picked the wrong sheet among 20 titles 3 of 3 times |
| choose the operation, table, column and rows | model (plan) | matching words to labels is language work; constrained to Python's lists |
| sums, changes, ratios, units, winners | Python | exact; the model copies a loser's number when it compares itself |
| which rows, places, table the question means | model (small picks) | 2-10 short labels: the size a 3B gets right |
| the sentences | model (writer) | from the fact list only, after four worked examples |
| removing sentences with unsupported numbers; the Yes/No word | Python | a prompt cannot stop invention |
| the submission file | Python | one evidence line per question |
"""),
]

for i, c in enumerate(CELLS):
    c["id"] = f"c{i:02d}"
nb = {"cells": CELLS, "metadata": {"kernelspec": {"display_name": "genai4good (.venv)", "language": "python", "name": "genai4good"},
                                   "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
out = Path(__file__).with_name("01_one_question_end_to_end.ipynb")
out.write_text(json.dumps(nb, indent=1))
print("wrote", out)
