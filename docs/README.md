# docs/ index

The plan and todos up to the next upload (owners: agent, teammate, Alex) are in the root `README.md`, section "Plan to the next upload".

- `HANDOFF.md` (repo root) — current state: the board (team best `subs/t6_mcpm_r_final.md` 0.6347, Tanmay 2026-11-26; our best `subs/full600_box.md` 0.5866; ev1loc null 0.582781), labels against the board file, what runs where, next steps.
- `tools/box_run/` — run 600 Test rows on the box vLLM from the Mac in 8 shards (`run_shards.sh`), then build, finalize and score the file (`build_sub.sh`).
- `docs/report_retrieval_2026-11-13.md` — branch `alex/report-retrieval`: report-text retrieval fixes and Python figure arithmetic; checked on 36 rows only, not gated.
- `docs/struct80_2026-11-13.md` — the 80 structured transport rows (STATS19, bikeshare, metropolitan GTFS) read one by one: about 0.68; four groups of loss (figure never computed 15 rows, junk filters from question numbers about 11, wrong or contradicted verdict lead about 11, unused notes 3) and the fixes that look sensible. Nothing implemented.
- `docs/m10_misses_2026-11-12.md` — `m10_final.md` (board 0.5508) graded by hand on the fresh 39: strict 0.74; about 70% of the loss is missing or wrong information, 30% writing; transport by family (report text 36 rows, 0.375 on the sample).
- `docs/test_sample_2026-11-09.md` — 40 fresh Test rows labelled by hand: v33 0.746 there vs 0.943 on the old 35; failures by class (facts missing 10, facts wrong 1, written wrong 5) and by cause.
- `docs/SOLUTION.md` — draft documentation for the Zindi code review (model, limits, Train/Test separation, how to reproduce); TO FILL slots for Alex and the teammate.
- `docs/competition/README.md` — the prize path: Zindi top 100 -> panel (20 semi-finalists) -> 9 finalists ($10k prototype grant each) -> 3 winners (up to $30k pilot through 2027); a narrative proposal is also required by 13 Dec. Saved rules, use cases and pages beside it.
- `docs/competition/application_checklist.md` — what the application still needs: the narrative proposal (done per Alex 2026-11-22: the use case is added on GitHub; draft in docs/proposal/), GENIE.AI (required), licences (qwen2.5:3b is research-licensed), team details, the 19 Nov Q&A.
- `docs/proposal/narrative_draft.md` — draft 1 of the narrative proposal (Pristina), every portal section with its character count (`count.py`); `architecture.png` / `.pdf` / `.dot` the required diagram.
- `docs/competition/use_cases.md` — the three city use cases side by side and how each fits our pipeline (Rivne energy first, Pristina transit second).
- `docs/queue.md` — every open idea with its status; measured nulls keep their number (G0 evidence share, G1 post-write check, G2 null, G3 sentence rerank).
- `docs/label_board_calibration_2026-11-18.md` — label score vs board on every upload: board = 0.775 x label - 0.064, residual sd 0.018; an upload needs a label lead of about +0.05.
- `docs/labels_blame_2026-11-14.md`, `docs/label_audit_2026-11-16.md` — blame classes (OK / PIPELINE / WRITER / DROPPED) on 600 labels; 12 hand-recomputed labels, 0 wrong.
- `docs/fable_review_2026-11-22b.md`, `docs/fable_ideas_2026-11-22c.md` — Fable's fix list (fixes 1-8) and ranked ideas of 2026-11-22; outcomes in `docs/queue.md`.
- `notebooks/01_one_question_end_to_end.ipynb` — one question step by step, plus sections 10-11: every board score, what worked, what failed with its number (built by `notebooks/make_nb01.py`).
- `README.md` (repo root) — the board, the model decision, how it works, what failed and why.
- `docs/lessons/small-model-answers-2026-11-07.md` — what the 3B writer gets wrong and the checks around it.
- `docs/batch_ledger.md` — every batch of Test questions read against our answers: each miss, its class and the fix.
- `docs/ideas/fable-strategy-review-2026-11-07.md` — Fable on the strategy after v10: submit early, label 30 yes/no rows, a refusal guard, single-value fact lines, weight-ordered batches.
- `docs/ideas/fable-3b-review-2026-11-07.md` — Fable on why the 3B model's answers were unusable and what to ask it instead.
- `docs/ideas/fable-judge-2026-11-07.md` — Fable's notes on the answer judge.
- `docs/ideas/fable-levers-2026-11-06.md` — eight levers after the context cut, ranked with disproof: Python owns the yes/no verdict and lead word, the evidence line cites the cells behind the answer's numbers, Python finishes comparisons and rounding; then the file types the operation layer cannot open (about 140 of 600 questions).
- `docs/fable-zindi-levers-2026-11-08.md` — Fable's review of the next levers after v23: refusal sources in the verdict reason and the retry, evidence order, drafts + selector (done: f23660d), then a writer LoRA.
- `tools/vocab_trim/README.md` — how `qwen2.5-3b-trim` is built from Ollama's qwen2.5:3b blob, with both sha256 values.
- `dist/data-cache.tar.gz` — our parsed-file and OCR caches for the team (made from Test sources: private repo only).
- `docs/ideas/fable_ideas_2026-11-05.md` — Fable's ranked plan of 2026-11-05 (Train and Test have different shapes; guides settle the trap questions). `src/guides.py` follows its section 0 (568 of 600 Test questions cite a guide).

## Board history
- 2026-11-06 ~14:40 CET: v1 (`submissions/v1.md`, qwen3:1.7b, deterministic row retrieval + model code, 260 of 600 answers insufficient or failed) **0.0997**. Top: 0.3598.
  The same answers with 1-12 evidence lines per question failed twice ("An unexpected error has occurred during scoring"); the one-evidence file scored.
  HYPOTHESIS (unverified; those files' sizes were not recorded): the failures were the 256 KiB file limit, Zindi's only stated requirement (Alex, 2026-11-09), not the evidence lines. `make_submission.py --write` now refuses a larger file.
- 2026-11-07: v7 (qwen3:1.7b, Python-written answers, answers capped at 600 characters) **0.1127**. The 9,467-character version failed in scoring first.
- 2026-11-08 ~01:10 CET: v11 (qwen2.5:3b writes from Python's facts; commit ba38e3f; v10 with 223 flagged rows re-answered) **0.3691**, rank 1 of 24 (#2 0.3598).
  v10 itself (the same pipeline before the writer families, 151 "does not give" answers) was not submitted.
- 2026-11-09 ~01:30 CET: v28 (commit f73fcdc, all 600 rows on the writer fixes L1-L4 and clause trimming; 63 refusal-style answers) **0.4719**, rank 1 of 40; by 14:00 rank 3 (Nessrine 0.6776, AryanMashalkar 0.5107).
- 2026-11-12 ~23:25 CET: m10_final **0.5508** (rank 12). 2026-11-14: full600_branch 0.5162; full600_vllm 0.5369 (reported 11-16).
- 2026-11-22 ~13:40 CET: full600_box **0.5866**, the best so far (code e5be785, box vLLM bf16).
- 2026-11-23 ~01:10 CET: box_ev1loc 0.582781, null (-0.0038). 10 of 22 uploads used.
