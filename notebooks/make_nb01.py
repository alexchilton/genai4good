"""Build notebooks/01_one_question_end_to_end.ipynb: one Train question through the real pipeline, every step shown.

    .venv/bin/python notebooks/make_nb01.py
    jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.kernel_name=genai4good \
        --ExecutePreprocessor.timeout=1800 notebooks/01_one_question_end_to_end.ipynb

Sections 10-11 (board results, nulls, remaining loss) updated 2026-11-23; rebuilding keeps the outputs of unchanged code cells.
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
md("""
## 10. Progress: every board score, what changed, and what we learned

The board scores the public part of Test. Our local gates are the Dev sets (named and no-file), the synthetic sets, and the labelled Test rows (all 600, `dev/labels/all.jsonl`, key values only). Each upload is one line below; state of 2026-11-23, 10 of 22 uploads used (one a day, closes 2026-12-13 04:59 UTC).

| upload | what changed | label score (Zindi-shaped) | board | rank |
|---|---|---|---|---|
| v1 | first end-to-end pipeline | 0.225 | 0.0997 | |
| v7 | Python writes the answer text, qwen3:1.7b | 0.229 | 0.1127 | |
| v11 | the operation layer: typed operations, refusal guard, number binding, flat sheets | 0.528 | 0.3691 | |
| C4W (teammate) | MiniCPM5-2B code-agent pipeline, a different design | not scored | 0.3622 | |
| v28 | file families (raster, LAZ, GTFS, CityJSON, NEED, STATS19), writer checks, invented numbers dropped | 0.689 | 0.4719 | 6 (11-10) |
| m10_final | merge of the teammate's main-facts (predicate verdicts, period ranges, arithmetic repair) on vLLM bf16 | 0.771 | 0.5508 | 12 (13 on 11-13) |
| full600_branch (11-14) | report-text joins, a planner column rule, verdict leads; Ollama Q4_K_M | 0.780 | 0.5162 | |
| full600_vllm (11-14) | the same branch plus the writer append rule (f195c40); vLLM bf16 on Colab | 0.785 | 0.5369 | |
| **full600_box (11-22)** | e5be785: route-leg and graph-card field naming; the box RTX 3080, vLLM bf16, batch-invariant | 0.795 | **0.5866 (best)** | |
| box_ev1loc (11-23) | answers byte-identical to full600_box; one evidence line listing every locator of its source, claims cut to 60 characters | 0.795 | 0.582781 (null, -0.0038) | |

Label scores come from `tools/score_sub_labelled.py` (`docs/label_board_calibration_2026-11-18.md`). They grade against our own generated expected values, not the references.
""")
,
md("""
**What worked** (each one measured before it shipped):
1. Moving work from the 3B model into Python. Runs 15-17 changed no prompt and took Dev no-file from 0.500 to 1.000.
2. One fix per *pattern*, checked on a synthetic twin with other names and values, so a fix cannot be tuned to one row.
3. Covering whole file families (raster, LAZ, GTFS, CityJSON, inventories) instead of single questions: the labelled sample went 0.719 -> 0.900 over runs 45-50.
4. The box run (11-22): 0.5508 -> 0.5866 (+0.036). The label fit predicted 0.552 +- 0.018, so this landed about 2 sd above it. Of the +0.036, we cannot say how much is code (e5be785) and how much is runtime: a box run of the older 4660127 scored 0.794 on labels, 0.003 below, and was not uploaded.
5. Checking a build on all 600 labels before an upload. It caught commit 3ecdd64 (a deleted `pp = _parse_pred(p)` line): 162 of 600 Test rows crashed on the box (142 NameError, 20 UnboundLocalError), label score 0.551 against 0.758 for f195c40. Fixed in 4660127; a test now goes red on the broken commit.
6. Python fact fixes found by reading the misses, each gated on facts only over the 600 labelled rows, none lost (shipped 11-22, not yet in a board file): table rows of PDF cell tables with their own anchor (+11 label elements in 6 rows), sentences that quote a question number (+16 in 10 rows), key overlap between tables (+2 in 2 rows), CRS parts and file encoding or decimal comma (+6 in 4 rows), and a matcher that accepts an ASCII minus (board file 0.795 -> 0.797 on labels).

**What failed** (and was reverted or not uploaded, with the number):
- A Python 'Yes/No' lead on every answer: labelled sample 0.900 -> 0.871 (run 67).
- Sampled drafts on the first try swapped one figure for another (20.48% -> 20.22%): Dev no-file 1.000 -> 0.917 (run 68); kept only once every figure of the temperature-0 draft had to survive (run 69).
- A file name alone treated as a raw quote: synthetic 0.983 -> 0.971 (run 62).
- Label gains that the board did not repeat. full600_branch led m10_final on labels (0.780 against 0.771) and lost on the board (0.5162 against 0.5508). full600_vllm led (0.785) and lost (0.5369). Among the three top files the label ranking was reversed (correlation -0.54): labels cannot rank files within about 0.03.
- The blind judge agreed with the labels, not the board: full600_vllm +0.008 over m10_final on the judge, 0.014 below it on the board.
- Splitting the writer into one call per ask: +11 rows, -17 rows on the labelled Test, dropped (f195c40).
- The append rule on Ollama (full600_append): labels 0.782 against 0.780, 4 writer misses fixed, 2 rows dropped; not worth a slot.
- The hypothesis that the planner repeating one literal on several columns causes misses: 47 rows do it, 34% of them miss against 40% of the others. Not a cause.
- Choosing the draft better: re-selection by fact-number coverage moved drafts 0.7198 -> 0.7247 (19 up, 13 down); even the oracle draft only reaches 0.7635. The draft is not the lever.
- Appending the relevant fact line to answers that lack its numbers (Python only): Zindi-shaped labels 0.795 -> 0.798 at 120 characters, about +0.002 on the board (ESTIMATE from the fit), far under the fit's sd of 0.018. Not uploaded.
- A second OCR pass on the 15 map-image rows: 22 -> 35 of 46 label elements in the OCR text, but only +1 non-distinctive element in the facts; fuzzy matching of OCR words +0. Reverted.
- Question arithmetic chains (none of the 13 rows has its base value in a text source), clock intervals (one row), showing the counted record (+1 element in one row), the top 8 sentences instead of 4 (+4 elements for twice the text): measured before coding, not built.
- Joining sentences across PDF line and page breaks: of the in-text report misses, 0 are split; 19 sit in no page text or PDF table, 7 in OCR text only, 18 inside one sentence the word-overlap ranker misses. Nothing for a join fix to reach.
- **The evidence probe (11-23, ev1loc): 0.582781 against 0.5866.** Same answers, one rich evidence line, claims shortened to 60 characters on 423 rows. Two things changed, so the loss is not attributed to either. The two-line variant (box_ev2) shortens 585 of 1,172 claims too, so it is held: a version that keeps the claims and changes only the line count needs bytes, and the file cap is 256 KiB (full600_box uses 236,317).

**What the board taught us.** The label score fits the board as board = 0.775 x label - 0.064 (7 uploads, correlation 0.996, residual sd 0.018), so it tracks big steps and cannot rank two files that are close. The labels hold only key values; the board's judge also grades completeness, explanation and evidence (20%). A hand audit of 12 random labels found 0 wrong (`docs/label_audit_2026-11-16.md`), so the gap is what the labels do not measure, not wrong labels. Rule: an upload needs a label lead of about +0.05.

**The 11-13 comparison, done without reading Test.** Both candidates were run on all 600 Test rows with the same model the same day, and compared by counts only (a script prints numbers, never question or answer text): refusals 28 vs 34, rows with a 'junk' filter (one number filtered on two columns) 5 vs 22, 119 of 600 answers changed, 0 errors in both.
""")
,
md("""
## 11. Where the remaining loss is

Measured on the board file full600_box with `tools/blame_labelled.py` (label elements, 600 rows): **1,144 OK, 186 PIPELINE (a fact never reached the writer), 135 WRITER (the writer dropped or rewrote a fact it had), 38 DROPPED (the check removed it)**. full600_vllm had 240 PIPELINE, 110 WRITER, 41 DROPPED, so the box build moved loss out of the pipeline and into the writer.

Of the PIPELINE elements, 104 rows have no table operation: 69 report-only rows (73 elements) and 35 with table files (20 elements). On report-only rows 35 distinctive elements sit verbatim in the cited page text, the current text facts reach 10, and the remaining ones are paraphrases that share fewer than 2 words with the question.

Open ideas, none dropped (`docs/queue.md`): a post-write Python check (every asked part present, the lead agrees with the computed verdict, else redraft); a sentence-embedder rerank for paraphrase misses (needs a rules check on an extra model first); the evidence share with claims kept intact; and, at the end, the final selection (full600_box in place of full600_vllm) once we are in the top 100.
"""),
]

for i, c in enumerate(CELLS):
    c["id"] = f"c{i:02d}"
nb = {"cells": CELLS, "metadata": {"kernelspec": {"display_name": "genai4good (.venv)", "language": "python", "name": "genai4good"},
                                   "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
out = Path(__file__).with_name("01_one_question_end_to_end.ipynb")
# Keep the outputs of the executed notebook for every code cell whose source is unchanged (no model run needed to rebuild).
if out.exists():
    prev = {"".join(c["source"]): c for c in json.loads(out.read_text())["cells"] if c["cell_type"] == "code"}
    for c in CELLS:
        old_c = prev.get(("".join(c["source"])))
        if c["cell_type"] == "code" and old_c:
            c["outputs"], c["execution_count"] = old_c.get("outputs", []), old_c.get("execution_count")
out.write_text(json.dumps(nb, indent=1))
print("wrote", out)
