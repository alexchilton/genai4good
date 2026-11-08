# Is batch-by-family the best way? Strategy review, 2026-11-07 (evening)

Written by Fable from the `fix` worktree at commit 4d45c82 plus the uncommitted `bound_numbers` and max/min/mean/sum diff.
Read: README, `logs/batch_ledger.md`, the four earlier reviews, `src/ops.py` (plan_and_run, plan_schema), `src/agent.py` (answer, write_answer, bound_numbers), `src/make_submission.py`.
Measured: `logs/test_v10.jsonl` (mtime 21:40 CET, 165-171 rows while I read, the run is still appending), `data/raw/Test.csv`, `SourceManifest.csv`, `logs/test_v8.jsonl`, `dev/test_expected.jsonl`.
Skipped: no model call, no run, no edit to `src/`; no Test answer was judged by me against a source, so every "right/wrong" below is a proxy (refusal phrasing, empty facts, plan shape), not a score.
Family counts in this file use my own extension mapping over non-guide files and differ from the ledger's buckets; Context strings are used where the mapping matters.

## Direct answer

No, not as it is run today.
The batch loop is the right debugging unit, but three things around it are wrong: the batches are ordered by file family instead of score weight, the full 600 is held back although it costs 1.9 hours of machine time (171 rows at 11.7 s mean), and the regression gate is saturated (1.000 / 1.000 / 0.983 for 13 runs) so it cannot see that v10 changed the number set of 117 of 168 answers it shares with v8.
The planner is not the right architecture: 91% of the predicate values it picks are substrings of the question, 81% of its ops are lookup or count, and Python already overrides its op choice in 15 repair blocks.
The single rule with the widest reach is `cannot_determine -> No`: it sets the lead on 62 of 79 No-leads, the guide call itself decided 7 of 81 yes/no rows, and the rule rests on 18 labelled rows.
The board has not seen this pipeline at all; the first thing to spend is one submission slot.

## Measurements (logs/test_v10.jsonl, 165 rows unless stated; Test.csv 600)

| what | number |
|---|---|
| time, budget | 11.7 s mean per row (600 rows about 1.9 h); 2.9 calls mean, 7 max; 222 tokens mean, 546 max, of 15 / 12,000 |
| plan ops | 483 ops: lookup 290, count 99, count_distinct 16, count_blank 16, count_duplicates 15, change 12, share 6, sum 5, mean 3, group_stat 4 |
| plan shape | 139 rows with ops: 95 lookup/count-only, 39 of those with no filter at all; 26 rows with no ops (24 empty facts); 21 lookup/count-only plans whose question has largest/smallest/mean/total |
| predicates | 334 filter values; 304 (91%) are substrings of question plus Context |
| lookups | 319 ops return row dumps, 3.4 rows mean, 109 single-row; 35 of 165 first evidence lines are `lookup in Tn ... {"rows": [...` JSON |
| yes/no | 298 of 600 questions match YES_NO; in v10 86 leads: No 77, Yes 9; guide verdict on 81 yes/no rows: cannot_determine 66, no 4, yes 3, numbers_only 8 |
| No-lead source | 79 No-leads: 62 from `cannot_determine -> No`, 4 from a guide no, 12 from Python checks, 1 other |
| refusal phrasing | 37 answers ("does not provide", "cannot determine", ...), 29 of them with non-empty facts; score weight 0.065 of the 0.309 these rows carry; empty facts 24 rows, weight 0.033; union 0.092 (30% of the v10 weight) |
| v8 -> v10 | 168 shared ids: 6 identical answers, 51 same number set; refusal appeared in 29 (22 with facts), disappeared in 9 |
| labelled 35 | 8 in v10 so far: 4 hit, 4 miss (39bbd4e0 68.91 missing, 29d5566f, 12899bc7, 371cf691) |
| ledger | 90 entries: PY 32, MISSING 35, PROMPT 14, mixed 9; 25 fixed, 35 open; 88 ids touch 55 of 155 cases and 27 of 58 Contexts; 396 rows share a touched Context; 204 rows in 31 untouched Contexts carry weight 0.349 |
| question patterns (600) | named entity 221, how many 150, two questions 149, premise ("colleague says", "can I just") 107, share 84, total 64, mean 59, change 52, max/min 48 |
| per-case weight | a 1-question transport case is 0.0081; a question in the 36-row inventory case is 0.0017 |

Untouched Contexts by weight: inventory exports (0.0625, 36 rows, 1 ledgered), Capital Bikeshare (0.0488, 24 rows, 0 ledgered, 3 of 9 v10 answers refuse), SNCF XML (0.0407, 5 rows, 2 of 5 refuse), metropolitan GTFS (0.0305, 15 rows), map sheets JPG (0.029, 15 rows, 2 of 2 empty facts), ElectricityLoadDiagrams (0.0278, 24 rows), UBES (0.0185, 16 rows, 4 of 8 refuse).

## 1. Batch-by-family and the remaining time

The 45 minutes per batch is tracing time, not compute; the machine answers 600 rows in under 2 hours.
43 batches at 45 minutes is 32 hours of tracing for about 36 days, so the loop fits, but its yield is unmeasured: every "7 of 10" in the ledger is a reading, and only 8 of the 35 labelled rows have reached v10 so far.
Order by family has put 60 of 66 raster rows (weight about 0.06) ahead of 24 Capital Bikeshare rows (0.049) and 36 inventory rows (0.0625) that are untouched.
The fixes are regex per question shape (15 repair blocks in plan_and_run, 10 question regexes in agent.py); 35 ledger entries are still open and MISSING (35) outnumbers PY (32), so the backlog is capabilities, each worth 1-2 rows.
Better: keep the batch as the unit, but pick each day's 10 from the nightly full run by weight times signal (refusal with facts, empty facts, unfiltered plan), and submit the full run every third day.
The three changes that touch the most rows are the lead rule (about 230 of 600 yes/no leads come from it), refusal with facts present (29 of 165, about 100 of 600 by extrapolation), and single-value fact lines (319 row dumps).

## 2. The 3B planner

The data says the planner is a copier with a weak op slot.
Its predicates are 91% question substrings that Python's `candidate_predicates` already listed; its op is lookup or count 81% of the time; 39 of 139 plans are whole-table reads; Python then appends most_common, share, max/min/mean/sum, group_stat, column_profile, count_blank, date_diff, GTFS day joins, join pairs and retargets.
The one slot where the model adds information is table and column choice, and the earlier review measured that a pick among 10-19 options scores 8 of 9 while a flat enum of 40-128 entries fails.
So: Python derives the op set from the question (the repair regexes already do, as repairs), Python builds the predicate list, and the model only picks the table, the column and a foreign-language row label among at most 10 candidates (`ground.pick`), never an op.
Smallest test, no model needed for the planner part: replay the v10 ids with the plan call removed (ops from the repair blocks plus one filtered lookup per candidate predicate) and diff the numeric values in `facts` against v10; count rows that lose a value.
HYPOTHESIS: fewer than 10% of rows lose a value; if more do, the planner's table choice is doing work and stays as a pick.

## 3. Daily submissions

The pipeline that has been fixed all day has no board number; v7 (qwen3:1.7b, Python prose) is the last one at 0.1127.
20 slots over 36 days means slots, not days, are the limit.
Spend them like this: 1 slot for the full v10 the moment it finishes; 1 slot resubmitting the identical file to measure judge noise (if the board forbids a duplicate, skip); 2 slots for domain probes; then one full run every 3 days (about 10 slots); 5 held for the last week.
Domain probe: domains weigh equally, so a file in which one domain's 600-row answers are replaced by the null sentence scores total minus that domain's third; two probes give all three domain scores, and the three parts summing to the full score within noise is the calibration of the offline readings.
HYPOTHESIS on rules: a null answer is not hand-coding an answer, but confirm on the Zindi rules page before the first probe.
Record every submission in docs/README with the commit, the file size, and the three derived domain numbers.

## 4. Systematic issues the ledger patches row by row

The pruner matches number strings, not values: 40.73 ha vs 0.41 km² (0c8afc53), 2021 inside a file name (1f1d2109, 4400acff, 14703786), 105 inside `105_Number` (17c8a8c6) are four exceptions to one defect; when every sentence is pruned the no-value path writes a refusal although the value is in the facts (9 rows start "does not give" in v10, 7 with facts).
Row dumps as facts: the PROMPT class (23 of 90 entries: wrong year, swapped shares, a cell copied from a neighbouring row) is what a 3B does with a 5-row JSON dump; on single-value fact lines the earlier review measured 9-10 of 10 numbers copied.
The lead monoculture: 77 No against 9 Yes, 62 of them from a rule fitted on 18 labelled rows chosen by the labeller; the guide call that was meant to decide returns cannot_determine on 66 of 81.
The gate is saturated: Dev has been 1.000 / 1.000 / 0.983 for 13 runs while Test answers churn (number set changed in 117 of 168 shared rows between v8 and v10, most in rows no batch targeted), so "full regression before each commit" is not checking anything that moves.

## Recommendations, ranked

1. Submit, then probe.
   Mechanism: the board calibrates every offline reading; two domain-blank files give per-domain scores.
   Evidence: zero submissions of the qwen2.5:3b pipeline; weight 0.092 of v10's 0.309 is refusal or empty, so a board number tells whether the other 0.217 is right.
   Smallest test: `make_submission.py --tag v10 --write` once the run reaches 600.
   Cost: 3-4 slots of 20.
   Disproof: the three domain parts do not sum to the full score within the identical-resubmit noise; then the judge is noisier than the probes and probes stop.

2. Label 30 random yes/no Test rows and re-fit the lead rule.
   Mechanism: `dev/label_test.py` already appends Python-computed labels; a stratified random draw (seed, 10 per domain) measures the true Yes rate instead of 18 chosen rows.
   Evidence: 298 yes/no questions, 77 No vs 9 Yes leads, 62 leads from one rule, guide decides 7 of 81.
   Smallest test: the Yes rate on the 30; if above 20%, restrict `cannot_determine -> No` to premise, sufficiency and proof patterns (107 premise rows) and write no lead otherwise.
   Cost: 2-3 hours of source reading, Python only.
   Disproof: the 30 rows are 90% No; then the rule stands and this is closed.

3. Refusal guard when facts hold numbers.
   Mechanism: a sentence matching refusal phrasing is dropped when at least one numeric fact line exists; one rewrite request; then `compose.answer_text` as the text.
   Evidence: 29 of 165 answers refuse with facts present (weight 0.065); 22 of the 29 new refusals since v8 have facts.
   Smallest test: offline over the 171 v10 rows, count refusing answers with numeric facts before and after (no model needed for the count); hand-check 10 that the fact is the asked value.
   Cost: an hour.
   Disproof: in the 10 hand-checked rows the facts are not the asked value; then this is a planner miss, not a writer one, and the guard would print wrong numbers confidently.

4. Single-value fact lines and a value-matching pruner.
   Mechanism: a lookup fact is one line per named cell ("Rue OUTREMONT, DHP: 45"), never a row dump; the pruner compares numbers as values at the Context's decimals in both units, and years inside file names and identifiers never ground or block.
   Evidence: 319 row dumps, 35 JSON evidence lines, 4 pruner exceptions in the ledger, PROMPT 23 of 90.
   Smallest test: Dev plus batches R5 and T4 traces; count `bound: dropped` and `[n sentence(s) ... dropped]` log lines before and after.
   Cost: half a day.
   Disproof: the R5 writer misses (e356b57c, e9b4268e, e7c1c500) persist with one-value lines; then the writer, not the fact shape, is at fault.

5. Invert the planner (section 2).
   Mechanism: regex-derived ops and Python predicates first; the model picks table, column and row label among at most 10 candidates; no op enum.
   Evidence: 91% substring predicates, 81% lookup/count, 39 unfiltered plans, 15 repair blocks already doing the op choice.
   Smallest test: the fact-value diff replay of section 2, then Dev named / no-file / synth / labelled.
   Cost: a day; the repair blocks exist, the change is control flow.
   Disproof: more than 10% of v10 rows lose a numeric fact in the replay, or Dev named drops below 1.000.

6. Reorder the batches by weight and add a churn gate.
   Mechanism: the nightly full run ranks Contexts by weight times (refusal plus empty plus unfiltered); the next batch is the top 10 rows; before each commit the run diffs Test number sets and lists untargeted rows that changed.
   Evidence: 204 rows in 31 untouched Contexts carry 0.349; Capital Bikeshare 0.049 untouched; number sets changed in 117 of 168 shared rows with no gate seeing it.
   Smallest test: one ranked batch versus the next family batch, both read the same way.
   Cost: a script over `test_vN.jsonl`, an hour.
   Disproof: the ranked batch yields no more fixed rows per hour than the family batch (weak, by reading only).

## Found broken or misleading

- The uncommitted `bound_numbers` and the max/min/mean/sum repair are in the v10 run's working tree but not regressed or committed; the README says every commit follows a full regression.
- README "labelled Test sample 0.640" is 35 rows; only 8 are in v10 so far (4 hit, 4 miss), so the number is not a v10 reading.
- 35 first evidence lines are truncated JSON (`lookup in T6 where stop_sequence = '54': {"rows": [...`); the 0.2 evidence share on those rows is spent on a dump the judge cannot match to a cell.
- `docs/README.md` board history ends at v7; v8, v9 and v10 are not recorded there.
- The ledger has no row list per batch, only misses; the "167 of 600 batched" count cannot be reproduced from the repo.
