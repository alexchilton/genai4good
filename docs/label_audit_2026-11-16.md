# Hand audit of the Test labels (2026-11-16)

Question (Alex): the labels said full600_vllm would beat m10_final; the board says 0.5369 against 0.5508. Are the labels wrong?

## Method

12 labels drawn from `dev/labels/all.jsonl` with `random.seed(20261116)`.
Each value recomputed from the raw files in `data/raw/sources/` with fresh pandas, written from the question text, not from `dev/labels/scripts/`.

## Result: 9 of 12 recomputed and confirmed, 2 verdicts checked by reading, 0 wrong, 1 not checked

| # | ID | question (short) | label | recomputed |
|---|---|---|---|---|
| 0 | 4fa4902f | bikeshare mean cnt, working vs other days | 4584.82, 4330.17 | same, from day.csv and from hour.csv |
| 1 | 5d8c502c | ENB orientation minimising S | X6 4, 32.66 | same (rows 528-531) |
| 2 | f5de2d14 | MT_347 last positive timestamp | 2014-12-18 12:45, No | same |
| 3 | 538aff5b | 75 m circle around WD-10651, planted 2000+ | 4, 33.33% | same (register, EPSG:2056, 12 in circle) |
| 4 | f6242c9d | Central Library 2023 -> 2025 | C2, D2, +100.73, No | same |
| 5 | 8037ac50 | RNB cleanup queues | 19, 17 | same |
| 6 | 35914c48 | objectid join | No, baumnummer, SE-5521, nn-1851 | same |
| 7 | 19c14448 | mix LV95 metres with WGS84 degrees? | No | verdict follows from the files' CRS |
| 8 | 81ab7dfe | energy proxy, all rows vs common cohort | +22.57%, -5.11% | same (Analysis.md convention) |
| 9 | c402917d | how much of Cape Town is green | 1429.8, 438.0 km2 | not checked: labelled low confidence, 'green' is undefined |
| 10 | ac12f62b | ticket price from GTFS fare URL? | No | verdict only |
| 11 | 241eb132 | 69% -> 54% in pp and relative | 15, 21.74 | same arithmetic |

So the label values are not the problem, on this sample.
With 0 errors in 11, the label error rate is below about 24% at 95% confidence (one-sided, 11 trials; 9 of them recomputed): the sample is small.

## What the label score does not measure

- `tools/score_sub_labelled.py` gives a row the share of expected values that appear anywhere in the answer text (`tools/match.py`, word-bounded).
  It is lenient: 'No' matches 'it is not possible to say no more' inside a Yes answer; a bare 4 matches any standalone 4.
- The labels hold the key values only. Questions that ask to 'explain the difference' (row 8) or 'can the rating alone tell us' (row 4) have no element for the explanation.
- The board's metric (Zindi Evaluation page): an LLM judge against checked reference answers and source evidence; correctness and completeness 80%, supporting evidence 20%.
  Our label score has no evidence part and no completeness beyond the listed values.

So the label score is a ceiling on value recall, not a board predictor: 0.77-0.79 on our files against a board of 0.52-0.55.
The differences between our files (0.01-0.03) sit in what it does not see: wording, explanation, evidence.
The judge run (`docs/labels_blame_2026-11-14.md`) graded explanation and evidence, but against these same value-only labels, so it inherits the gap; its +0.008 (90% interval +0.001 to +0.034) was small.
HYPOTHESIS, not checked: the public board scores a subset of Test (the rules say the final ranking uses the full Test set), which adds noise of the same size as these differences.
