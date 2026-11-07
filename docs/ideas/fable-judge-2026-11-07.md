# An LLM judge for the 3B pipeline, and how to iterate without fitting 8 rows (2026-11-07)

Written by Fable from the `fix` worktree (base 29a549b plus the uncommitted diff), Train.csv, dev/, and logs/fix_ab/train6-8.
No Test question, Test answer, Test log or submission file was read; no model was run; no code was edited.

## Measured first: run 8 is 6/8 with a different miss

Run 8 finished (`logs/fix_ab/train8_qwen2_5_3b.out`, mtime 09:49, 8 rows).
My read against the references: right 06ffb5b9, 0840316b, 0b7af6de, 1bbb3964, 1d78cef6, 4abd19dd; wrong 2e0fb2b9, 41108499.
0840316b was gained by `code_facts` (F3 "[z] means not applicable", F4 note 4), not by the sheet pick.
2e0fb2b9 was lost by the sheet pick: among 20 titles the model chose BUS01h (concessionary share) and BUS01e, BUS01a never reached the slots, and the answer gives 82.40% and 85.37% from net-support and concessionary lines.
41108499 is still wrong: the pick chose BUS02c_km (vehicle kilometres), not BUS03a_km.
So the sheet-pick change is net -1 on Train and the other three changes are net +1.

## 1. Judge design

Principle: the judge never matches numbers; Python does, at the reference's decimals.
The 30B does two things only: list the reference's required elements before it sees the candidate, and grade the non-numeric elements with a quoted span.

Rubric, per element of the reference answer:
- Number or date: 1 when the candidate holds it at the reference's decimals (thousands separators ignored, "87.60%" also accepts a fact of 0.876), with the same unit word within the same sentence; 0.5 when the number is right and the unit or scope word is missing; else 0.
- Verdict word: 1 when the candidate's first word is the reference's Yes/No; 0 when it is the opposite; 0.5 when the reference has one and the candidate has none but does not contradict it.
- Named winner (Helsinki, England outside London): 1 when the candidate names it for the same measure; 0 when it names another.
- Reason or caveat ("[z] means not applicable", "no split for that year", "2024 NTS stage length"): 1 when the candidate states the same mechanism in any words; 0.5 when it states a weaker true version; 0 when absent or contradicted.
- Ignore: wording, sentence order and count, em dashes, "rounded to two decimal places" filler, the phrase "year ending March", file names in prose, a leading "No." where the reference has none unless it contradicts the reference.
- Any candidate number absent from the reference, or any claim the reference contradicts, caps the question's correctness at 0.5 (the organiser says unsupported claims prevent full credit; the cap value is my choice).
- Evidence: Python checks the first evidence line only; 1 when it names the reference's file and sheet or field and a cell or row the reference names, 0.5 for file and sheet or field only, 0 otherwise.
- Score = mean over elements of 0.8c + 0.2ce, computed by Python from the element grades; the model's own totals are ignored.

Two calls with the same JSON schema family (Ollama `format`, temperature 0):

```
CALL 1 (reference only; the candidate is NOT in this prompt)
system: You list the required elements of a reference answer to a question about municipal data.
        Each element is one checkable thing: a number with its unit and what it measures, a date, a Yes/No verdict,
        a named winner, or a reason/caveat. Copy numbers exactly as written. Do not add elements the reference does not state.
user:   QUESTION: ...  REFERENCE: ...
schema: {"elements":[{"id":"E1","kind":"number|date|verdict|winner|reason","text":"<the element in the reference's words>",
         "value":"<the number or date as written, else ''>","unit":"<GWh|%|hectares|days|km|''>"}]}

CALL 2 (grading the non-numeric elements; Python has already graded number and date elements)
system: You grade a candidate answer against required elements. For each element return 1, 0.5 or 0 and the exact
        span of the candidate that supports the grade. Grade meaning, not wording. Fluent, confident or complete prose earns
        nothing by itself. An element with no supporting span is 0. Also list every number in the candidate that the
        reference does not contain, and every candidate claim the reference contradicts.
user:   QUESTION: ...  REFERENCE: ...  CANDIDATE: ...
        ELEMENTS TO GRADE: E3 verdict "No" ; E4 reason "[z] means not applicable, not a measured zero" ; ...
        NUMBERS ALREADY CHECKED BY PYTHON: E1 1,964.06 GWh found ; E2 8.07% found
schema: {"grades":[{"id":"E3","c":1|0.5|0,"span":"..."}],"extra_numbers":["..."],"contradictions":["..."]}
```

Python then verifies every `span` is a substring of the candidate (else that grade becomes 0), applies the cap, and writes one row per question: id, elements, c per element, evidence e, score, extra_numbers, contradictions.

Calibration set: the 24 candidate/reference pairs of runs 6, 7 and 8, with hand labels.
Run 6: right 06ffb5b9, 0b7af6de, 1bbb3964, 1d78cef6, 2e0fb2b9, 4abd19dd; wrong 0840316b, 41108499.
Run 7: right 2e0fb2b9, 4abd19dd; wrong the other six (lessons doc).
Run 8: as read above (Alex to confirm 2e0fb2b9 wrong and 0840316b right).
Pass rule: every hand-right row scores >= 0.75 and every hand-wrong row <= 0.5; one disagreement means the rubric line it hits is rewritten, not the threshold.
The traps the set contains: run 6 0840316b ("No." plus a fluent contradiction, must stay <= 0.5), run 8 2e0fb2b9 (right shape, wrong numbers), run 7 1bbb3964 ("only one reference value present" contradicts), run 7 0b7af6de (one of four elements, a 0.5 cap case).
Hold out nothing: 24 rows is too few to split, so the judge is validated by these traps and then frozen; it is not tuned again on the same rows.

## 2. Using the judge without fitting 8 Train rows

The judge scores prose; the synthetic sets keep their Python checks (`run_answers.py` expected lists) as the primary gate, and the judge runs on them only for the twins that carry a generated reference sentence.
Twins to build first, in `dev/synth/make_synth.py`, expected values by pandas, references by a template string, no hand-typed numbers:
1. Decoy sheets (new, from run 8): one workbook with 12 sheets whose titles share words ("Passenger journeys", "Concessionary journeys as a percentage of total passenger journeys", "Journeys per head", "Vehicle kilometres", "Passenger kilometres"), two towns, years 2018-2025, number_format "#,##0" so displayed and stored differ (`sheets.py` builds displayed text from number_format, line 83); 6 questions: closer-to-baseline, per-journey ratio, per-head lookup, each in displayed and stored Context.
2. Notes and codes: a Notes sheet with 6 numbered notes and a data cell "[z]"; 4 questions: the 0840316b shape, the same without a year, with "[x]", and one asking about the note without naming any code (today's `code_facts` trigger needs a code, so this one measures the gap).
3. Ratio with unit algebra: numerator sheet in billions, denominator in millions, 2 questions.
4. Set match with a real mismatch: 3 ids on one side only and 1 duplicate, in the named-file and the "point file / GeoPackage" phrasing, 4 questions (1bbb3964 is the 0/0/0 case and cannot see a wrong join).
5. Three-block comparison with a fourth block that is their sum, plus "which sector grew fastest in Espoo-twin", 4 questions.
6. GTFS calendar join, 2 questions, expected to fail until a join op exists.
That is about 22 questions; with dev named 12, no-file 12 and synth 16 the offline set is 62 questions, all deterministic at temperature 0.
Decision rule for keeping a change:
- Before the run, one sentence names the mechanism and the twin that must flip (CLAUDE.md rule).
- Keep when the targeted twin set gains >= 2 questions, no other set loses more than 1, and no Train row flips right to wrong without a log line that explains it.
- A change that flips its Train row but not its twin is special-cased: reject or redesign, never keep.
- At most three attempts per Train miss, then park it; the two misses are 2 of 8 Train rows but an unknown share of 600 Test rows.
- Every run reports four numbers: Train judge mean of 8, Dev named, Dev no-file, synth plus twins, and the count of pruned sentences.

## 3. Next five changes, ranked by expected Test gain (HYPOTHESIS ranking; buildings_energy 261 and transport 148 of 600 are the workbook domains, README counts)

1. Sheet choice: Python shortlist, model pick among short ids, Python verifies by coverage.
   Mechanism: offer S1..S20 ids with the titles in the prompt (the 150-character titles as enum values are what the 300-token pick truncates; run 8 2e0fb2b9 "pick tables: failed JSONDecodeError"), require a picked sheet's facts to contain the question's entities and both years, else fall back to the word-ranked top 8.
   Cost: 0-1 extra call. Disproof: twin 1 does not gain, or 2e0fb2b9 stays wrong with BUS01a in the shortlist.
2. Attribution check with the spare budget: one call maps each written sentence to the F-line it came from (enum of F-ids or "none"); Python checks the sentence's entity word is on that line and drops or rewrites once on mismatch.
   Catches run 8 2e0fb2b9 (82.40% called London's) and run 6 41108499 (22.17 km called the NTS stage length), which the number prune cannot see because the numbers are in the facts.
   Cost: 1 call, about 80 tokens. Disproof: on the 24 calibration rows it flags fewer than 3 of the 8 hand-wrong rows or any of the 16 hand-right rows.
3. Retry a failed structured call once with a changed input (longer num_predict or half the options); at temperature 0 and seed 0 an identical retry returns the identical failure.
   Cost: <= 1 call on failure only. Disproof: the failure rate over the 62 offline questions does not fall.
4. Ratio across two sheets with unit algebra from the titles (billions, millions, thousands); Python picks the numerator and denominator sheets from the two measure phrases in the question.
   Cost: Python only. Disproof: twin 3 and 41108499 do not gain together.
5. Guide reason check instead of a bigger passage budget: rank passages with the question's year, code and entity first, keep the model's enum at <= 20 passages, and drop a reason whose passage lacks the question's year when the question names one (run 8 0840316b F1 quotes the 2023 note).
   Raising the 7,000-character budget alone is not recommended: picks among 67 options were 0 of 9 in my section 7, so more passages in the enum lose more than they gain.
   Cost: none. Disproof: twin 2 does not gain.
Two drafts with Python choosing is not on the list: Python has no prose scorer beyond the number prune, and at temperature 0 the second draft needs a different input; the attribution check (2) is the cheaper form of the same idea.

## 4. The uncommitted diff: what looks wrong or Train-shaped

- Duplicate picks: `ground.pick` dedupes (label, words) tuples, so the same sheet label returned three times (run 8 4abd19dd, twice on 0840316b) puts the same Table objects into `first` repeatedly; when the picked sheet has fewer than 8 blocks the duplicates survive `blocks[:8]`, each copy renames the same object (`t.tid = f"T{i+1}"`), `describe` lists it twice and the earlier tid no longer exists for `execute` ("no such table"). Dedupe `chosen` by label and `blocks` by identity. Whether a Train row hit the lost-tid path is unverified.
- The sheet pick regressed 2e0fb2b9 and did not fix 41108499 (measured above); the pick reuses the row-label few-shots (Wohnen, Verkehr), which say nothing about choosing between sheet titles.
- `code_facts` adds fact lines but no evidence line: on 0840316b the evidence still carries the wrong passage (P13, the 2023 note) and never cites "bus04ii.ods, Notes, note 4", so the 0.2 evidence share is lost on the row the change was built for.
- `code_facts` reads the Notes row only when the question names a code and a year, which is the shape of 0840316b; a question about a note with no code gets nothing (twin 2, question 4 measures this). The shorthand line is taken from the first workbook that has one (bus01.ods, not the cited bus04ii.ods), which is right for the meaning and wrong as a locator.
- `_sheet_score` with the title weighted 3 is general, but 41108499 shows title words alone cannot separate vehicle kilometres from passenger kilometres; the fix is change 4, not more weight.
- `is_head` now needs two letters in a cell: a header row of one-letter codes ("Q1 Q2 Q3") would no longer be a header. HYPOTHESIS, no Train or Dev row has one.
- `own()` and the `row_label` exclusion in `derive_changes` are general and look right.
- Adjacent, not in the diff: run 8 41108499 F3 "the mean of the field is 82.27" comes from a `count` op with field "none" through `compose.stats_sentence`, a nameless number the writer can copy; worth a guard before the attribution check (2) is built.
