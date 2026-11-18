# Label score vs board, every upload we have the file for (2026-11-18)

Label score: `tools/score_sub_labelled.py` on `dev/labels/all.jsonl` (600 rows), Zindi-shaped (case -> domain -> mean).
C4W (board 0.3622) is left out: its upload file is on no branch.

| file | label | board | board minus fit |
|---|---|---|---|
| submissions/v1.md | 0.225 | 0.0997 | -0.011 |
| submissions/v7.md | 0.229 | 0.1127 | -0.001 |
| submissions/v11.md | 0.528 | 0.3691 | +0.024 |
| submissions/v28.md | 0.689 | 0.4719 | +0.002 |
| subs/archive/full600_branch.md | 0.780 | 0.5162 | -0.024 |
| subs/archive/full600_vllm.md | 0.785 | 0.5369 | -0.007 |
| subs/archive/m10_final.md | 0.771 | 0.5508 | +0.017 |

Fit: board = 0.775 x label - 0.064; correlation 0.996 over 7 points; residual sd 0.018 board points.
Among the three top files the label ranking is reversed (correlation -0.54): the labels cannot rank files within about 0.03 label points.
`subs/full600_box.md`, label 0.795, predicts 0.552 +- 0.018 against m10_final's 0.5508: a coin flip. Not uploaded.

Rule from this: a candidate is worth an upload only with a label lead of about +0.05 over m10_final (label 0.82 or more), about 2 residual sd.
The residuals are not explained by answer length (about 50 words everywhere), evidence citing (all files 1.00), numbers (1.00) or refusal rate (0.07-0.12, no pattern): what the board judge rewards beyond the key values is still unmeasured.
