# All 600 Test questions labelled; where the misses come from (2026-11-14)

Labels: `dev/labels/all.jsonl` (gitignored; evaluation only, never submitted).
600 questions, 588 high confidence, 12 low; built by 7 agents with Python from the sources, scripts in `dev/labels/scripts/`.
20 questions were labelled twice by different agents: all 20 agree in substance (4 differ in wording only).

## Files scored on all 600 (`tools/score_sub_labelled.py`, format-tolerant `tools/match.py`)

| file | rows | case -> domain mean | buildings | transport | greenery | board |
|---|---|---|---|---|---|---|
| m10_final | 0.759 | 0.771 | 0.800 | 0.749 | 0.763 | 0.551 |
| full600_branch | 0.773 | 0.780 | 0.798 | 0.762 | 0.781 | 0.516 |
| full600_main | 0.757 | 0.766 | 0.796 | 0.728 | 0.774 | - |

The label score ranks branch above m10_final; the board ranks them the other way.
The label score checks that the expected values appear in the answer; the Zindi judge scores more than that (level 0.22 lower).
Do not pick an upload by the label score alone.

## Blame on full600_branch (`tools/blame_labelled.py`)

| class | rows |
|---|---|
| OK | 364 (60.7%) |
| PIPELINE: value never in the facts | 149 (24.8%) |
| WRITER: in the facts, never in a model draft | 62 (10.3%) |
| DROPPED: in a draft, removed by Python's checks | 25 (4.2%) (lower bound: traces keep 300 characters of each draft) |

Yes/no verdicts (299 questions carry one): branch right 262, wrong 16, no lead 21; m10_final right 250, wrong 17, no lead 32.

## Pipeline misses: what was measured

- Miss rate by source type (rows with that type): jpg 11/15, html 23/44, sqlite 10/24, pdf 42/110, tif 21/66, md 83/267, csv 53/181, xlsx 10/132.
- Facts are never empty on a pipeline miss; 8 of 149 answers refuse. The pipeline computes something, just not the asked value.
- 79 rows: computed facts, the missing elements are numbers. 25: computed facts, missing words. 33: only quotes in the facts.
- **Rejected hypothesis:** the planner repeating one literal on several columns (`Rue == 'OUTREMONT'`, `Rue_a == 'OUTREMONT'`). 47 rows do it; 34% of them miss vs 40% of the others. Not a cause.
- **Two-number arithmetic:** in 55 of 115 rows a missing number equals a+b, a-b, a*b, a/b or a percentage of two numbers in the facts or question; with labels shuffled across rows, 36-41 match by chance. So about 15-19 rows need one derived figure.
- No single cause covers more than about 20 rows. The Test set is built to find many different weaknesses; fixes must be general and checked on unread rows, never one question.

## Writer: prompt or model? (`tools/writer_ab.py`, `tools/writer_split_ab.py`, `logs/writer_ab.log`, `logs/writer_split.log`)

Same fact lists as the full600_branch run, only the writer rerun.

| arm | 62 WRITER rows complete | elements | 364 OK rows kept |
|---|---|---|---|
| qwen2.5-3b-trim, as built | 0 | 50.0% | 364 (base rerun) |
| qwen2.5:7b (diagnosis only) | 28 | 73.7% | - |
| 3B, every ask written separately | 11 | 58.6% | 347 (17 broken: all split questions) |
| **3B, whole answer + a short write for an ask whose relevant fact's numbers are missing** | **4** | 54.3% | **364** |

The 3B's size is a real limit: a 7B on the same facts completes 28 of 62. Rows with 1 / 2 / 3 / 4+ expected elements are fully right 88 / 64 / 48 / 44%.
Kept: the append rule (`writer.write_answer`, 2026-11-14). Gate: Dev named 1.000, Dev no-file 1.000, synthetic 0.983 (unchanged). Split-every-ask: dropped (net -6).
