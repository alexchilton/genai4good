# Getting correct short answers from a 3B model: what broke and what fixed it (2026-11-07)

Measured on the 8 scored Train questions with qwen2.5:3b, branch `fix`.
Each row is one error seen in a run log, its cause in the code, and the fix.
Fable's review with the full evidence is `docs/ideas/fable-3b-review-2026-11-07.md`.

## The design we ended at

1. Python reads the files and computes every number.
2. The model makes small choices only: fill the plan, pick among at most 40 labels Python offers (a sheet, the places compared, a translated row label).
3. Python writes a numbered fact list: each line names its entity, measure, periods and numbers; Python names the winners.
4. The model writes 1-3 sentences from the fact list, shown four invented worked examples of the answer style.
5. Python drops any sentence with a number that is not in the facts, and puts the verdict word first.

This is the established pattern for table question answering with language models (program-aided answering: the model plans or picks, code computes, the model verbalises, code checks).
We did not start from it: the first versions asked the small model to judge and to write over large raw dumps.

## Errors and fixes

| # | Seen | Cause | Fix |
|---|---|---|---|
| 1 | Answers read like log lines ("zones-2026-06-23.geojson, layer SRC_...: the total of _area_ha where ...") | Python templates wrote the final text (`compose.py`) | The model writes the final text from a fact list |
| 2 | "The supplied data cannot settle this" in front of right numbers | The model was asked whether a 1,500-character fact dump answers the question; a 3B model says no | That frame is removed; only a yes/no verdict leads |
| 3 | The model wrote numbers that are not in the data (0.23 ha, 12.40 GWh) | A writer prompt cannot stop invention | Python drops the sentence that holds the number |
| 4 | London missing from "London or the rest of England" | Changes ranked by word overlap, capped at 3; "England outside London" filled all 3 | One fact line per entity; the model picks the compared places from the labels |
| 5 | 87.56% where the reference has 87.60% | Stored values printed when the Context says "visibly formatted" | The fact list uses displayed values when the Context asks |
| 6 | Concessionary-journey share used instead of journeys | Sheet ranked by question-word overlap; the wrong title had more overlap | The model picks the sheet from the titles (2-4 options) |
| 7 | "Espoo had the fastest growth" with Helsinki's number | The model chose the winner from many lines | Python writes the winner line; the prompt says to keep it |
| 8 | Residential row never read | Finnish label Asuminen; no word match | The model picks translated row labels; the fact shows "Asuminen (= residential)" |
| 9 | The model picked sector rows for a question about the total | Pick prompt had no example of "pick nothing" | A third worked pick example with an empty answer |
| 10 | Join check on the wrong files | The first two tables with the key | The files the question names by kind (point CSV, GeoPackage) |
| 11 | "TPO165.A1 is only in tpo-groups.csv" | An unfiltered lookup printed an arbitrary first row as a fact | Unfiltered lookups give no fact line |
| 12 | 1,791.13 GWh instead of 1,424.36 | The plan picked '2023 (56)', a hidden second series | Second occurrences of a year header are not offered |
| 13 | Empty plan, "no value found" | The plan prompt offered an empty-list exit; the 3B took it on 4 of 8 | At least one operation is required |
| 14 | [z] reason missing | Notes sheets and shorthand lines were never read | Both become guide passages |
| 15 | Area missing from a lookup | The record line kept the first 8 fields; the area was later | The operation's field comes first |
| 16 | Answers as bullet lists, repeated | No length cap | At most 3 sentences, no repeats, list dashes removed |

## Still open

- Ratio questions (41108499, km per journey): no operation divides two cells the plan has not read.
- The guide check still picks the wrong note for 0840316b.
- Model choice: qwen2.5:3b is in use; llama3.2:3b wrote best from clean facts in Fable's test.

## Ablation: the writer without its four worked examples (Train run 7, 2026-11-07)

Same code and facts as run 6; only `WRITE_SHOTS` emptied (log `logs/fix_ab/train7_noshots_qwen2_5_3b.out`).
Full matches with the reference, read by hand: run 6 with examples 6 of 8, run 7 without 2 of 8 (2e0fb2b9, 4abd19dd).
Without examples the model starts with "Yes," on questions that are not yes/no, leaves out asked numbers (8.07%, 31.02 GWh, both dates), and on 1bbb3964 contradicts the facts ("only one reference value present").
The examples teach the answer shape: which numbers to give, in what order, and when no verdict word belongs.
