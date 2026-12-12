# HANDOFF (state on 2026-12-09 04:36 CET; sections below the 2026-11-26 decision are as of 2026-11-23 unless dated)

This file holds the current state, not a log.
It is replaced after each upload or run.

## Decision 2026-12-08 (Alex)

No uploads and no organiser question despite the slide (rank 96 of 282 at 0.6347 on 2026-12-08, about 5 places a day; rank 100 = 0.539). Alex: the leaders likely tuned with a bigger model and will fail code review. Only open item: the 2 final selections before 2026-12-14 04:29 UTC.

## Proposal SUBMITTED 2026-11-29 (Alex, IEEE Funding Portal)

The narrative proposal (Pristina transit) is handed in. The submitted text is docs/proposal/narrative_draft.md as of commit 7d54184-era content minus the Kaggle line (the portal copy has "medal-level public notebooks", not the later "Datasets Expert" edit). No further proposal edits. Repo made public 2026-11-29 (Alex).

## Decision 2026-11-26 (Alex)

No more uploads from us: the team best is Tanmay's 0.6347 (iqaWjcWh). Next deliverable: the report (write-up). Commit dabf776 and its board file `subs/t6_mcpm_r_final.md` are on main since PR #2 (`tanmay/mcpm-agent`, merged 2026-11-27 20:48 CET). Rank at 0.63469618: 106 of 301 in the kaggle-board scrape 2026-12-11 05:33 UTC; 102 of 288 on 2026-12-10; 97 of 284 on 2026-12-09; 96 of 282 (Alex, 2026-12-08); 94 of 276 in the scrape of 2026-12-08 05:33 UTC (90 of 269 on 2026-12-07, 86 of 259 on 2026-12-06, 81 of 252 on 2026-12-05, 75 of 240 on 2026-12-04, 70 of 229 a day earlier, same score).

## Board

- **NEW TEAM BEST 2026-11-26 (Tanmay, upload iqaWjcWh, ~3 h before 17:30 CET): 0.63469618**, +0.0481 over 0.5866. Comment: "MiniCPM5-2B ag1 + code agent, refusal gate (dabf776), full 600 deterministic". Commit dabf776 was not in this repo on 2026-11-26 ~17:30 CET; it is on main since PR #2 (merged 2026-11-27 20:48 CET), with the file `subs/t6_mcpm_r_final.md`.
- Tanmay 2026-11-24: h11 (182157f) + up to 4 distinct-locator evidence lines (493 KiB) = 0.585826581 (commit 182157f also not in this repo).
- Best public file: `subs/full600_box.md`, board **0.5866** (Alex upload 2026-11-22 ~13:40 CET; code e5be785, box vLLM bf16 batch-invariant; sha256 8518cf9a...1bec). Predicted 0.552 +- 0.018 from the label fit; it landed +0.035 over the prediction (about 2 sd), so the fit under-predicts this run.
- NULL on the board 2026-11-23 ~01:10 CET: `subs/archive/box_ev1loc_final.md` (answers byte-identical to full600_box; one evidence line whose locator lists every locator the run cited for that source, claim shortened to cap 60 on those 423 rows) = **0.582781** vs 0.5866 (-0.0038). Two things changed (locator detail AND shorter claims), so the loss is not attributed to one of them.
- `subs/box_ev2_final.md` (2 evidence lines on 572 rows) also shortens claims (585 of 1,172), the change that rides with the loss above. Not a candidate as built; a version that keeps the claims and changes only the line count needs bytes (file cap 256 KiB).
- Previous best: `subs/archive/m10_final.md`, board 0.5508 (code 9c23a30, vLLM bf16 on Colab).
- Last upload: `subs/archive/full600_vllm.md`, board 0.5369 (14 Nov, code f195c40, vLLM bf16 on Colab L4).
- Uploads: 10 of 22 used (ev1loc 2026-11-23), 12 left, 1 a day; closes 2026-12-13 04:59 UTC.
- Final selection on Zindi (2 of 2): m10_final + full600_vllm. At the end (Alex 2026-11-22): select full600_box in place of full600_vllm, and make the repo public, once we are in the top 100.

## New candidate: `subs/full600_box.md`

- Code: e5be785 (gtfsroute leg naming + graph-card field naming), on branch `alex/report-retrieval`.
- Runtime: the box (RTX 3080), vLLM with `VLLM_BATCH_INVARIANT=1`, no prefix cache, `models/q25_3b_vt` (bf16 vocab-trim), behind `tools/vllm_serving/ollama_shim.py`.
  The pipeline ran on the Mac in 8 shards (`tools/box_run/full600_shard.py`, launched by `tools/box_run/run_shards.sh`) through an ssh tunnel to the box shim.
- The run started 06:01 and stopped at 431 of 600 rows (no traceback in the shard logs).
  I resumed it at 08:24 on the same server process; it finished 08:51 with 600 rows and 0 ERROR answers.
  The server is batch-invariant, so a resume gives the same answers as an unbroken run (measured on 100 rows on 10 Nov; not re-measured on this box).
- File: 236,317 bytes, `tools/finalize_sub.py` validation OK, answers cut 3, sha256 `8518cf9a674190d9be3544a66ae37cf47ee07197098880e9bed1a08401912bec`.
- Logs: `logs/box_run1/legs_s*.log`, `logs/box_run1/legs_resume.log`, answers `logs/test_box_legs.jsonl` (gitignored).

## Labelled score against the board file (same 600 rows, `dev/labels/all.jsonl`)

Command: `.venv/bin/python tools/score_sub_labelled.py <file>`.

| file | code | runtime | rows | Zindi-shaped | board |
|---|---|---|---|---|---|
| `subs/full600_box.md` | e5be785 | box vLLM bf16 | **0.797** | **0.795** | uploaded 2026-11-22: board **0.5866** (best) |
| box run of 4660127 (not kept) | 4660127 | box vLLM bf16 | 0.794 | 0.792 | not uploaded |
| `subs/archive/full600_vllm.md` | f195c40 | Colab vLLM bf16 | 0.779 | 0.785 | 0.5369 |
| `subs/archive/m10_final.md` | 9c23a30 | Colab vLLM bf16 | 0.759 | 0.771 | **0.5508** |

- Against m10_final: 388 of 600 answers differ; 62 rows gain label score and 22 lose it.
- Against the 4660127 box run: 11 answers differ; 3 rows gain and 0 lose.
- Caveat: the label score did not rank the last upload correctly.
  full600_vllm was +0.019 rows above m10_final on labels and 0.014 below it on the board.
  The labels hold only the key values; the board judge also grades completeness, explanation and evidence.
  So the +0.038 rows margin here is evidence, not a forecast of the board.

## What runs where

- Box GPU: free. I stopped the g4g vLLM server and its shim at 08:52 CET and touched `/home/alex/GPU_FREE_FOR_TELCO` (another project waits on that file).
- Mac: nothing of this project is running.
- `scratch/wt_run` is a detached worktree at e5be785 that the shard runner uses; remove it with `git worktree remove scratch/wt_run` when no box rerun is planned.

## Next steps
0. (agent, 2026-11-22) Measured on full600_box (scratch/loss_by_family.py, tools/blame_labelled.py on scratch/full600_box.jsonl): elements OK 1,144, PIPELINE 186 (full600_vllm 240), WRITER 135 (110), DROPPED 38 (41). Draft choice is not the lever: offline re-selection by fact-number coverage (scratch/draft_select.py) 0.7198 -> 0.7247 on drafts (19 up / 13 down), oracle draft 0.7635, final answer 0.7834. Python-only fallback, measured 2026-11-22 (scratch/append_fact.py; build via make_submission --write + finalize_sub, control rebuild of full600_box byte-identical): append the relevant fact line for each ask whose numbers the answer lacks. Zindi-shaped labels 0.795 -> 0.801 at 200 chars (but the finaliser then cuts every evidence claim 240 -> 80 to fit 256 KiB), 0.798 at 120 chars (evidence caps kept, 248,717 bytes). +0.003 labels = ~+0.002 board (ESTIMATE), far under the fit's residual sd 0.018: not worth a slot; file scratch/box_af120_final.md if wanted. Fix 1 of docs/fable_review_2026-11-22b.md SHIPPED in src/ 2026-11-22 (textfacts.cell_table_facts: a PDF table row with its own anchor, a quoted number, a question name plus a word, or 2 question words, is read whatever the caption says): facts-only gate scratch/tf_gate.py on 600 labelled rows +11 elements in 6 rows (568f28d2, 70257725, 7c4fff15, 851c36d1, a9aa8b52, d8a4bdae), 0 lost; tests 119 of 123 as before (the 4 verdict failures exist without the change). No model run yet. Fix 3 SHIPPED 2026-11-22 (textfacts.sentence_facts: a sentence that quotes a question number, or names a question name plus a digit, is kept as an anchor, top 2, even with under 2 shared words): gate against fix 1 +16 elements in 10 rows (41fbafa1, 568f28d2, 5f8d6e69, 70257725, 7c4fff15, 851c36d1, 997501b5, a9aa8b52, d8a4bdae, f10ceec8), 0 lost; tests 119 of 123, the same 4. Fix 2 (question arithmetic chains) measured 2026-11-22 before coding: of the 13 cue rows with a PIPELINE miss, none has its base value in a text source; the two length rows (968e0e92 map scale, cd37a3a8 hose split) need figures printed on the Tombstone JPEGs that OCR misses, the rest are csv/xlsx/sqlite pipelines or no arithmetic. Not built in textfacts; those rows go with fix 6 (OCR). Fix 4 (clock intervals, weekday filter) not built: 1c02e517 is the only interval row with a PIPELINE miss and the other 4 weekday rows are OK, a one-row trigger. Check 1 of the review applied 2026-11-22: tools/match.found2 accepts a number written with an ASCII minus, as the typographic minus already passed; board file subs/full600_box.md 0.795 -> 0.797 Zindi-shaped (rows 0.797 -> 0.800, all in buildings_energy). The label-to-board fit (board = 0.775 x label - 0.064) was made with the old matcher; scores from before and after differ by about this much. Fix 6 (OCR) measured and reverted 2026-11-22: a second tesseract pass (3 x 3 tiles at 2x, psm 11 and 6; scratch/ocr2.py) puts the 15 Tombstone image rows' label elements in the OCR text 22 -> 35 of 46 (distinctive 12 -> 17 of 26), but the text facts gain 1 non-distinctive element, 0 lost (scratch/ocr_gate.py); one-edit fuzzy matching of OCR words adds 0 more. 13 distinctive elements sit in long OCR lines that share no question word, 4 only in lines under 25 chars: a retrieval problem on one map case, not worth a src change. Fix 7 SHIPPED 2026-11-22: keyfacts.key_overlap (in factmodules as 'keyoverlap'): on key-comparison wording (match by, are shared, present in, missing from, one-to-one, in both/all files) the in-scope tables are compared on the id-like column pair with the highest Jaccard overlap (a GUID inside a NeTEx id compares as the GUID; a measure or a species column is no key), stating shared / only-first / only-second, keys in every table, and whether each question-named row's key is in the other table. Facts gate scratch/key_gate.py on 600 labelled rows: fires on 5 rows (d9a580f4, 11d58094, d649ef35, be4f604e, 81ab7dfe), +2 elements in 2 rows (11d58094, be4f604e); tests 121 of 125 (2 new keyfacts tests, red without the GUID and id-like rules), the same 4 verdict failures. Fix 5 (show the counted record) not built: replaying the 29 filtered count ops of 1-3 rows (22 labelled rows) as lookups adds 1 element in 1 row (15328645; scratch/count_rows_reach.py). Fix 8 SHIPPED 2026-11-22: lazfacts states a compound CRS as two systems with their EPSG codes and units (horizontal EPSG:6597, vertical EPSG:6360 on Survey.laz), and new src/techfacts.py states, on decoding or decimal-mark wording, whether a delimited file is valid UTF-8 (else the first bad byte and the encoding that reads it) and each column's decimal comma. Gate on 600 labelled rows: +6 elements in 4 rows (2f7e8409, 42b16149, 69df102e, 9215659b; the 4 LAZ ones all from the CRS parts, in 3 rows); tests 123 of 127, the same 4. Check 7 of the review measured 2026-11-22: the 104 zero-operation rows split into 69 report-only rows (73 PIPELINE elements, weight 0.0367) and 35 rows with table files (20 elements, 0.0086), so 'no plan' on structured rows is small. On report-only rows, 35 distinctive PIPELINE elements sit verbatim in the cited page text; the current text facts (fixes 1 and 3) reach 10; the top 8 sentences instead of 4 would reach 14 at twice the fact text (99k -> 205k chars), not worth it. The rest (recounted 2026-11-22 19:20): 19 are in no page text (tables, figures, computed values), 7 in OCR text, 18 in one sentence that shares fewer than 2 words with the question (a paraphrase), which word overlap cannot find; none is split by a line or page break. IDEA, not built: rerank sentence candidates with a small sentence embedder; needs a rules check on extra models first. Next for the model: the post-write Python check (every asked part present, lead agrees with the computed verdict, else redraft); WAITS for the second Mac (Alex 2026-11-22), runs on Ollama there.

1. (Alex) Evidence-share uploads (docs/queue.md G0), answers byte-identical to the board file: first `subs/box_ev1loc_final.md` (one line, all locators of its source), then `subs/box_ev2_final.md` (two lines). One factor each against 0.5866.
2. (agent, at the end) Final selection: full600_box (or an evidence file if it scores higher) in place of full600_vllm; repo public once in the top 100 (Alex 2026-11-22).
3. (agent) The open item from the struct80 and m10 miss reads stays: missing facts are about 70% of the loss (`docs/m10_misses_2026-11-12.md`).
4. To rerun on the box: start `tools/vllm_serving/serve.sh` in tmux `g4g` on the box, put a worktree of the commit at `scratch/wt_run`, then `tools/box_run/run_shards.sh <arm>` and `tools/box_run/build_sub.sh <arm>` on the Mac (shard -> merge -> `make_submission.py --write` -> `finalize_sub.py` -> score against m10_final).
