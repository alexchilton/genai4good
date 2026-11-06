# GenAI for Good Challenge: Cities Edition (Zindi technical assessment)

Competition: https://zindi.world/competitions/GenAI-for-Good-Challenge (closes 2026-12-13 04:59 UTC; 1 submission a day, 20 in total, 2 selected).
Team rule: 2-4 people. Code must be released under MIT/Apache at code review.

## Now

- Board: v1 **0.0997**, rank 9 of 13 ranked teams (Zindi API, 2026-11-06); #1 is 0.3598.
- Running: v5, all 600 Test questions with the trimmed context and Fable levers 1-3 (`logs/test_v5.out`, answers appended to `logs/test_v5.jsonl`), then `submissions/v5.md`. v4 (trimmed context only) stopped at 50/600.
  Train about 4.5/8 against 2/8 for the full context; deterministic Dev named 1.000, no-file 0.833 for both. v3 (full context) stopped at 136/600.
- Model: qwen3:1.7b (2.03B). On the same code, larger models scored lower (dev named / dev no-file / Train): qwen3:1.7b 1.000 / 1.000 / about 3.5 of 8; Phi-4-mini (3.84B, over the 3B check) 0.750 / 0.833 / about 1.5 of 8; qwen3.5:2b 0.958 / 0.875; qwen2.5:3b (3.09B) 0.375 / 0.000, 0.625 / 0.083 with the empty-plan instruction softened. Logs: `logs/ab_*.out`, `logs/train_ab_*.jsonl`.
- Next: cut the context each model call gets (8,000+ characters of tables and 44 row choices for a question that needs 2 rows x 2 columns), then re-run the A/B.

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
    model call 2         guide check: verdict, passage id (enum), one-sentence reason
    model call 3         the answer, 1-4 sentences from the facts only; Python sets the first word of a yes/no answer
    fallback             if the plan finds nothing: the model writes Python over references R1..Rn, retried on errors
    make_submission.py   one paragraph and exactly one evidence line per question

## What failed and why

- **Several evidence lines per question break Zindi's scorer.** The same answers with 1-12 lines failed twice ("An unexpected error has occurred during scoring"); with one line they scored 0.0997.
- **Thinking off scored 0 of 8 on Train** for the code calls; it is on for them and off for the guide and answer calls.
- **A polygon in the prompt swamped it**, and **facts cut at 3,500 characters** dropped the change sentences: geometry is reduced to its area, and the change sentences come first.
- **Free-form code from the model** answered 2 of 8 Train questions (v1); typed operations over Python's lists answer about 3.5 of 8.
- **Too much context for a small model** is the current limit: the plan for the energy question saw 8 tables and 44 row choices and picked the district-heating row instead of housing.

## Layout
- `data/raw/` (gitignored): Zindi files. `SourceMaterials.zip` was served by Zindi under the name
  `SRC_535ab8cab643__3dbag_page_a.json`; renamed. Extracted to `data/raw/sources/`, all 188 SHA256 match SourceManifest.csv.
- `notebooks/StarterNotebook.ipynb`: the organisers' starter (Ollama qwen3:1.7b baseline); `notebooks/01_*`: our step-by-step notebook (`make_nb01.py` builds it).
- `src/`: our pipeline (`agent.py`, `ops.py`, `guides.py`, `retrieve.py`, `tools.py`, `catalog.py`, `make_submission.py`); `src/run_dev.py`, `src/run_train.py`: the dev and Train checks.
- `dev/`: 12 Liverpool questions with and without file names, with expected values. `tests/test_ops.py`: 8 tests.
- `submissions/`: generated Markdown (gitignored). `docs/ideas/`: Fable's 2026-11-05 plan.
