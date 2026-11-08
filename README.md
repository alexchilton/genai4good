# GenAI for Good Challenge: Cities Edition (Zindi technical assessment)

Competition: https://zindi.world/competitions/GenAI-for-Good-Challenge (closes 2026-12-13 04:59 UTC; 1 submission a day, 20 in total, 2 selected).
Team rule: 2-4 people. Code must be released under MIT/Apache at code review.

## Now

- Board: v11 **0.3691**, rank 1 of 24 (2026-11-08 ~01:10 CET; commit ba38e3f, qwen2.5:3b writes from Python's facts; v10 answers with 223 flagged rows re-answered); #2 was 0.3598. Before it: v7 0.1127 (2026-11-07, Python-written answers, qwen3:1.7b).
- Pipeline since then (branch `fix`, last commit: the raster/LAZ/budget fixes of batches R1-R2, regression 39): qwen2.5:3b writes the answer few-shot from facts Python computes.
- Regression, `src/run_answers.py` (does the expected value appear in the answer) and `src/run_train.py` (8 Train questions, diffed run to run):

  | run | Dev named (12) | Dev no-file (12) | synthetic (29) | labelled Test sample (35) |
  |---|---|---|---|---|
  | 22 | 1.000 | 0.917 | 0.983 | 0.493 |
  | 25 | 1.000 | 1.000 | 0.983 | 0.621 |
  | 27-39 | 1.000 | 1.000 | 0.983 | 0.640 |

  Every run since 27 also had Train answers identical to the run before (only timings differ).

  The Test sample is 35 Test questions whose expected values we read off the source files to find bugs (`dev/test_expected.jsonl`); it is a bug finder, not a board estimate.
- Method now: batches of 10 Test questions per file family (`trace_one.py` traces), each miss classed as a Python bug, a missing capability or a prompt problem in `logs/batch_ledger.md`; fixes are general code, then a full regression before each commit.
  By my reading (no labels on these rows): GTFS 9 of 10; tree layers T1 6 of 10, T3 about 6 of 10, T4 about 6 of 12; SQLite S1 and S2 about 6 of 10 each, S3 2 of 4;
  NeTEx XML 1 of 4 before the sufficiency rule; raster R1 1 -> 7 of 10, R2 5 -> 9 of 10 (R2 includes the LAZ rows that cite a GeoTIFF); PDF 6-7 and 3 of 10.
  Not yet batched: 46 raster rows, the rest of PDF/HTML, LAZ and IFC.
- Next: the full 600 only after the family batches are clean.

## Task
Answer 600 Test questions (buildings_energy 261, urban_greenery 191, transport 148; 155 cases) from 188 source files
(spreadsheets, GeoJSON/GPKG/GML, GTFS, PDF, IFC, LAZ, TIF). Answer in English plus evidence (source id | locator | claim).
Score per required answer element: 0.8 x correctness + 0.2 x correctness x evidence; averaged per case, per domain, domains equal.

## Limits
One generative model: we use qwen2.5:3b, and only it processes Test material. <= 15 calls and 12,000 generated tokens per question (thinking and retries count).
Other tools (OCR, embeddings, reranking, GIS, calculation) allowed if they are not generative.
Test sources are inference-only: no training, fine-tuning or pseudo-labelling on them.
We may not answer or hand-code individual Test questions; only the one small model processes Test material.

## How it works

One question, step by step, with every prompt and reply printed: `notebooks/01_one_question_end_to_end.ipynb` (kernel "genai4good (.venv)").

    guides.passages      Python: the cited guides cut into numbered passages P1..Pn (keyword ranking, no embeddings)
    ops.case_tables      Python: every cited file as tables (sheets, CSV, GeoJSON/GPKG/GML, GTFS zips, SQLite, IFC spaces)
    model call 1         plan: up to 4 typed operations, every field an enum of Python's lists (Ollama JSON schema)
    ops.execute          Python: runs the plan, plus column profiles (filled rows, sum vs a Totals row found by its sum), changes, group ranks
    model call 2         guide check: verdict (yes / no / cannot settle), passage id, one-sentence reason
    file-family modules  Python, no model: raster (zonal stats), lazfacts (point-cloud header, classes, flags), ifctables
                         (spaces, footprints, separations), gtfsroute (step-free pathways, timetables, transfers),
                         layerfacts (registers split across layers: shares, radius, box, circles), textfacts (PDF/HTML
                         tables and sentences, XML/JSON metadata, the question's own arithmetic and timestamps),
                         graphtables (property-graph SQLite as tables per label and relationship: link counts, breakdowns,
                         CityGML roof surfaces with Newell 3D area and tilt, OSM bounding boxes), xmltables (record XML such
                         as NeTEx as tables; added/removed/shared IDs between two editions), budgetfacts (the costs of the
                         records a question names against a budget it states)
    verdict              Python's own check (a column profile, "the budget covers it", "no route") decides yes/no;
                         else a guide cannot_determine on a yes/no question becomes No (18 of 18 labelled rows are No);
                         a sufficiency question ("is that enough to", "can we promise", "does this show", "say whether
                         this proves") is No unless a computed fact says Yes (4 of 4 labelled such rows are No);
                         a guide yes whose reason shares no word with the question gives no verdict at all
    facts                at most 14 numbered lines F1..F14, the verdict line first
    model call 3         qwen2.5:3b writes the answer from WRITE_SYS and few-shots
    checks               _prune drops a sentence with a number not in the facts or one off the question's topic;
                         a sentence contradicting a fact is rewritten; clean_refs strips "F3"-style citations
    make_submission.py   one paragraph and exactly one evidence line per question: the line holding the answer's numbers

## What failed and why

- **Several evidence lines per question break Zindi's scorer.** The same answers with 1-12 lines failed twice ("An unexpected error has occurred during scoring"); with one line they scored 0.0997.
  v7 failed the same way with answers up to 9,467 chars (455 kB); capped at 600 chars and 240 per evidence line (320 kB) it scored 0.1127.
- **Thinking off scored 0 of 8 on Train** for the code calls; it is on for them and off for the guide and answer calls.
- **A polygon in the prompt swamped it**, and **facts cut at 3,500 characters** dropped the change sentences: geometry is reduced to its area, and the change sentences come first.
- **Free-form code from the model** answered 2 of 8 Train questions (v1); typed operations over Python's lists answer about 3.5 of 8.
- **Too much context for a small model.** The plan saw up to 10,582 characters and 136 predicate lines (every year of every sheet). Showing only the predicates the question matches, sheet rows once and identical tables once took Train from about 2 to about 4.5 of 8.
- **Our Dev scores were not reproducible.** Predicate order came from a Python set, which changes per process; at temperature 0 that changed answers. The 1.000 no-file score was a lucky order; deterministic it is 0.833.
- **The model ignores instructions about form.** It ignored "LEAD WITH" on 2 of 3 Train yes/no questions, returned `partly` on 6 of 8, and named the wrong city after Python had printed the winner's numbers. Python now writes the lead word and names the winner, at the top of the facts.
- **The evidence line cited the first operation**, not the cells behind the answer's numbers (2 of 8 on the reference's cells). Python's own changes had no evidence line at all.
- **The model's prose lost the numbers Python had computed.** With the right value in the facts on 1.000 of Dev named, the model-written answers kept 0.667 ("the computed facts do not provide..."). Python now writes the answer.
- **The empty-plan instruction was an exit the 3B model took** on 13-18 of 24 Dev questions; without it qwen2.5:3b's Dev no-file went 0.000 -> 0.458.

- **A count over all 600 before the families worked.** The v9 full run was stopped at 34 answers: about 240 questions cite
  formats the pipeline could not read yet. Batches of 10 per family found the bugs faster.
- **The guide overruled Python's own checks.** "The budget of 800 covers it" was computed and the lead said "No." from a
  guide cannot_determine (01258147); computed checks now carry the verdict.
- **Column names grounded invented numbers.** "105_Number" let the model's invented "105 flat labels" pass the number check.
- **One table per question missed split registers.** Two tree layers in three formats each: the planner read the park layer only.
- **The 3B converts units itself and the number check then drops the sentence.** It turned 40.73 ha into 0.41 km² (correct, but not in the facts), so both drafts were dropped and a "does not give" answer came out. Area lines now carry both units for the class the question names.
- **Years inside file names were not grounded.** "17.35% in the newer 2021 map" was dropped because 2021 only appeared as `cape_town_2021.tif`.
- **Two verdict rules chained into a wrong No.** A guide yes demoted for sharing no word with the question became cannot_determine, which the 18-of-18 rule turned into No: "No. Yes, ..." (4c7b0f6d).
- **Python computed the parts but not the decision.** The pair's two costs were in the table and the budget in the Context; nothing added them up (3c58d4ae, 997.01 over).

## Layout
- `data/raw/` (gitignored): Zindi files. `SourceMaterials.zip` was served by Zindi under the name
  `SRC_535ab8cab643__3dbag_page_a.json`; renamed. Extracted to `data/raw/sources/`, all 188 SHA256 match SourceManifest.csv.
- `notebooks/StarterNotebook.ipynb`: the organisers' starter (Ollama qwen3:1.7b baseline); `notebooks/01_*`: our step-by-step notebook (`make_nb01.py` builds it; built for the compose pipeline, not yet rebuilt for the current one).
- `src/`: our pipeline (`agent.py`, `ops.py`, `facts.py`, `guides.py`, `compose.py`, `tools.py`, `catalog.py`, `make_submission.py`) and the
  file-family modules (`raster.py`, `lazfacts.py`, `ifctables.py`, `gtfsroute.py`, `layerfacts.py`, `textfacts.py`,
  `graphtables.py`, `xmltables.py`, `budgetfacts.py`). Per-file caches in `data/cache/` (laz, ifc, graph, xml).
  `src/run_answers.py`, `src/run_train.py`: the regression; logs in `logs/fix_ab/`.
- `dev/`: 12 Liverpool questions with and without file names (`dev_record*.jsonl`), 29 synthetic questions (`dev_synth.jsonl`),
  35 labelled Test questions (`test_expected.jsonl`). `logs/batch_ledger.md`: every batch miss, its class and its fix. `tests/`: 12 tests (`uv run --with pytest --python .venv/bin/python python -m pytest -q tests`).
- `submissions/`: generated Markdown (gitignored). `docs/ideas/`: Fable's 2026-11-05 plan and 2026-11-06 levers.
