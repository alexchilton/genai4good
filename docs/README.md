# docs/ index

- `README.md` (repo root) — the board, the model decision, how it works, what failed and why.
- `docs/lessons/small-model-answers-2026-11-07.md` — what the 3B writer gets wrong and the checks around it.
- `docs/ideas/fable-3b-review-2026-11-07.md` — Fable on why the 3B model's answers were unusable and what to ask it instead.
- `docs/ideas/fable-judge-2026-11-07.md` — Fable's notes on the answer judge.
- `docs/ideas/fable-levers-2026-11-06.md` — eight levers after the context cut, ranked with disproof: Python owns the yes/no verdict and lead word, the evidence line cites the cells behind the answer's numbers, Python finishes comparisons and rounding; then the file types the operation layer cannot open (about 140 of 600 questions).
- `docs/ideas/fable_ideas_2026-11-05.md` — Fable's ranked plan of 2026-11-05 (Train and Test have different shapes; guides settle the trap questions). `src/guides.py` follows its section 0 (568 of 600 Test questions cite a guide).

## Board history
- 2026-11-06 ~14:40 CET: v1 (`submissions/v1.md`, qwen3:1.7b, deterministic row retrieval + model code, 260 of 600 answers insufficient or failed) **0.0997**. Top: 0.3598.
  The same answers with 1-12 evidence lines per question failed twice ("An unexpected error has occurred during scoring"); the one-evidence file scored.
- 2026-11-07: v7 (qwen3:1.7b, Python-written answers, answers capped at 600 characters) **0.1127**. The 9,467-character version failed in scoring first.
- Since then no submission: the qwen2.5:3b pipeline is being fixed family by family (`logs/batch_ledger.md`) before the next full 600.
