# Getting correct short answers from a 3B model: what broke, what fixed it, what did not (2026-11-07)

Measured on the 8 scored Train questions and the generated synthetic set (`dev/dev_synth.jsonl`) with qwen2.5:3b, branch `fix`.
Each row is one error seen in a run log, its cause in the code, and the fix.
Fable's reviews with the full evidence: `docs/ideas/fable-3b-review-2026-11-07.md` (root causes, the design) and `docs/ideas/fable-judge-2026-11-07.md` (the judge, the next changes).

## The ten lessons, short

1. **A small model cannot be the calculator, the judge and the writer at once.** Python computes, the model picks and words, Python checks. This is the established program-aided table-QA pattern; we arrived at it after the opposite failed (1/8 Train).
2. **The model writes the final text, with worked examples.** Python templates read like log lines (row 1). With 4 invented few-shot answers the 3B wrote 6/8 right; the same code without the examples wrote 2/8 (ablation below). The examples teach shape: which numbers, what order, when no Yes/No belongs.
3. **Never let the writer choose among many numbers.** It copies a loser's number (row 7). Python names the winner, and for "which city had the largest" questions the writer only sees the winner's lines.
4. **A number check is necessary but not sufficient.** Python drops a sentence whose number is not in the facts (row 3), and checks the sign (row 18). It cannot catch a right number given to the wrong place; that needs an attribution check (open).
5. **Most wrong answers were wrong input, not wrong writing.** Of the misses after run 6, every one came from Python giving the writer the wrong table or no fact: header detection, sheet ranking, a passage budget, a filter on the wrong table (rows 17-28). Read the fact list in the log before touching a prompt.
6. **Small picks work, big picks fail.** The 3B picks well among 2-10 short labels (places, translated row labels). Among 20 long sheet titles it chose the wrong sheet in 3 of 3 cases, and a long label can truncate its JSON reply (rows 22-23). Python now ranks sheets itself (row 25).
7. **Synthetic twins catch what 8 Train rows cannot.** Each Train failure got a generated twin with pandas-computed answers. The twins found a header bug no Train file showed (row 27) and proved the sheet fix was not special-cased to Train.
8. **Know the real limits.** The rules allow 15 calls and 12,000 generated tokens per question and do not limit input. We use 3-5 calls and 300-510 tokens. Every other budget (the 7,000-character passage budget, the 300-token pick cap) was ours and two of them caused failures (rows 20, 22).
9. **Stop after three failed attempts on one problem.** Sheet choice took five attempts (word weights, rarity weights, phrases, model pick by name, model pick by id); the sixth, a measure-head rule, was designed from what the five showed (row 25).
10. **A judge must be calibrated against hand labels before it is trusted.** The first judge scored no wrong answer as right but 7 of 24 right answers as wrong (judge section).

## The design we ended at

1. Python reads the files and computes every number.
2. Python ranks the sheets: the sheet's measure (its title before "on / by / for / in") against the question's words, then the places the question names, then word counts.
3. The model makes small choices only: fill the plan, pick among a few labels Python offers (the places compared, a translated row label, one of 2-4 tables holding the same rows).
4. Python writes a numbered fact list: each line names its entity, measure, periods and numbers; Python names the winners; shorthand codes the question names come with their definition and the matching workbook note.
5. The model writes 1-3 sentences from the fact list, shown four invented worked examples.
6. Python drops any sentence with a number (sign included) that is not in the facts, and puts the verdict word first.

## Run history

| run | change | Train (of 8, by hand) | synthetic |
|---|---|---|---|
| templates (`compose.py`) | Python writes the text | 1 | |
| 1-4 | model writes from a fact list; displayed values; one line per entity; sheet and place picks | 5 | |
| 5 | translated row labels, total row | 5 | |
| 6 | winner-only lines; label-name pick fix; signed number check | 6 | |
| 7 | run 6 without the 4 writer examples (ablation) | 2 | |
| 8 | header text rule, model sheet pick, filters moved to the op's table, code facts | 6 (0840316b gained, 2e0fb2b9 lost) | |
| 9 | sheet-pick examples, pick token cap by label length | 6 | 0.765 of 22 |
| 10 | sheet pick by short ids, Python year check, leaders kept | 6 | 0.775 of 23 |
| 11 | measure-head sheet ranking replaces the model pick; year-header fix | 6 | 0.790 of 23 |
| 12 | ratio of two measures with title units; named-place correction of the place pick | 7, and 41108499 half (6.07 km right, survey year wrong) | 0.877 of 23 |
| 13-14 | evidence lines from the ratio, code facts and change lines; years not counted as evidence numbers | 7, and 41108499 half; run 14 0840316b lost the "[z] means not applicable" wording | 0.877 of 23 (run 13) |
| 15 | question-intent operations (most common, percentage, days between dates); an operation moves to its filter's table | 7, and 41108499 half; 0840316b reason is the split note, not [z] | 0.920 of 23. Dev named 0.667 -> 1.000, Dev no-file 0.500 -> 0.917 (compose: 1.000, 0.708). Of these, dev07, dev11, dev07n and dev11n come from the checker accepting "no" for 0, not from the pipeline |
| 16 | register by its noun (key values matched to another table's column); ISO dates read year first | 7, and 41108499 half (unchanged) | 0.927 of 25 (syn24, syn25 new, both right). Dev named 1.000, Dev no-file 1.000 |
| 17 | guide quote keeps the sentences that match the question, not the first 300 characters | 8 (41108499 now says calendar year 2024; 0840316b's reason is still the split note, not [z]) | 0.927 of 25. Dev named 1.000, Dev no-file 1.000 |
| 18 | Fable's missing twins (syn26-29); join and duplicate facts name the ids; contradiction check with a one-sentence rewrite; GTFS weekday join | 8 (unchanged) | 0.937 of 29 (syn26-29 all right). Dev named 1.000, Dev no-file 1.000 |

## Errors and fixes

| # | Seen | Cause | Fix |
|---|---|---|---|
| 1 | Answers read like log lines ("zones-2026-06-23.geojson, layer SRC_...: the total of _area_ha where ...") | Python templates wrote the final text (`compose.py`) | The model writes the final text from a fact list |
| 2 | "The supplied data cannot settle this" in front of right numbers | The model was asked whether a 1,500-character fact dump answers the question; a 3B model says no | That frame is removed; only a yes/no verdict leads |
| 3 | The model wrote numbers that are not in the data (0.23 ha, 12.40 GWh) | A writer prompt cannot stop invention | Python drops the sentence that holds the number |
| 4 | London missing from "London or the rest of England" | Changes ranked by word overlap, capped at 3; "England outside London" filled all 3 | One fact line per entity; the model picks the compared places from the labels |
| 5 | 87.56% where the reference has 87.60% | Stored values printed when the Context says "visibly formatted" | The fact list uses displayed values when the Context asks |
| 6 | Concessionary-journey share used instead of journeys | Sheet ranked by question-word overlap; the wrong title had more overlap | The model picks among 2-4 tables that hold the same rows (still in use); for choosing among many sheets see rows 22-25 |
| 7 | "Espoo had the fastest growth" with Helsinki's number | The model chose the winner from many lines | Python writes the winner line; for "largest" questions the writer sees only the winners' lines |
| 8 | Residential row never read | Finnish label Asuminen; no word match | The model picks translated row labels; the fact shows "Asuminen (= residential)" |
| 9 | The model picked sector rows for a question about the total | Pick prompt had no example of "pick nothing" | A worked pick example whose answer is the total row |
| 10 | Join check on the wrong files | The first two tables with the key | The files the question names by kind (point CSV, GeoPackage) |
| 11 | "TPO165.A1 is only in tpo-groups.csv" | An unfiltered lookup printed an arbitrary first row as a fact | Unfiltered lookups give no fact line |
| 12 | 1,791.13 GWh instead of 1,424.36 | The plan picked '2023 (56)', a hidden second series | Second occurrences of a year header are not offered |
| 13 | Empty plan, "no value found" | The plan prompt offered an empty-list exit; the 3B took it on 4 of 8 | At least one operation is required |
| 14 | [z] reason missing | Notes sheets and shorthand lines were never read | Both become guide passages |
| 15 | Area missing from a lookup | The record line kept the first 8 fields; the area was later | The operation's field comes first |
| 16 | Answers as bullet lists, repeated | No length cap | At most 3 sentences, no repeats, list dashes removed |
| 17 | 'London' picked as 'England' | The pick schema let the model return any label for the words "London" | When the model's own words equal a label, that label is used |
| 18 | "The percentage-point change was +12.40%" kept although the fact is -12.40% | The number check ignored the sign | Signed match: "+12.40" fails against -12.40; "fell by 12.40%" passes |
| 19 | 41108499 read bus05 sheets with columns named `17.3`, `24.3`, `[z]` | A data row with "[z]" cells counted as a header (3 text cells) | Header text must contain letters and must not be a shorthand code |
| 20 | 0840316b: "[z] ... zero share" with no definition in the facts | The 7,000-character passage budget dropped the "[z] = not applicable" line; our budget, not a rule | `code_facts`: a code the question names gets its definition and the Notes row with the question's year, outside the budget |
| 21 | 0840316b: all 16 rows of a table, first row 2005 | The plan filtered T2 on `T1.row_label == '2022'`; filters naming another table were silently ignored | A filter on another table's column that this table also has is moved to this table |
| 22 | 2e0fb2b9 run 8: "pick tables: failed JSONDecodeError" | The pick copies a 150-character title per choice; the 300-token cap cut the JSON | The cap scales with label length |
| 23 | 2e0fb2b9 and 41108499: the model picked a local-authority sheet and vehicle kilometres | 20 long, look-alike titles is too many for the 3B (0/3 right with names, with ids, with examples) | The model sheet pick is removed (row 25) |
| 24 | 41108499 F1 "England = 63, row_label = 2,025; change +1,962" | `derive_changes` treated the label column as a period | The label column is never a period |
| 25 | The right sheet ranked 9th-15th of 58 | Word counts cannot separate "Passenger kilometres" from "Vehicle kilometres" or "per head" | Measure-head score: +1 per title measure word in the question, -1 per missing one, neutral when under half matches (another language); then named places; then word counts. All 12 Train and synthetic sheet questions get their sheet into the 8 slots |
| 26 | syn17-20: the German-titled energy block dropped out | The measure penalty sank "Energieverbrauch nach Stadt" | The half-match rule above, plus the named-place key ("Northtown" is in the block) |
| 27 | syn21-23: sheet BUS01a never became a table | A data row "2019 ... 2133" had two 4-digit cells and counted as a year header, so every row became its own header | A year header needs >= 2 increasing years 1950-2050 outside the label column |
| 29 | 41108499: no km-per-journey number at all | No operation divided two sheets' cells; the units ("billions", "millions") sit in the row above the header | `ratio_of_measures`: the two best measures that hold the named place and year, "X per Y" puts Y in the denominator, units from the raw title: 22.3 billion / 3,672 million = 6.07 |
| 30 | 2e0fb2b9 run 11: "against England 85.18%" for London | The 3B picked "England" for "the rest of England" and dropped London | Python corrects the pick: a place the question names verbatim is in; a place inside "the rest of / outside / excluding X" maps to the option holding X and a complement word |
| 31 | 41108499 and 0840316b: the right answer cited the plan's useless lookup (bus08) as evidence; the 0.2 evidence share lost | The ratio and the code facts added fact lines but no evidence line | Each adds its own: the two cells the ratio divides (bus01.ods BUS01a P29, as the reference), the Notes row and shorthand line it quotes (bus04ii.ods, as the reference) |
| 32 | 2e0fb2b9 cited BUS01d | The evidence line with most of the answer's numbers goes first; the years 2019 and 2025 counted as numbers, and the change line lacked the "87.60% of 2019" ratio | Years are not counted; change lines carry the period ratio |
| 33 | 1bbb3964 cited an arbitrary tpo-groups.csv row | An unfiltered lookup still produced an evidence line (row 11 removed only its fact line) | Unfiltered lookups give no evidence line either |
| 34 | dev03: "the most common type is shared by all records" | The 3B planned "which type is most common" as count_distinct plus share | "most common / most frequent" in the question adds a `most_common` operation on the planned field |
| 35 | dev06: "147 records where type is Area", no percentage | "what percentage ... have Area" planned as a filtered count | "what percentage / share / proportion" adds a `share` operation with the same filter |
| 36 | dev08n: "No value found for TPO453's made date" | The plan read one table and filtered it on another table's reference column, so the lookup returned arbitrary rows | "how many days from X to Y" adds `date_diff_days` on every table that holds the record and two date columns starting with X and Y; an operation whose filter column exists only in another table, which also has the operation's field, moves to that table |
| 37 | dev07, dev11: "No trees have a felled date" scored wrong for an expected 0 | The Dev checker wanted the digit 0 | The checker accepts no / none / zero for 0. A checker fix, not a pipeline fix |
| 38 | dev02n: "The order register contains 1,571 distinct references" (449) | No file named; the plan counted tpo-trees.csv, one row per tree. Nothing in the file names or the SourceGuide says which file is the order register | "the X register / schedule": the table whose key values are the values of another table's column ending in X. Measured: 295 of 449 trees-dataset references are tpo-groups `tree-preservation-order` values, 0 of 1,571 tpo-trees references are. Synthetic twin syn24 (licences / premises.licence / inspections) |
| 39 | syn25: 735 days where the answer is 499 | `pd.to_datetime(dayfirst=True)` read ISO 2022-12-04 as 12 April. Liverpool's 2018-04-20 passed only because 20 cannot be a month | ISO dates are read year first, other strings day first. Found by the synthetic twin, not by Train or Dev |
| 40 | 41108499: "calendar year 2025" for the survey | The guide fact line was the note's first 300 characters; "the calendar year 2024" came after it. The guide step itself had read 2024 | `guide_quote`: the note's sentences ranked by shared measure words with the question, kept in their order, up to 400 characters |
| 41 | syn26: "No, neither file contains duplicate reference values" with F2 = 1 duplicate | Fact lines "1 values occur more than once" and "0 values ..." side by side; the 3B merged them. A whole-answer rewrite at temperature 0 came back identical | Zero reads "has no duplicate", a positive count reads "HAS duplicate ... (HY017 occurs 2 times)". Python flags a no / none / neither clause that shares two measure words with a positive fact clause (one shared word, the field name, fired on dev11); only that sentence is rewritten, with one invented example, against that fact; a rewrite that still clashes or names 'fact' / F-ids is dropped |
| 42 | syn29: "No trips run on Saturdays" (23) | GTFS weekdays live in calendar.txt, trips in trips.txt; the plan counted the 3 calendar rows | "on <weekday>s" with a calendar table (that weekday + service_id) and a trips table: count trips per service running that day |
| 28 | syn19 scored wrong although the answer said "decreased by 302.40 GWh" for -302.4 | The synthetic checker required the sign | The checker accepts the number when words carry the sign |

## Tried and did not work (sheet choice, rows 22-25)

| attempt | measured | why it failed |
|---|---|---|
| title words weighted 3x | 41108499 still out of the slots; 2e0fb2b9's sheet fell to 13th | long local-authority tables match place words in their row labels |
| rare-word (IDF) weights | needed sheets 11th-29th | "kilometre" is shared by vehicle- and passenger-kilometre sheets |
| two-word phrase bonus | 41108499 12th | phrases match many titles |
| model picks among 20 titles by name | 0/2 right, one JSON truncated | too many long options for a 3B |
| model picks among 20 titles by id | 0/2 right (BUS02c_km again; no pick for 2e0fb2b9) | the choice, not the format, is too hard |

## Ablation: the writer without its four worked examples (Train run 7)

Same code and facts as run 6; only `WRITE_SHOTS` emptied (log `logs/fix_ab/train7_noshots_qwen2_5_3b.out`).
Full matches with the reference, read by hand: run 6 with examples 6 of 8, run 7 without 2 of 8 (2e0fb2b9, 4abd19dd).
Without examples the model starts with "Yes," on questions that are not yes/no, leaves out asked numbers (8.07%, 31.02 GWh, both dates), and on 1bbb3964 contradicts the facts ("only one reference value present").

## The judge (`src/judge.py`, Fable's design)

Python matches every number and date at the reference's decimals; a local qwen3-coder:30b lists the reference's elements before it sees the answer, then grades verdict, winner and reason elements with a span Python checks is in the answer; an extra number or a contradiction caps the score at 0.5.
It never runs on Test material.
Calibration against 24 hand labels (runs 6, 7, 8): no wrong answer scored right; 7 right answers scored too low, from four rubric faults:
the question's own period listed as a required element, method notes ("British National Grid") listed as required reasons, a Yes/No verdict invented for a question without one, and a correct extra year counted as a contradiction.
All four are fixed, plus one more: a "verdict" the reference does not open with is graded as a finding, not dropped (1bbb3964 had nothing left to grade).
Recalibrated on runs 6, 7, 8 and 12 (32 answers): 30 agree with the hand labels.
The two others: run 7 06ffb5b9 "Yes, 3.48 hectares" (the judge says right, the hand label said wrong for the stray "Yes,"; a label call) and run 6 2e0fb2b9, where the 30B reported a contradiction that is not there (both texts say England outside London is closer).
The judge is frozen at that: further rubric edits moved the misreading between rows rather than removing it.
It is a second opinion; hand reading and the synthetic checks stay the gate.

## Still open

- 0840316b's reason: the answer gives the split note, not "[z] means not applicable".
- Attribution check: a right number given to the wrong place passes the number check.
- Model choice: qwen2.5:3b is in use; llama3.2:3b wrote best from clean facts in Fable's test.
