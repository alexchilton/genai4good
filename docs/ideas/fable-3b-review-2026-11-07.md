# Why the 3B model's answers are unusable, and what to ask it instead (2026-11-07)

Written by Fable from the repo at commit 208ab25 (main) plus the `prompt` branch diff.
No Test question, Test answer, Test log or submission file was read.
Everything below comes from `src/`, `logs/compose_ab/`, `logs/prompt_ab/`, Train.csv, dev/, and new runs on Train only
(scripts in `scratch/`, logs `scratch/write.log`, `scratch/plan.log`, `scratch/slots.log`; local Ollama).
Skipped: no Test run, no change to `src/`, no board submission.
Models pulled for this review: `llama3.2:3b` and `gemma2:2b` (Alex's cap of two).

## Summary (6 lines)

1. The "gobbledygook" is Python's, not the model's: `compose.answer_text` prints file paths, block names and `where` clauses as sentences (`compose.py:31-61`), and the only model-written sentence is the guide check's "reason", which the 3B writes as "the data does not provide..." because it is asked to judge a 1,500-character fact dump (`agent.py:235`).
2. The wrong numbers are retrieval and compose bugs, each traceable to a line: the second side of a comparison is dropped by a word-overlap sort capped at 3 (`compose.py:136-142`), stored values are printed when the Context says displayed (`compose.py:68`), the join check picks the first two tables with the field (`ops.py:551`), the planner never sees the sheet that holds the answer (`ops.case_tables` keeps 8 of 72 blocks by word score; BUS04aii scores 4, cut), and Notes sheets are never passages (`guides.py:33-35`) nor tables (`ops.py:85`).
3. Measured today on Train 8 with a clean fact list (entity, measure, period, number, unit, winner stated): llama3.2:3b 10/10 reference numbers, gemma2:2b 10/10, qwen2.5:3b 9/10, zero invented numbers for llama/gemma; with the shipped compose text as input the same models get 4/10, 5/10, 6/10. The writer is not the bottleneck; the fact list is.
4. The one-shot plan call is the wrong job for a 3B model: 8 tables x 40 columns x 128 predicates x 15 ops in one JSON, Finnish row labels unglossed, and an "empty list" exit the 3B took on 4 of 8 Train and 13-18 of 24 Dev. Measured today with five worked plan examples (section 6): qwen2.5:3b reads every needed cell on 3 of 8, llama3.2:3b 3 of 8, gemma2:2b 2 of 8, qwen3:1.7b 2 of 8; the models copy the examples' op mix (`count_duplicates` padding, `mean` on the branch) and no model fetched the residential row or the ratio's two cells.
5. The design that fits a 3B model: three small language tasks (fill a slot form from the question; pick one label from a short enum; write 1-2 sentences from a verified fact list), with Python doing table choice, cell lookup, arithmetic and the number check. Prompts and schemas are in section 4.
6. Model: llama3.2:3b for the writer (10/10, no invented number, shortest replies); the slot form and the small grounding picks are a tie (section 7: entities 8-9 of 9, picks among 10-19 options 8 of 9 for all three; 67-option picks 0 of 9 for all three, so Python must pre-filter). llama3.2:3b (3.21B) and qwen2.5:3b (3.09B) are both over the starter's `<= 3_000_000_000` assert; gemma2:2b (2.6B) is the safe-size fallback and wrote 10/10 too.

## 1. What the judge reads today (Train 8, logs/compose_ab)

| id | compose v7 answer (qwen3:1.7b planner), first 160 chars | reference | right? |
|---|---|---|---|
| 06ffb5b9 | `zones-2026-06-23.geojson, layer SRC_4b81bb5b1c48__zones-2026-06-23: the total of _area_ha where id is 1912/A1 and reference is 1912/A1 and tree-preservation-zone-type is Area is 3.48.` | Zone 1912/A1 has an area of 3.48 hectares ... | number yes, text unreadable |
| 0840316b | `No. bus01.ods, sheet BUS01d, block 'Year ending March' (header row 8): 5.56% of the records (2 of 36) where row_label is 2022. The workbook supports the numbers as they are visibly formatted...` | No. The workbook uses [z] to mean not applicable ... | lead yes, reason wrong, 5.56% is noise |
| 0b7af6de | `No. Across Helsinki, Espoo, Vantaa (PKS is their sum, left out) for Yhteensä (a total): 2023 -> 2024: largest difference Helsinki (+1,424.36) ... PKS ... +1,964.06 (+8.07%) ... The data does not provide specific values ...` | Total rose 1,964.06 GWh, 8.07%. No, residential rose 31.02 GWh | 2 of 3 numbers, buried; residential never fetched; model sentence contradicts |
| 1bbb3964 | `The supplied data cannot settle this. tpo-groups.csv: 713 distinct ... tpo-groups.csv and tpo-trees.csv: 713 reference values only in the first, 1,571 only in the second, 0 in both.` | Sets match, no duplicates | wrong file pair, wrong verdict |
| 1d78cef6 | `trees-dataset-2026-06-23.csv: the record where reference is TPO453: reference TPO453; name Land at Bishop Eton ...; made_date 2018-04-20; ... Of the 1 matching records ... 35 days ...` (x2) | Made 20 April 2018, confirmed 25 May 2018, 35 days | right, dumped twice |
| 2e0fb2b9 | `Year ending March, England outside London: 2019 -> 2025: from 2,113.44 to 1,850.51, a change of -262.93 (-12.44%); the later value is 87.56% of the earlier.` (x3 sheets) | London 82.85%, England outside London 87.60%, closer | London never printed, 87.56 is the stored value, no verdict |
| 41108499 | `bus01.ods, sheet BUS01a, block ... 1 records where row_label is 2025.` (x4) | 6.07 km per journey; NTS year 2024 | no number at all |
| 4abd19dd | `Across Helsinki, Espoo, Vantaa ... largest difference Helsinki (+1,424.36); largest percent change Helsinki (+10.75%); smallest percent change Vantaa. ...` | Helsinki, 1,424.36 GWh, 10.75% | right, unreadable |

qwen2.5:3b on the same code (`train_compose_qwen2_5_3b.jsonl`): 06ffb5b9, 1bbb3964, 2e0fb2b9, 41108499 got an empty plan (`facts {}`), so the answer is the guide reason alone ("The supplied sources do not contain what this question needs."); 0840316b and 0b7af6de start with "The supplied data cannot settle this." although 0b7af6de's facts hold 1,964.06 and 8.07%.

## 2. Root causes, ranked

Each is labelled: MODEL (the 3B cannot do what is asked), ASKED WRONG (the task given to the model is the wrong shape), PYTHON (retrieval or compose bug), TEMPLATE (the sentence Python writes).

### R1. TEMPLATE: Python writes log lines, not answers

`compose.result_sentence` (`compose.py:30-61`) starts every sentence with `r["file"]`, which is the full locator `zones-2026-06-23.geojson, layer SRC_4b81bb5b1c48__zones-2026-06-23` or `bus01.ods, sheet BUS01a, block 'Year ending March' (header row 8)`, then the op name and the raw `where` clause (`_where`, line 25-27).
`stats_sentence` (line 96-126) adds "Of the 1 matching records where reference is TPO453, ..." and repeats the lookup row.
Evidence: every row of the table in section 1; 1d78cef6 prints the same dates three times.
The scorer reads the paragraph as a human would; a locator is not a sentence.
This alone makes "right" answers (06ffb5b9, 1d78cef6, 4abd19dd) read as unusable.

### R2. ASKED WRONG: the model's one sentence is a sufficiency judgement over a fact dump

`agent.guide_check` (`agent.py:225-247`) asks for a verdict and a "reason" with `COMPUTED FACTS: facts_text(facts)[:1500]`, where `facts_text` is `ops.fact_lines` (JSON fragments, cell addresses, "same operation on other files").
The 3B answers the question it can answer, "is the thing I was asked for literally in this text?", and says no:
0b7af6de (3B) `cannot_determine: "The data provided does not contain specific values for metropolitan-area total energy consumption rise"` while the same facts hold `Yhteensä 2023 -> 2024: 24343.61 -> 26307.67, difference 1964.06`.
1bbb3964 (1.7B) `cannot_determine: "The data does not specify which files contain duplicate reference values"`.
Then `agent.answer` (`agent.py:178-181`) prepends "The supplied data cannot settle this." and appends the reason, so the model's hedge frames Python's right numbers.
This is the only model prose in the answer, and it is asked for in the one way a 3B model reliably gets wrong (meta-judgement over dense text). A 3B model copies well and judges badly.

### R3. PYTHON: the second side of a comparison is dropped (2e0fb2b9)

`auto_changes` computed London and England outside London, stored and displayed, in `changes_between_the_cells_read` (log `train_compose_qwen2_5_3b.jsonl` 2e0fb2b9: London displayed ratio 0.82848 = 82.85%, England outside London displayed 0.87601 = 87.60%, exactly the reference).
`compose.answer_text` then sorts the change labels by word overlap with the question (`compose.py:136`): "England outside London" scores 3 words, "London" 1, so the three sheets' "England outside London" rows (BUS01a, BUS01b, BUS01c) fill the cap of 3 change sentences (line 141) and London is never printed.
`change_sentence` reads `c.get("stored")` only (line 68), so 87.56% is printed where the Context asks for displayed values (87.60%).
"Which is closer" is never decided: `RATIO_Q` only adds "the later value is X% of the earlier".

### R4. PYTHON: the join check compares the wrong files (1bbb3964)

`plan_and_run` adds `only_in_first` for `two = [t for t in tables if key in t.df.columns][:2]` (`ops.py:549-553`): T1 = tpo-groups.csv and T2 = tpo-trees.csv, never the GeoPackage.
The question names "Liverpool's point CSV" and "the GeoPackage"; nothing maps those phrases to tpo-trees.csv (the CSV with `wkt_geom (Point geometry)`) and trees.gpkg.
With the right pair Python's own op gives 0 / 0 / 1571 and 0 duplicates each (verified, `scratch/fable_common.clean_facts`).
Dev05 (files named) passes; the no-file phrasing is the failing case, as on Dev no-file 0.708 vs named 1.000 (README).

### R5. PYTHON: the sheet that holds the answer is never shown (0840316b, 41108499)

`case_tables` keeps `max_sheet_blocks=8` of the 72 DfT blocks by `_sheet_score` (`ops.py:200-203`), a count of 4+-letter question words in the block's locator, title, columns and row labels.
Measured for 0840316b: 16 blocks tie at 5 (bus08, bus04gii, bus04fii, bus03b, bus02, bus01 ...); BUS04aii, the operating-revenue sheet with the [z] cells, scores 4 and is cut.
The score cannot see sheet titles: every block's title is "Department for Transport statistics / The figures in this ta..." because `describe` strips the title line common to all sheets, and the sheet's A1 title ("BUS04aii: Operating revenue ...") is above the three rows `sheet_tables` keeps (`ops.py:110`).
For 41108499 BUS03a_km and BUS01a are both in the 8, so the cut is not the blocker there; R6 is.

### R6. PYTHON: Notes sheets exist and are never read (0840316b, 41108499)

`guides.is_guide` admits `.md`, `.txt`, and name-matched `.pdf`/`.docx` only (`guides.py:28-35`); a workbook is never a guide.
`sheet_tables` needs a header row with 3 text cells (`ops.py:85`); the Notes sheet header is `Note number | Note text` (2 cells), so it is never a block either (checked: bus03.ods yields blocks BUS03a_mi, BUS03a_km, BUS03b only).
bus03.ods Notes B4 holds the sentence the reference quotes ("passenger journeys for the year ending March 2025 would be matched with the average stage length for the calendar year 2024"); bus04ii.ods Notes B7 is note 4 ("Operating revenue figures for England cannot be split by metropolitan areas and non-metropolitan areas in year ending March 2021 and year ending March 2022"); BUS04aii A3 is "[z] = not applicable".
Lever 5 of the 2026-11-06 doc; still open.

### R7. ASKED WRONG: the plan call is one big choice over an unglossed enum

The 3B planner must pick table, op, field, predicates in one JSON from `plan_schema` (`ops.py:477-493`): 8 tables, every column of every table as one flat `field` enum (58 columns per Helsinki block, including a hidden second series `'2023 (56)'` that `describe` cuts at 40 columns, `ops.py:460`), up to 128 row-label predicates, 15 ops.
Row labels are Finnish with no gloss; the 1.7B planner picked `Kaukolämpö` (district heating) for "total energy consumption" on both Helsinki questions (`train_compose_final.out` 0b7af6de op 1-4, 4abd19dd op 1-4), and the 3B picked `'2023 (56)'`, the smoothed series, on 4abd19dd.
The prompt also offers an exit ("If the question has no record part ... return an empty list", `ops.py:471`); qwen2.5:3b took it on 4 of 8 Train and 13-18 of 24 Dev (README).
No op divides two cells (41108499), none says "closest to baseline" (2e0fb2b9).
The `prompt` branch's few-shot plans (five worked examples, minItems 1) stopped the exit but the 3B then chose `mean` over all rows for London, England and `_area_ha` alike (`train_prompt_qwen2_5_3b_think0.out`): a few-shot example of `mean` became the default op.

### R8. MODEL: what the 3B really cannot do

Judge whether a 1,500-character fact dump answers a two-part question (R2).
Keep four slots consistent in one 600-token JSON when the enums have 40-128 entries (R7).
Nothing on Train requires more than that from the model; section 5 and 7 show the pieces it does well.

Ranking by Train questions affected: R1 (8 of 8, readability), R2 (5 of 8 carry a hedge or a wrong reason), R7 (4 of 8 plans wrong), R3+R5+R6 (3 of 8 numbers missing), R4 (1).

## 3. Measured: a <=3B model writes the answer from a fact list (scratch/fable_write.py, scratch/write.log)

Setup: system prompt + 4 invented few-shot examples in the reference style (section 4.3), the Train question and Context, and a numbered fact list.
Python checks every number in the reply against the facts and the question (same value at the reply's decimals); one retry names the offending numbers; a second failure would fall back.
Two inputs per question: `compose` = the shipped v7 paragraph (`train_compose_final.jsonl`, what the `write` branch rewrites), `clean` = facts a slot-based retrieval would hand over (computed by Python in `scratch/fable_common.clean_facts`; they reproduce all 9 Train reference numbers).
Score = reference numbers present in the reply (10 across the 8 questions; years and dates excluded).

| model (params) | input = compose paragraph | input = clean facts | replies with an invented number after retry (compose / clean) | mean s per reply |
|---|---|---|---|---|
| qwen2.5:3b (3.09B) | 6/10 | 9/10 | 1 / 1 | 3-4 |
| llama3.2:3b (3.21B) | 4/10 | **10/10** | 1 / 0 | 2 |
| gemma2:2b (2.6B) | 5/10 | **10/10** | 0 / 0 | 3 |
| qwen3:1.7b (2.03B, think off) | 6/10 | **10/10** | 1 / 0 | 2-3 |

qwen3:1.7b with clean facts also reads well (2e0fb2b9: "The rest of England's 2019 bus journey total was closer to its 2019 value: 2025 figure was 87.60% of 2019, against 82.85% for London."), but it lost the "No" on 0840316b and 1bbb3964 and wrote a two-sentence repetition on 0840316b; with the compose paragraph it invented 12.34 km on 41108499 and named Vantaa as fastest growth on 4abd19dd (copying "smallest percent change Vantaa").

Every reply, next to its reference (clean input; compose-input failures in the notes):

| id | llama3.2:3b, clean facts | reference |
|---|---|---|
| 06ffb5b9 | The area of Liverpool zone 1912/A1 is 3.48 hectares. | Zone 1912/A1 has an area of 3.48 hectares, calculated from its published geometry in British National Grid metres. |
| 0840316b | No. The workbook supports '[z]' as not applicable, not a zero, so a zero share of operating revenue cannot be published for either the metropolitan or non-metropolitan group in the year ending March 2022. | No. The workbook uses [z] to mean not applicable, not a measured zero. It does not support a metropolitan/non-metropolitan operating-revenue split for that year, so neither group can be assigned a zero share on that basis. |
| 0b7af6de | Metropolitan-area total energy consumption rose by 1,964.06 GWh, or 8.07%. No, residential energy consumption increased by 31.02 GWh. | Total consumption rose by 1,964.06 GWh, or 8.07%. No—the residential total rose by only 31.02 GWh. |
| 1bbb3964 | There are no reference values present in only one file. Both the point CSV and the GeoPackage contain the same 1571 reference values, with no duplicates. | The reference sets match: there are no CSV-only or GeoPackage-only references. Neither file contains duplicate reference values. |
| 1d78cef6 | TPO453 was made on 20 April 2018 and confirmed on 25 May 2018. The elapsed time was 35 calendar days, excluding the starting day. | (identical) |
| 2e0fb2b9 | England outside London was closer to its 2019 bus journey total. The 2025 figure was 87.60% of 2019, compared to 82.85% for London. | For the year ending March 2025, London's bus journeys were 82.85% of its year-ending-March 2019 total. England outside London was at 87.60%, so it was closer to its 2019 total. |
| 41108499 | The average distance travelled per bus passenger journey in England in the year ending March 2025 is approximately 6.07 km. The National Travel Survey average stage length underlying this estimate is for the calendar year 2024. | The displayed totals imply about 6.07 kilometres per passenger journey. The estimate uses the 2024 National Travel Survey average stage length; it is not based on directly observed lengths for every bus trip. |
| 4abd19dd | Helsinki had the largest increase in energy consumption, by 1,424.36 GWh. Helsinki also had the fastest percentage growth, at 10.75%. | Helsinki led on both measures: its consumption increased by 1,424.36 GWh, and its percentage growth was 10.75%. |

| id | qwen2.5:3b, clean facts | gemma2:2b, clean facts |
|---|---|---|
| 06ffb5b9 | The area of Liverpool zone 1912/A1 is 3.48 hectares. | The area of Liverpool zone 1912/A1 is 3.48 hectares. |
| 0840316b | No, we cannot publish a zero for either the metropolitan or non-metropolitan group's operating revenue for the year ending March 2022. The workbook supports that [z] shorthand means "not applicable," not a zero. According to note 4 ... cannot be split ... using currently available information. | No, we cannot publish a zero share of operating revenue for either the metropolitan or non-metropolitan group in the year ending March 2022. The workbook supports the use of [z] entries for these figures, which are not applicable. |
| 0b7af6de | Metropolitan-area total energy consumption rose by 1,964.06 GWh, or 8.07% from 2023 to 2024. No, residential energy consumption did not increase by the same number of GWh; the residential rise was 31.02 GWh, not 1,964.06 GWh. | Metropolitan-area total energy consumption rose by 8.07% from 2023 to 2024, with a rise of 1,964.06 GWh. Residential energy consumption increased by 31.02 GWh. (the "No" is lost) |
| 1bbb3964 | No references are present in only one file. Neither file contains duplicate reference values. | There are no reference values present in only one file, and neither file contains duplicate reference values. |
| 1d78cef6 | TPO453 was made on 20 April 2018 and confirmed on 25 May 2018. The elapsed time between these dates, excluding the starting day, was 35 calendar days. | (identical to the reference) |
| 2e0fb2b9 | England outside London (the rest of England) is closer to its 2019 bus journey total. ... 87.60% of the 2019 total, compared to London's 82.85% ... The percentage-point change for England outside London is -5.15 percentage points (invented; caught by the check, survived the retry) | London's ... 82.85% of its 2019 total, while the rest of England's ... 87.60% ... (sentence printed twice) |
| 41108499 | ... estimated to be 6.07 km. The estimate underlies the average stage length from the National Travel Survey for the calendar year 2024. | ... is 6.07 km per journey. The average stage length for the calendar year 2024 underlies the estimate. |
| 4abd19dd | Helsinki had the largest increase in energy consumption with 1,424.36 GWh. Espoo had the fastest percentage growth with an increase of 8.09%. (wrong: copied F2's number, ignored F4's winner) | Helsinki had the largest increase ..., with a rise of 1,424.36 GWh. Helsinki also had the fastest percentage growth, at 10.75%. |

With the compose paragraph as input the same models fail where the paragraph is wrong or ambiguous, not where the model is weak: 2e0fb2b9 (all three copy 87.56% / 83.25% and name London, because London is absent), 41108499 (no number in the input: qwen2.5:3b invents 12.50 km and 0.00, llama 8.5 km, gemma 10.00 km; the check catches qwen and llama, gemma's 10.00 passes because "10" is in the paragraph), 0b7af6de (llama and gemma take the first "Across ... Helsinki (+1,424.36)" line as the metropolitan total), 1bbb3964 (the wrong pair's 713/1,571 is repeated).

What this says for the `write` branch (coordinator's version rewrites compose's sentences):

- Feed the writer entity-labelled facts, not compose's sentences. The fact line must carry the entity in the question's words ("England outside London (the rest of England)"), the measure, the period, the value at the Context's decimals, the unit, and, for comparisons, one line that states the winner ("Closer to its 2019 total: England outside London"). The compose paragraph has none of these (locator instead of entity, stored instead of displayed, no winner for "closer").
- Number check: keep it, but prune the sentence instead of retrying the whole reply. qwen2.5:3b's retry on 2e0fb2b9 still carried -5.15; dropping the sentence that holds a non-fact number leaves a correct two-sentence answer. Treat "N%" and "0.N" as the same value (done in `scratch/fable_common.number_check`).
- Entity check: for each number in the reply, the fact line that holds it must share an entity word with the reply sentence that holds it (4abd19dd: "Espoo ... 8.09%" is a legal number next to the wrong claim; the fact line with 8.09 says Espoo, the question asks for the fastest, F4 says Helsinki). Cheaper: for argmax questions, hand the writer only the winner line and the winner's own numbers; omit the losers' percentages.
- The yes/no word: Python already knows the verdict for most Train cases once the facts are typed (F3 in the clean lists states it). Put "Verdict: No" as the first fact line and require the first word to equal it; gemma2 lost the "No" on 0b7af6de when it was buried in F3.
- Decimals: the facts are already formatted at the Context's decimals; forbid the model from re-rounding ("approximately" is fine, a new number is not).
- Leave-one-out is automatic with invented examples; do not use Train rows as shots (3d9a1704 is still the held row in `run_train.py`, keep it held).

## 4. The redesign: what the model is asked at each step

Principle: the model fills forms and copies; Python chooses tables, reads cells, computes, formats and checks.
Four model calls at most, each short, each with a schema whose every enum is under 40 entries, none with an "empty" exit.

### 4.1 Call 1: slot form (question -> slots)

System prompt:

```
You read a question about municipal data and fill a form. Copy words from the question; do not invent.
entities: the places, groups, sectors or record ids the question is about (e.g. "London", "the rest of England", "TPO453", "residential").
measure: what is measured or counted (e.g. "bus passenger journeys", "total energy consumption", "reference values").
periods: the years or periods named (e.g. "year ending March 2019", "2024").
operations: what must be computed, from the list, in the order the question asks.
yes_no_claim: the claim the question wants checked, in a few words, or "" if the question has no yes/no part.
value_mode: "displayed" if the context says to use the visibly formatted numbers, "stored" if it says stored cell values, else "unspecified".
files_named: file names written in the question, or [] if none.
```

Schema (Ollama `format`):

```json
{"type":"object","properties":{
  "entities":{"type":"array","items":{"type":"string"},"maxItems":4},
  "measure":{"type":"string"},
  "periods":{"type":"array","items":{"type":"string"},"maxItems":4},
  "operations":{"type":"array","minItems":1,"maxItems":3,"items":{"type":"string","enum":[
     "value_of_one_cell","change_between_two_periods","ratio_of_two_values","share_of_a_total",
     "which_entity_is_largest","which_entity_is_closest_to_its_baseline","count_records","count_distinct_values",
     "duplicates_and_values_only_in_one_file","days_between_two_dates","fields_of_one_record",
     "meaning_of_a_symbol_or_note","area_of_one_feature"]}},
  "yes_no_claim":{"type":"string"},
  "value_mode":{"type":"string","enum":["displayed","stored","unspecified"]},
  "files_named":{"type":"array","items":{"type":"string"},"maxItems":4}},
 "required":["entities","measure","periods","operations","yes_no_claim","value_mode","files_named"]}
```

Two invented few-shot pairs (in `scratch/fable_slots.py`). `value_mode` and `periods` can also be regexed by Python; keep them in the form as a cross-check.
Measured results: section 7.

### 4.2 Call 2 (0-3 times): grounding, one enum each

Python builds the candidates and asks only when its own match is not unique:

- entity -> row label or column: candidates = the row labels and column names of the tables whose sheet title or file name matches the measure; Python first tries exact and whole-word matches (`London`, `TPO453`, `2019`); only an unmatched entity ("residential", "total", "the rest of England") goes to the model with the short label list of ONE table (10 Finnish labels, 19 BUS01a columns).
- file phrase -> table: candidates = `describe` lines of the cited tables (6 for Liverpool); the model picks the id for "Liverpool's point CSV", "the GeoPackage", "the order register".
- measure -> sheet: candidates = `<workbook>!<sheet>: <A1 title>` for every data sheet of the cited workbooks (37 for the DfT case); the model picks "passenger-kilometre totals" -> BUS03a_km. This replaces the 8-block word-score cut (R5).

Prompt:

```
system: You match a phrase from a question to one of the listed options. Labels may be in another language (Finnish, German): pick the one whose meaning fits. Answer with the id only.
user:   Which row label means 'residential' (housing)?
        OPTIONS:
        Kaukolämpö: Kaukolämpö
        ...
        Asuminen: Asuminen
        Answer with the id of the one option, or none.
schema: {"type":"object","properties":{"choice":{"type":"string","enum":[<ids>,"none"]}},"required":["choice"]}
```

Measured results: section 7.

### 4.3 Python: resolve, compute, verify

From the slots and the grounded labels Python builds typed facts with no model in the loop:

- `value_of_one_cell`: (table, row, column) at `value_mode`; the cell address is the evidence locator.
- `change_between_two_periods`: two cells, difference, percent change, ratio, at `value_mode`; one fact per entity.
- `ratio_of_two_values`: numerator and denominator cells (sheet chosen by the two measures in the question: "passenger-kilometre" and "journey"), unit algebra by the sheet titles ("billions" / "millions" -> x1000).
- `which_entity_is_largest` / `closest_to_its_baseline`: the per-entity changes, then one winner line.
- `duplicates_and_values_only_in_one_file`: `only_in_first` on exactly the two grounded tables, `count_duplicates` on each.
- `meaning_of_a_symbol_or_note`: the cell's displayed text, the sheet's shorthand row (any row above the header whose text contains "[" ), and the Notes sheet rows (one passage per note) as quotable facts.
- Yes/no: Python decides the verdict when the claim is numeric ("the same number of GWh": compare two facts; "zero share": the cell is a symbol, not a number) and writes `Verdict: No` as fact F0; otherwise the writer picks it from a Notes/guide passage the grounding call chose.
- Every number formatted at the Context's decimals, with its unit from the sheet title; the fact list is what the writer sees and what the number check uses.

The `clean` fact lists in section 3 are this output, computed for the Train 8 by `scratch/fable_common.clean_facts` with the cells resolved by hand-written code; the build (section 9) replaces that code with the slot-driven resolver.

### 4.4 Call 3: the writer (1-2 sentences, copy-only numbers)

System prompt (used in section 3):

```
You write the final answer to a question about municipal data for a council officer.
Python has already computed every number; they are listed as numbered FACTS.
Rules:
- Write 1 or 2 plain sentences. No lists, no headings.
- If the question has a yes/no part, the first word is Yes or No, then one sentence of reason taken from the facts.
- Copy every number exactly as written in the facts, with its unit (GWh, %, hectares, km, days, records).
- Use only numbers that appear in the facts. Never compute or round a number yourself.
- Do not mention file names, sheets, cells, Python, or the word "facts".
- If a fact says the data cannot give what is asked, say that in one sentence and do not guess.
```

Four invented few-shot pairs (Ruritania electricity change + yes/no; Northtown/Southtown closest-to-baseline; Westshire [x] symbol; PO12 dates), in `scratch/fable_write.py`.
User message: `QUESTION: ...\nCONTEXT: ...\nFACTS:\nF1. ...`.
After the reply: number check (prune the offending sentence, then retry once, then Python's fallback sentence), first-word check against F0 when F0 exists, length cap 2 sentences.

### 4.5 Call 4 (optional): the guide verdict, only for non-numeric yes/no

Only when `yes_no_claim` is non-empty and Python could not decide it from typed facts: the branch `prompt` design (verdict enum + sentence id from numbered guide sentences, quoted verbatim) is right; keep it, and add the Notes sheet rows and the sheet's shorthand row to the passages.
Never ask the model whether the facts are sufficient; that question is gone.

## 5. Answer style: reading like the Train references

The 9 Train references have four shapes, all 1-2 sentences:

1. Value: "Zone 1912/A1 has an area of 3.48 hectares, ..." / "TPO453 was made on 20 April 2018 and confirmed on 25 May 2018. The elapsed time was 35 calendar days ..."
2. Change + yes/no: "Total consumption rose by 1,964.06 GWh, or 8.07%. No—the residential total rose by only 31.02 GWh."
3. Comparison with a winner: "Helsinki led on both measures: ..." / "England outside London was at 87.60%, so it was closer ..." / "Espoo's share was higher by 5.64 percentage points."
4. Verdict from a note: "No. The workbook uses [z] to mean not applicable, not a measured zero. It does not support ..."

The writer in section 3 reproduces these shapes from the fact list without being told the shape (llama3.2:3b 1d78cef6 is word-for-word the reference).
How to stop hedging and contradiction:

- No sufficiency question to the model (R2). The 3B's "the data does not provide" sentences all came from `guide_check`; with the writer fed facts, none of the 24 clean-input replies hedged.
- Facts carry the verdict (F0) and the winner (F4 in 4abd19dd), so the model has nothing to decide, only to say.
- The number check removes any sentence with a number that is not in the facts; the first-word check enforces the verdict; the cap of two sentences removes the trailing "Vantaa had the smallest ..." additions (qwen2.5:3b 4abd19dd) that the rubric counts as unsupported claims.
- Units come from the sheet title in the fact line ("GWh", "millions"), so "3.48" becomes "3.48 hectares" without the model guessing.

## 6. Plan-call few-shot on 3B models (scratch/fable_plan.py, scratch/plan.log)

Setup: the `prompt` branch design replicated in scratch (same `describe`, predicates and schema as main, `minItems: 1`, no empty-plan exit), five invented worked plans (count with two predicates; change for two rows; two-sided closest-to-baseline; ratio = two `sum` cells; join = `only_in_first` on the named pair + `count_duplicates` on each), and three added sentences in the system prompt ("A comparison ... needs the cells of BOTH sides", "A ratio ... needs numerator and denominator", "A join check ... exactly those two files").
Python executes the plan; score = the plan's results contain every raw cell value the reference needs (`NEED` in the script).
0840316b is unreachable for every model (BUS04aii is not among the 8 tables, R5); the script's "OK" there for qwen2.5:3b and gemma2:2b is a false positive (the string `[z]` occurs inside a BUS01c lookup row) and is corrected below.

| model | plan reads every needed cell | with Python's `derive_changes` | what went wrong |
|---|---|---|---|
| qwen2.5:3b | 3/8 (06ffb5b9, 1d78cef6, 2e0fb2b9) | 4/8 (+4abd19dd) | pads every plan with `count_duplicates` copied from the join example (0b7af6de, 41108499, 4abd19dd); 0b7af6de reads the `Muutos-% 2023-2024` column of Yhteensä (8.07%, a legal shortcut) but never Asuminen; 41108499 reads BUS03a_km England 2025 and a 2008 row, never BUS01a; 1bbb3964 pairs every table with T5 (groups, trees, geojson, dataset vs gpkg), the right pair is one of four |
| llama3.2:3b | 3/8 (06ffb5b9, 1bbb3964, 1d78cef6) | 5/8 (+41108499, 4abd19dd) | 1bbb3964 is exactly right (T2 vs T5 plus two `count_duplicates`), the only model to get it; 0b7af6de reads `Muutos-%` for Liikenne, Teollisuus, Yhteensä, never Asuminen; 2e0fb2b9 London + three other columns, never England outside London; 0840316b applies the join example to BUS01d |
| gemma2:2b | 2/8 (06ffb5b9, 1d78cef6) | 2/8 | `change` without `field2` on Kaukolämpö/Palvelut (0b7af6de, fails); `sum` of North East everywhere (0840316b, 41108499); 4abd19dd counts Teollisuus rows; 1bbb3964 pairs groups with trees (wrong pair) |
| qwen3:1.7b (shipped planner) | 2/8 (06ffb5b9, 1d78cef6) | 2/8 | 0b7af6de reads Asuminen 2023/2024 (right) with Kaukolämpö for the total (wrong); `date_diff_days` on year columns (4abd19dd); `sum` of London on four sheets (41108499) |

Reading: few-shot plans make the 3B copy the examples' op mix, not the question's logic.
2e0fb2b9 is right for qwen2.5:3b only because example 3 (Hillside / County outside Hillside) has the identical shape; 0b7af6de, with the identical shape to example 2 (Verkehr + Wohnen), still loses the second row on every model because "residential" has to be mapped to Asuminen inside the same JSON.
No model chose the two cells of 41108499 although example 4 is that question in disguise.
Branch `prompt` measured the same thing on Dev: 3B Dev no-file 0.000 -> 0.458 (the exit gone), Train 5/12 numbers for 1.7B, and was kept out.
Conclusion for item 4: worked plan examples stop the empty exit and nothing else; the one-shot plan should go (step 4 of section 9), not get more examples.

## 7. Slot form and grounding on 3B models (scratch/fable_slots.py, scratch/slots.log)

Slot form (4.1), 9 Train questions (the held row included; the two few-shot pairs are invented), judged by eye against what the reference needs:

| slot | qwen2.5:3b | llama3.2:3b | gemma2:2b |
|---|---|---|---|
| entities right (the question's own words, both sides of a comparison) | 9/9 ("metropolitan-area total", "residential"; "London", "the rest of England"; "Liverpool's point CSV", "the GeoPackage") | 8/9 (0840316b gives "zero share", "operating revenue") | 9/9 |
| periods right | 9/9 | 8/9 (06ffb5b9 "early budget estimate") | 9/9 |
| value_mode right (5 rows with a rule) | 5/5 | 4/5 (4abd19dd "displayed") | 5/5 |
| yes_no_claim right on the 3 yes/no rows | 3/3 | 3/3 | 3/3 (also fills it on numbers-only rows: "which city's share was higher") |
| operations usable | 5/9 (0840316b `area_of_one_feature`; 1d78cef6 and 41108499 `duplicates...`; 2e0fb2b9 lacks closest) | 5/9 (2e0fb2b9 closest + change x2 is the best answer of the run; 41108499 `meaning_of_a_symbol_or_note` x2; 3d9a1704 `value_of_one_cell` x3) | 6/9 (one op per row; 41108499 `meaning_of_a_symbol_or_note`; 4abd19dd `change` with "largest" only in the claim) |
| `ratio_of_two_values` chosen on 41108499 | no | no | no |

Reading: entities, periods, value mode and the yes/no claim are copy tasks and the 3B models do them (26 of 27 cells right for qwen2.5:3b and gemma2:2b).
The operation enum is a classification task and is the weak slot (5-6 of 9); nobody picked the ratio.
Design consequence: take entities, periods, claim and value_mode from the form; derive the operation in Python from the question's words (`per` / `average ... per` -> ratio, `closer` -> closest, `largest` / `fastest` / `highest` -> argmax, `days ... between` -> date diff, `only one file` / `duplicate` -> set match, `[z]` / `treated ... as` / `mean` -> symbol), and use the model's operations only as a tie-break.

Grounding (4.2), one enum question each:

| pick | options | qwen2.5:3b | llama3.2:3b | gemma2:2b |
|---|---|---|---|---|
| G1 "residential" -> Finnish row label | 10 | Asuminen | Asuminen | Asuminen |
| G2 "total" -> Finnish row label | 10 | Liikenne (wrong) | Yhteensä | Yhteensä |
| G3 "Liverpool's point CSV" -> table | 6 describe lines | T2 (right) | T2 | T1 (wrong) |
| G4 "the GeoPackage" -> table | 6 | T5 (right) | T6 (wrong) | T5 |
| G5 "the order register" -> table | 6 | T5 | T3 | T1 (all wrong; want T4 trees-dataset) |
| G6 "passenger-kilometre totals" -> sheet | 67 `<workbook>!<sheet>: <A1 title>` | BUS08c | BUS01c | BUS06a (all wrong) |
| G7 "journey totals" -> sheet | 67 | BUS08a | BUS01c | BUS03a_mi (all wrong) |
| G8 "operating revenue" -> sheet | 67 | BUS04ei | BUS04ai | BUS04di (all wrong; want BUS04aii) |
| G9 "the rest of England" -> BUS01a column | 19 | England outside London | England outside London | England outside London |
| total | | 4/9 | 4/9 | 4/9 |

Reading: a 10-19 option pick with a translation or paraphrase in it is reliable (G1, G2, G9: 8 of 9 across models); a 67-option pick is not (0 of 9), although the titles are plain ("BUS03a_km: Passenger kilometres [note 1] on local bus services ...", "BUS04aii: Operating revenue [note 2] (in constant prices ...)").
The 6-option file pick is 4 of 9: "point CSV" and "GeoPackage" work for two of three models, "order register" for none (the describe line of trees-dataset says nothing about orders).
Design consequence: Python filters the sheet list by title words first (`passenger kilometre` matches exactly one of the 67 titles, `operating revenue` nine), and the model picks only among the survivors when more than one remains; for files, add the geometry type and the row-id style to the option text ("one row per TPO order, references TPO401 ...").
The model's part of grounding is then always a pick among 2-10 options, the size at which all three models scored 8 of 9.

## 8. Offline verification

- Train 8 (reference numbers in the answer, lead word on the 3 yes/no rows, 1 held row 3d9a1704 for the plan example only). Today: compose 14 of 19 numbers (README), writer+clean facts 10/10 of the 10 non-date numbers.
- `dev/dev_record.jsonl`, `dev_record_nofile.jsonl`, `dev/dev_synth.jsonl` via `src/run_answers.py` (answer-text judge). These cover counts, distinct, blank, share, most-common, date-diff, set difference, area sums; they do not cover ratio, two-sided comparison, Notes lookup, GTFS calendar joins.
- New synthetic questions to add to `dev/synth/make_synth.py` (expected values computed by pandas in the generator, so no hand-typed answers):
  1. Ratio: "average floor area per approved permit" = sum(floor_area_m2 where status Approved) / count(Approved); and in GTFS "stops per route" = count(stops) / count(routes).
  2. Two-sided comparison on a generated workbook (`dev/synth/files/energy.xlsx`, two blocks "Northtown" and "Southtown", rows Wohnen/Verkehr/Gesamt, columns 2020-2024, with a display format of 0 decimals): "which town had the larger rise 2023-2024 in GWh and in percent", "which is closer to its 2020 total", both with `stored` and with `displayed` Context lines (expected values differ, so the value_mode path is tested).
  3. Notes-sheet lookup on the same workbook: a Notes sheet with "Note number | Note text" and a `[z]` cell: "Can we report a zero for Southtown's 2021 Verkehr?" expected first word "No" and the note's text.
  4. Set match + duplicates: `permits.json` vs a generated `permits.gpkg` with 3 ids missing on one side and one duplicated id; questions in both named-file and "the point file / the GeoPackage" phrasings.
  5. GTFS calendar date join: "how many trips run on 2026-07-14" = trips whose service_id is active that weekday in calendar.txt plus calendar_dates additions minus removals; the current ops have no join, so the expected failure today is 0 and the step that adds it is measurable.
- Every arm reports three numbers: Train numbers 0-10, Dev named / no-file / synth (0-1), and the count of replies with a pruned sentence.

## 9. Build plan, ordered, with the expected Train effect and what would disprove each step

| step | change | expected Train (reference numbers, of 10; readability) | disproof |
|---|---|---|---|
| 1 | Writer call (4.4) fed by typed facts with entity, unit, winner, F0 verdict; number check with sentence pruning; `make_submission` unchanged | 06ffb5b9, 1d78cef6, 4abd19dd, 0b7af6de's two numbers read as the references do: 6/10 today's numbers kept, 0 hedges | a clean-input reply on Train carries a non-fact number after pruning, or any reply still starts with "The supplied data" |
| 2 | Fix compose/retrieval bugs that lose numbers already computed: displayed vs stored by `value_mode` (R3), one change sentence per entity not per sheet (R3), winner line for "closer" (R3), the two grounded tables for the join (R4) | 2e0fb2b9 82.85 / 87.60 and 1bbb3964 verdict: 8/10 | 2e0fb2b9 still prints 87.56 or omits London after the fix (then the values in `changes_between_the_cells_read` are not what the log shows) |
| 3 | Notes sheets and the shorthand row as passages and as quotable facts (R6); `is_guide` admits workbook Notes/Cover sheets | 0840316b reason quotes note 4; 41108499 names 2024 | the grounding call does not pick the Notes passage with the passage list under 12 entries |
| 4 | Slot form (4.1) + grounding (4.2) replace the one-shot plan; Python resolves cells from slots; `ratio_of_two_values` with unit algebra; sheet choice by title not by 8-block word score (R5, R7) | 41108499 6.07; 0b7af6de residential 31.02: 10/10 | the slot form misses an entity or period on more than 1 of 9 Train rows (section 7: 0-1 today), or a grounding pick among <=10 Python-filtered options is wrong on more than 1 of 9 (section 7: 1 of 9 today) |
| 5 | Model choice: run steps 1-4 with llama3.2:3b and qwen2.5:3b as the single model (one model for all calls, as the rule requires); pick by Train 8 + Dev no-file + synth | llama3.2:3b wins the writer today, the slot and grounding steps are a tie (sections 3, 7) | the chosen model's answer-text score on Dev no-file is below qwen3:1.7b's 0.708 |
| 6 | Synthetic questions of section 8 for ratio, two-sided, Notes, set-match, GTFS calendar | measurable before any Test run | a step that passes Train and fails its synthetic twin means the Train fix was special-cased |

Step order is by Train questions recovered per hour of work: 1 and 2 are compose-side and a day together; 3 is an hour; 4 is the rebuild (two days) and is the only step that needs the model to change jobs; 5 and 6 are measurement.

## 10. Which <=3B instruct model

| model | params | status | worth it? |
|---|---|---|---|
| qwen2.5:3b | 3.09B | pulled, measured | yes: writer 9/10 clean, but invents a number in 2 of 16 replies and mis-attributes a winner once; JSON-schema calls fine |
| llama3.2:3b | 3.21B | pulled today, measured | yes, first choice for the writer: 10/10 clean, 0 invented, shortest replies, 2 s each; 3.21B is 7% over the starter's assert, same class of overage as qwen2.5:3b (Alex's call) |
| gemma2:2b | 2.6B | pulled today, measured | yes, the safe-size fallback: 10/10 clean, 0 invented; drops the "No" once, repeats a sentence once; no `think` flag |
| qwen3:1.7b | 2.03B | pulled, in use | see scratch/write.log for its writer row; its plan accuracy is the baseline |
| qwen3.5:2b | 1.9B | pulled | not run today; Dev named 0.958 on the old code (README) |
| smollm3 | 3.08B | not pulled | HYPOTHESIS: strong instruction following at this size, has a thinking mode; worth one writer run if llama3.2:3b is rejected on size |
| granite3.3:2b | 2.5B | not pulled | HYPOTHESIS: good at structured output; lower prose quality than gemma2:2b in my experience; third in line |
| gemma3:1b / gemma3:4b | 1B / 4.3B | not pulled | 1b too small for the grounding picks, 4b over the limit |
| phi4-mini | 3.8B | pulled | over the limit; excluded |

The rule allows one generative model per question, so the writer's model is also the slot and grounding model; section 7 measures those steps on the same three models.

## 11. Found broken or misleading (not in the levers doc)

- `compose.change_sentence` ignores the displayed series entirely (`compose.py:68`); `fact_lines` prints both; the Context's "visibly formatted" rule is honoured in the facts and lost in the answer.
- `compose.answer_text` ranks changes by word overlap and caps at 3, so a comparison across sheets prints one side three times (`compose.py:136-142`).
- `ops.plan_and_run` KEY_CHECK pairs the first two tables holding the key (`ops.py:551`), never the two the question names.
- `ops.describe` cuts columns at 40 while `plan_schema` offers all 58 (`ops.py:460` vs `ops.py:479`): the model can pick a column it was never shown (`'2023 (56)'`, the smoothed series, chosen by qwen2.5:3b on 4abd19dd).
- `ops.case_tables` block cut: the 8 kept DfT blocks are a tie-break among 16 blocks scoring 5; BUS04aii (score 4) is unreachable for 0840316b whatever the model does.
- `agent.YES_NO` matches "Are any references present ..." (1bbb3964) but the reference answer has no Yes/No word; a "No." lead is still right there. It matches 0b7af6de's second sentence; the lead goes to the front of the paragraph while the reference puts it at the second sentence. The judge scores elements, so a front "No." is probably fine; HYPOTHESIS, untested.
- The README's writer table ("Python writes the answer: Dev named 1.000") measures whether a number is present, not whether the sentence is readable; it cannot see R1.
