# GenAI for Good Challenge: Cities Edition (Zindi technical assessment)

Competition: https://zindi.world/competitions/GenAI-for-Good-Challenge (closes 2026-12-13 04:59 UTC; 1 submission a day, 20 in total, 2 selected).
Team rule: 2-4 people. Code must be released under MIT/Apache at code review.

## Now

- Board: v1 **0.0997**, rank 9 of 13 ranked teams (Zindi API, 2026-11-06); #1 is 0.3598.
- Running: v5, all 600 Test questions (`logs/test_v5.out`, answers appended to `logs/test_v5.jsonl`), then `submissions/v5.md` for upload.
  v5 = the context cut (d68de17) plus Fable's levers 1-3 (f198240). v3 (full context) stopped at 136/600, v4 (cut only) at 50/600; both resume.
- Measured on the same model (qwen3:1.7b), deterministic since predicate order was fixed:

  | code | Dev named | Dev no-file | Train (8) | evidence on the reference's cells |
  |---|---|---|---|---|
  | full context (v3) | 1.000 (run before the order fix) | 0.833 | about 2 | not counted |
  | context cut (v4) | 1.000 | 0.833 | about 4.5 | 2 of 8 |
  | cut + levers 1-3 (v5) | 1.000 | 0.833 | about 5 | 5 of 8 |

  Train is 8 questions: one flip is 0.125, so the Train column is a direction, not a measurement. Logs: `logs/ctx_ab/`, `logs/levers_ab/`.
- Model: qwen3:1.7b (2.03B). Larger models lost on the same code (Dev named / no-file): qwen3.5:2b 0.958 / 0.875, Phi-4-mini (3.84B) 0.750 / 0.833,
  qwen2.5:3b (3.09B) 0.375-0.458 / 0.000 (also on the cut context). These are pre-determinism runs: treat a difference under 0.1 as noise.
- Synthetic check for those formats (`dev/synth/make_synth.py`: a generated GTFS feed and JSON permit records, 16 pandas-scored questions, no Test material): 0.719 with the readers, 0.906 after one-character predicates and the dropped-filter rerun.
- Queued after v5 (`logs/chain_v6.sh`, log `logs/test_v6.out`): v6 = v5 plus the new readers (34f6650: JSON record lists and zips, both GTFS feeds, as tables) and the predicate fixes, re-answering only the 106 Test questions that cite such a file (`scratch/seed_v6.py`). Not measurable offline: no Train or Dev question uses these formats.
- Next: Fable's levers 5-8 (`docs/ideas/fable-levers-2026-11-06.md`): workbook Notes sheets and small JSON metadata as guide passages; rasters, point clouds and IFC by weight.

## Task
Answer 600 Test questions (buildings_energy 261, urban_greenery 191, transport 148; 155 cases) from 188 source files
(spreadsheets, GeoJSON/GPKG/GML, GTFS, PDF, IFC, LAZ, TIF). Answer in English plus evidence (source id | locator | claim).
Score per required answer element: 0.8 x correctness + 0.2 x correctness x evidence; averaged per case, per domain, domains equal.

## Limits
One generative model <= 3B parameters (the starter notebook asserts `parameter_count <= 3_000_000_000`); <= 15 calls and 12,000 generated tokens per question (thinking and retries count).
Other tools (OCR, embeddings, reranking, GIS, calculation) allowed if they are not generative.
Test sources are inference-only: no training, fine-tuning or pseudo-labelling on them.
We may not answer or hand-code individual Test questions; only the one small model processes Test material.

## How it works

One question, step by step, with every prompt and reply printed: `notebooks/01_one_question_end_to_end.ipynb` (kernel "genai4good (.venv)").

    guides.passages      Python: the cited guides cut into numbered passages P1..Pn
    ops.case_tables      Python: every cited file as small tables; row choices and the question's numbers listed
    model call 1         plan: up to 4 typed operations, every field an enum of Python's lists (Ollama JSON schema)
    ops.execute          Python: runs the plan, adds year-to-year changes, writes the facts as sentences
    ops.fact_lines       Python: names the winner across blocks (cities), quotients for per/ratio questions, the Context's decimals
    model call 2         guide check: verdict (yes / no / cannot settle, only if the question has a yes/no part), passage id (enum), reason
    model call 3         the answer, 1-4 sentences from the facts only; Python writes the yes/no word in front of it
    fallback             if the plan finds nothing: the model writes Python over references R1..Rn, retried on errors
    make_submission.py   one paragraph and exactly one evidence line per question: the line holding the answer's numbers

## What failed and why

- **Several evidence lines per question break Zindi's scorer.** The same answers with 1-12 lines failed twice ("An unexpected error has occurred during scoring"); with one line they scored 0.0997.
- **Thinking off scored 0 of 8 on Train** for the code calls; it is on for them and off for the guide and answer calls.
- **A polygon in the prompt swamped it**, and **facts cut at 3,500 characters** dropped the change sentences: geometry is reduced to its area, and the change sentences come first.
- **Free-form code from the model** answered 2 of 8 Train questions (v1); typed operations over Python's lists answer about 3.5 of 8.
- **Too much context for a small model.** The plan saw up to 10,582 characters and 136 predicate lines (every year of every sheet). Showing only the predicates the question matches, sheet rows once and identical tables once took Train from about 2 to about 4.5 of 8.
- **Our Dev scores were not reproducible.** Predicate order came from a Python set, which changes per process; at temperature 0 that changed answers. The 1.000 no-file score was a lucky order; deterministic it is 0.833.
- **The model ignores instructions about form.** It ignored "LEAD WITH" on 2 of 3 Train yes/no questions, returned `partly` on 6 of 8, and named the wrong city after Python had printed the winner's numbers. Python now writes the lead word and names the winner, at the top of the facts.
- **The evidence line cited the first operation**, not the cells behind the answer's numbers (2 of 8 on the reference's cells). Python's own changes had no evidence line at all.

## Layout
- `data/raw/` (gitignored): Zindi files. `SourceMaterials.zip` was served by Zindi under the name
  `SRC_535ab8cab643__3dbag_page_a.json`; renamed. Extracted to `data/raw/sources/`, all 188 SHA256 match SourceManifest.csv.
- `notebooks/StarterNotebook.ipynb`: the organisers' starter (Ollama qwen3:1.7b baseline); `notebooks/01_*`: our step-by-step notebook (`make_nb01.py` builds it).
- `src/`: our pipeline (`agent.py`, `ops.py`, `guides.py`, `retrieve.py`, `tools.py`, `catalog.py`, `make_submission.py`); `src/run_dev.py`, `src/run_train.py`: the dev and Train checks.
- `dev/`: 12 Liverpool questions with and without file names, with expected values. `tests/test_ops.py`: 8 tests (`uv run --with pytest --python .venv/bin/python python -m pytest -q tests`).
- `submissions/`: generated Markdown (gitignored). `docs/ideas/`: Fable's 2026-11-05 plan and 2026-11-06 levers.
