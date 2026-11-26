# Harness audit, 26 Nov 2026

Scope: `src/agent.py` (pipeline), `src/codeagent.py` (code agent), `src/llm.py` (budget and calls), `src/ground.py`
(structured calls), `src/writer.py` (answer writing and guards), `src/tools.py` (file helpers), `tests/`, `tools/runtests.py`.
Compared against published harnesses: AIMO-1 (NuminaMath SC-TIR), AIMO-2 (NVIDIA TIR + GenSelect), DABstep #1 (NVIDIA
Data Explorer), KDD Cup 2026 Data Agents (NVIDIA KGMON, 2nd, small fixed model), ReFoRCE (Spider 2.0), ReAcTable,
CodeAct.

## The constraint that shapes everything

Per question we have 15 calls and 12,000 generated tokens. The agent uses about 10 calls but only about 1,350 tokens.
**Calls run out first, and about 9,000 tokens go unused.** The published harnesses spend their extra compute on
several candidates plus voting (SC-TIR: 48 candidates × 4 execution rounds; KGMON: repeated attempts grouped by value).
We can't afford more calls, but we can afford more tokens per call. So every recommendation below avoids extra calls
or converts tokens into candidates.

## What's already good

- Structured calls use JSON schema with enums (`ground.pick`), so labels can't be invented. `json_call` retries once with
  twice the cap.
- Writer guards are deterministic: `_numbers_ok`, `bound_numbers`, `contradiction`, `repair_units`, `repair_arithmetic`.
  An answer can't carry a number that's missing from the facts.
- The budget is enforced centrally (`llm.Budget`), and the agent reserves 4 calls and 2,500 tokens for the writer.
- Every call can be traced (`LLM_TRACE`), and vLLM runs deterministic (batch-invariant, no prefix caching).
- The persistent notebook namespace and traceback feedback match CodeAct.
- The validation loop pairs a held-out gold set (322 packs) with the labelled Test rows and a hand-read gate. That is
  the same pattern KGMON and NuminaMath describe: small representative sets plus a larger one, and human approval
  before promotion.

## Gaps, ranked by expected value per hour of work

### 1. The agent's FINAL values are typed, not executed (correctness, cheap)
`codeagent._final` parses `what = value [ref]` from free text. Nothing checks that `value` was ever computed: a 3B can
print 23, then write `= 32`, or type a plausible number after an error. The dev_synth regression ("No trips run on R3",
expected 23) is this kind of failure.
- **Fix:** end with code, not prose. The model calls `final(what, value, file, locator)` inside its last python block.
  smolagents does this with `final_answer()`, and KGMON with an atomic `write_answer(df)`. The harness reads values from
  the namespace, so they are executed by construction.
- **Fallback for a prose FINAL:** accept a number only if it appears in some executed stdout of this row. Otherwise
  answer "not executed" and spend one retry call.
- **Zero model cost.** Expect fewer wrong agent facts reaching the writer, which matters most for the 3B.

### 2. Several candidates per call, voted by value (the main lever, and it doubles as the gate)
- **Current state:** temperature 0, one trajectory per row. Every winning harness above votes over several executed
  candidates; ReAcTable's execution-based voting and ReFoRCE's consensus are the table-QA versions.
- **Fix:** in each agent turn, the model writes **K = 3 independent python blocks** (different approaches) in one reply,
  so one call yields three candidates. The harness runs all of them, groups the final values (rounded, by value
  rather than label, as KGMON does), and then:
  - if two of three agree, takes that value;
  - if they disagree, continues the loop on the disagreeing part only (ReFoRCE defers to column exploration), or
    stops.
- **The gate falls out of this.** Agent values that reach consensus can override a module fact. If the agent
  disagrees with itself, the module fact stays. If the agent's consensus value equals the module value, confidence
  is high. This replaces both `GATE=missing` and `GATE=refusal` with a measured confidence signal.
- **Cost:** about 3× tokens per agent turn (about 4k of the unused 9k) and no extra calls. It needs SFT data in
  that format: re-render the 27B traces with three sampled blocks per turn, from the three passes we already have.
- **Rule check:** one call returning three code blocks is unambiguously one call. vLLM `n>1` may count as several
  generations; don't use it.

### 3. Deterministic preflight profiling of every file (raises the weakest families, zero calls)
- **The gap:** cards are cut to 14,000 characters in total (`CARD_CHARS`, as little as 600 per file). The weakest pack
  families are csv_large (0.17–0.36) and raster (0.13–0.17), where the model has to spend turns discovering the
  schema.
- **What the others do:** KGMON's "read-only preflight scouting" gives join keys, units, nulls, ambiguous fields and
  row grain before any reasoning. ReFoRCE compresses the schema.
- **Fix:** build a deterministic profiler per format (pure Python, cached per source id):
  - CSV: dtypes, null and sentinel counts (-999, -1, blank, `[z]`), distinct values for low-cardinality columns,
    min/max/unit hints from headers, candidate keys, likely date columns and their range.
  - Raster: band count, nodata, CRS, pixel area, class histogram with any legend from a sidecar.
  - SQLite: tables, row counts, foreign keys.
  - IFC: entity counts.

  The profile goes in the card, so the first agent turn starts from facts instead of discovery.

### 4. An offline helper library built by the teacher, used by the student (DABstep #1 pattern)
- **The pattern:** in DABstep's winning system a large model writes reusable helpers offline, tests them against ground
  truth across related tasks, and revises any that fail on a sibling task into a general "v2". A small model then sees
  only the signatures and wins on hard tasks (89.95 vs 66.93 for Claude Code + Opus).
- **For us:** this is an automated version of Alex's hand-written fact modules. The 27B, with the agent, works through
  the 1,315 training packs (Train-source and invented files only, so rule-clean) and proposes helpers. Each one is kept
  only if it passes on the gold answers of several packs.
- **Result:** `tools.API_DOC` grows from file readers into task operations (`active_filter`, `sentinel_clean`,
  `period_slice`, `share_of`, `raster_class_area`, ...). The 3B writes short scripts that call them, which is easier
  than writing pandas from scratch.
- **Offline reflection:** the 27B also audits the 3B's failed traces and groups similar questions that were answered
  inconsistently (DABstep's group-consistency). The pitfalls it finds go into the agent prompt.

### 5. Repair locally instead of spending calls (cheap)
- `codeagent.run` spends a whole call on "Reply with one python block" when a reply has no fence. KGMON uses middleware
  to repair malformed calls instead.
  - **Fix:** salvage locally. Treat an unterminated fence, a fence without a language, or bare code after "Here is"
    as code, and parse "FINAL" without its colon.
- Tracebacks pass on only the last 3 frames.
  - **Fix:** add deterministic hints for the common errors:
    - `KeyError`/missing column: print the closest column names (difflib).
    - Empty filter result: print the filter column's top values.
    - Dtype errors: print the column's dtype and a few sample values.

  Each hint saves a discovery turn.
- `llm.chat` doesn't retry transient HTTP errors, and a 500 drops the agent's facts (5 of 322 pack rows).
  - **Fix:** retry once on connection errors, without counting a call that generated no tokens.

### 6. Context overflow (5 errors on the 322 packs)
- **The cause:** `num_ctx` is 16,384 and the agent's message list only grows: cards, then 6 × (code + 2,000 characters
  of output).
- **Fix:** past turn 2, shorten older outputs to their first lines and keep the namespace. Or follow KGMON: block
  whole-file prints and keep raw prose in a separate call.
- Also check the server's `max_model_len` against the longest agent prompt seen (13.8k tokens plus growth).

### 7. Isolation and determinism of executed code (latent bugs)
- **Shared caches:** model code runs in-process with the pipeline. `tools.cells()` is an `lru_cache` that returns a
  mutable dict. Agent code that writes to it changes the cells the fact modules read for every later row in the
  same shard. `table()` returns a copy, so it's safe; `cells` and `_m()` are not.
  - **Fix:** return read-only views or deep copies from cached helpers.
  - **Better fix:** run the agent's code in a forked worker per row, with `resource` limits on memory and CPU. SIGALRM
    can't interrupt C extensions that are stuck.
- **Determinism:** the model's code can call `np.random`, `datetime.now()`, or print a `set` (ordering varies with
  `PYTHONHASHSEED`). Any of these breaks the "deterministic full run" rule without anyone noticing.
  - **Fix:** seed numpy and `random` per row, freeze `datetime.now`/`date.today` to a fixed reference date, and set
    `PYTHONHASHSEED=0` in the run scripts.
- **No determinism test:** add one. Run 20 rows twice and require byte-identical answers before any full run becomes a
  candidate.

### 8. Tests don't cover the agent and don't gate candidates
- **The gap:** `tests/` has 27 files for the modules and the writer, but none for `codeagent` (FINAL parsing, gates,
  budget stop, executor errors). `tools/runtests.py` isn't called by `finalize_sub.py` or the run scripts.
- **Fix:** add replay tests. Feed recorded model replies from `LLM_TRACE` files to the executor and check the parsed
  facts. That tests the harness without a model.
- **Fix:** have `finalize_sub.py` refuse to finalize unless `runtests.py` passes on the same commit.

### 9. The writer sits after the agent
- **The gap:** agent values still go through the 3B writer. Its guards stop invented numbers, but they can't stop a
  correct value being dropped or attached to the wrong ask.
- **Fix:** for a single-value ask with a consensus agent value (item 2), compose the answer deterministically
  (`compose.answer_text` already exists). Use the writer only for verdicts and multi-part prose.

## Suggested order

| Step | What | Model calls | Needs training | Measure on |
|---|---|---|---|---|
| A | 1 (executed FINAL) + 5 (local repair, hints, HTTP retry) + 6 (context trim) + 7 (cache copies, seeds) | none extra | no | packs (expect +), dev sets (expect =) |
| B | 3 (preflight profiler) | none | no (retrain later helps) | packs csv_large / raster |
| C | 8 (replay tests, determinism test, finalize gate) | none | no | — |
| D | 2 (K = 3 candidates per call, value voting as gate) | none extra | yes (re-render 27B traces) | packs + Test refusals + dev |
| E | 4 (teacher-built helper library + offline reflection) | none at inference | regenerate traces | packs, then full 600 |

Steps A–C only change the harness and help every model (base 3B, ag2b, MiniCPM). D and E change what the model is
trained on, so they come after the MiniCPM runs now queued (17301–17303) report.

## Sources
- [How NuminaMath won the 1st AIMO Progress Prize (SC-TIR)](https://huggingface.co/blog/winning-aimo-progress-prize)
- [AIMO-2 winning solution: OpenMathReasoning, TIR, GenSelect](https://arxiv.org/abs/2504.16891)
- [NVIDIA Data Explorer, DABstep 1st place](https://huggingface.co/blog/nvidia/nemo-agent-toolkit-data-explorer-dabstep-1st-place)
- [Building reliable data analytics agents: lessons from the KDD Cup](https://developer.nvidia.com/blog/building-reliable-data-analytics-agents-lessons-from-the-kdd-cup/)
- [ReFoRCE: self-refinement, consensus enforcement, column exploration](https://arxiv.org/abs/2502.00675)
- [ReAcTable: execution-based voting for table QA](https://arxiv.org/pdf/2310.00815)
- [CodeAct: executable code actions](https://arxiv.org/abs/2402.01030)
- [DABstep benchmark](https://arxiv.org/html/2506.23719v1)

## Implemented 26 Nov (steps A–C)

- **A1, executed values:** `codeagent.backed` / `split_backed`. A FINAL number must appear in what the row's code
  printed, the prompt (question, cards, pipeline facts), or a plain unit scale of one of those. Unbacked lines get one
  retry turn, then are dropped. `final()` exists in the namespace; set `CODE_AGENT_FINALFN=1` to advertise it (leave it
  off for models trained without it).
- **A5, local repair and hints:** `salvage_code` handles unterminated fences, bare code and FINAL variants. KeyError and
  NameError get close-name hints. `llm._post` retries refused connections, timeouts and 5xx twice.
- **A6, context:** `trim_context` shortens old outputs only when the prompt would overflow `num_ctx`.
- **A7, sandbox and determinism:** `Notebook` runs a fresh interpreter per row (`codeagent.py --worker`, over a
  socketpair). It is killed on timeout and restarted with an empty namespace. Inside it: seeded numpy/random,
  date.today()/datetime.now() frozen to 2026-01-01, `PYTHONHASHSEED=0`.
  - multiprocessing was tried first and rejected: its spawn and forkserver children re-import the parent's main
    script, and the run scripts have no `__main__` guard, so every agent row would have rerun its whole shard.
  - `CODE_AGENT_SANDBOX=0` falls back to exec in-process.
  - Not done: a memory limit on the worker.
- **B, profiles:** `catalog.profile` covers csv, geojson/gpkg attributes, tif and sqlite. Cards now include dtypes,
  nulls and blanks, low-cardinality values, ranges, sentinels (-999, -1, ...), date ranges, unique keys, raster class
  histograms with nodata and pixel area, and sqlite foreign keys. `CODE_AGENT_CARD_CHARS` goes from 14000 to 20000.
  Only the code agent reads cards.
- **C, tests and gates:** `tests/test_codeagent.py` has 18 tests, including a scripted-model loop, sandbox isolation,
  timeout and rerun equality. `tools/test_gate.py` treats `tests/known_failures.txt` as the 4 pre-existing verdict
  failures. `tools/runtests.py` now sets `LLM_OFFLINE=1` (with no server, the suite crashed at import) and counts an
  import error as a failure. `tools/determinism_check.py` compares two runs row by row. On the HPC,
  `code/alex_run/alex_eval.sh` runs the gate on copies that ship `tools/test_gate.py`; a copy whose gate fails is run
  but not finalized. `code/alex_run/harness_eval.sh` runs packs, dev, and a determinism pair.
- **Status:** HPC copy `alex_p5`, gate result 233 of 237 tests pass with only the 4 known failures. First measurement:
  job 17341 (`hx5mc`, MiniCPM `mcpm_ag1`, ungated).
