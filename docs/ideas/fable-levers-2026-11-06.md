# Levers left to raise the score, 2026-11-06

Written by Fable at about 20:50 CET from the repo at commit 3b556d7, with v4 running (15 of 600 answers in `logs/test_v4.jsonl` at 20:32).
No Test question, Test answer or submission file was read; every Test number below is a count over code paths or file structure.
Skipped: I ran no model call and no Dev or Train run; every Dev and Train number comes from the logs named next to it.

## Summary (5 lines)

1. The score is 80% correctness and at most 20% evidence, so the first three levers are about the answer text: the guide verdict (`partly` on 12 of 15 v4 answers and 6 of 8 Train answers), a lead word the model ignores, and comparisons the model gets wrong after Python computed the right numbers.
2. The evidence line is worth 0.2 x c per element and today it cites the first operation, not the cells behind the answer's numbers; on 3 of 8 Train questions it names another sheet or row than the reference does.
3. About 140 of 600 Test questions (roughly 0.22 of the score weight) cite no file the operation layer can open: JSON record lists (84 questions), GTFS zips (22), rasters (66), point clouds (38), IFC (24), non-guide PDFs (64) and HTML (44).
4. The Dev set has no yes/no, trap or "insufficient" question, while 327 of 600 Test questions have a yes/no part, so the verdict layer is unmeasured outside 3 Train rows.
5. The 8-question Train set cannot rank any two of these levers against each other; it can only show that a mechanism fires on the one question it was built from.

## Scoring side (StarterNotebook.ipynb, cell "Understand the metric")

The organiser's LLM judge scores each required answer element: correctness c and evidence support e, each 1, 0.5 or 0.
Element score = 0.8 x c + 0.2 x c x e.
The question score is the mean over elements; questions aggregate within cases, cases within topics, and the three topics weigh equally.
"Unsupported or contradictory claims prevent full correctness credit."
"A matching number with the wrong unit or scope is not correct."
Evidence earns nothing for an incorrect conclusion.

What this means for us, with numbers:

- Evidence can add at most 0.2 x (correct mass).
  At the current 0.0997 the correct mass is between 0.10 and 0.125 (0.0997 if e were 1 everywhere, 0.0997 / 0.8 if e were 0), so a perfect evidence line is worth at most about 0.025 today.
  Correctness levers come first.
- Cases weigh equally inside a topic: 72 buildings_energy cases, 41 transport, 48 urban_greenery (Test.csv, 2026-11-06).
  Case sizes run 1 to 12 questions; a question in a 1-question transport case weighs 1 / (3 x 41) = 0.0081, a question in the 12-question transport case 0.00068, 12x less.
  Eight buildings_energy cases, seven transport and three urban_greenery have one question; any triage should weight by 1 / (3 x cases_in_domain x questions_in_case).
- Extra sentences are a cost, not padding.
  Train 06ffb5b9 (trimmed run) adds "The guide confirms the use of the computed value without modification"; Train 4abd19dd adds "Espoo had the fastest percentage growth" after naming Helsinki.
  Both are unsupported or contradictory claims under the rubric.
- One evidence line per question: 148 Test questions have two question marks and 125 of those also have a yes/no part.
  With one line, the second element's e is at best 0.5, which costs at most 0.1 x c on that element.
  Whether the two failed multi-line uploads failed on the line count or on a field inside a line is not recorded in the repo; commit b5f6a1c (three fields, no `|` in a field) and ffb67b2 (one line) landed the same day.
  Only a two-line submission settles it, and that costs one of the 20 slots: Alex's call.
- Rounding: 378 of 600 Test questions carry a decimals rule in the Context ("to two decimals" dominates; also one, three and five decimals).
  Whether the judge marks 8.0681% wrong against a reference of 8.07% is not documented anywhere in the repo.
  HYPOTHESIS: it is read as correct but it is a free risk to remove.

## Yesterday's plan (docs/ideas/fable_ideas_2026-11-05.md): done, measured, open

- 1a dossier: tables and numbered guide passages are done (`src/ops.py`, `src/guides.py`).
  The Conventions parser is only the CRS (`retrieve.metric_crs`); decimals, HALF_UP, nodata, page offsets and sibling questions are open.
- 1b router: not built; every question gets the plan call and the guide check.
- 1c typed operations: done for records and sheet cells (15 ops, `ops.OPS`), with areas and lengths as columns.
  Raster, 3D, GTFS, IFC, LAZ and distance or buffer operations are open.
- 1d verify: `ops.retarget` runs the same operation on every other table with the field; the predicate side is open (lever 6).
- 1e interpretation: the JSON verdict with an enum passage id is done; the code dictionary for [z] and friends and the Notes sheets are open (lever 8).
- 1f compose: Python writes fact sentences and the model writes prose; the lead word is a prompt instruction, not a Python action (lever 1).
- 2 evaluation: 24 record questions on Train files with a deterministic fact judge (`src/run_dev.py`), measured and now reproducible (Dev named 1.000, no-file 0.833 in `logs/ctx_ab/dev_ctx2_nf.out` and `dev_ctx3_nf_h1/h2.out`).
  No yes/no, trap or insufficient questions, no judge on the answer text, no geometry fixtures; 8 unit tests in `tests/test_ops.py`.
- 3 model: measured; qwen3:1.7b kept (README "Now").
- 5.2 interpretation-first submission: not made as such; v1 was retrieval plus model code.
- 5.4 and 5.5 (conventions, composer, geometry by Test frequency): open.

## Ranked levers (at most 8)

### 1. Verdict and lead: let Python decide when there is no yes/no part, drop `partly` as a lead, and prepend the lead itself

Mechanism: the guide check only returns a verdict when `agent.YES_NO` matches (else the verdict is `numbers_only` and no lead is written), the lead enum for yes/no questions is yes / no / cannot_determine, and Python prepends the lead to the answer text instead of asking the model to.
Evidence: `agent.py:197-207` passes "LEAD WITH" in the prompt and never checks the reply; in `logs/ctx_ab/train_ctx_qwen3_1_7b.jsonl` 0840316b has verdict `no` and the answer starts "The workbook supports", 0b7af6de has verdict `partly` and starts "The total".
README "How it works" and notebook 01 section 7 both say Python sets the first word; the code does not.
`partly` is the verdict on 6 of 8 Train rows (same log) including three numbers-only questions (1d78cef6, 2e0fb2b9, 4abd19dd), and on 12 of 15 v4 rows (count over `logs/test_v4.jsonl`, 20:32).
327 of 600 Test questions match `YES_NO`; a wrong lead sets c to 0 on that element whatever the numbers say.
Smallest test: 12 yes/no questions on the Train files with a known verdict (the Liverpool SourceGuide rules, the DfT Notes, the Helsinki guide), scored by first word; one Dev run is about 2 minutes on the laptop (dev runs in `logs/ctx_ab` take 7-10 s per question).
Cost: 30 minutes to write the questions, 2 minutes per run.
Disproof: the first-word accuracy on those 12 does not move when `partly` leaves the enum and Python prepends the word, or Train 0840316b and 0b7af6de still do not start with No.
HYPOTHESIS: thinking on for the guide check (it is off, `agent.py:234`) raises verdict accuracy; Alex measured thinking only on the code calls (README "What failed").

### 2. Evidence line = the cells behind the answer's numbers

Mechanism: every `change` result and every one-row sheet result carries its cell address as the locator ("file, sheet S, cell AA22"), `auto_changes` and `derive_changes` results get evidence lines, and the one line that goes to Zindi is the one whose number appears in the answer text (fallback: the first operation).
Evidence: `ops.py:513-533` appends evidence only inside the plan loop; the changes Python adds at `ops.py:530-532` carry cells (`val["cells"]`, line 319) but never reach `evidence`; `make_submission.py:60` keeps `ev[:1]`.
Train 2e0fb2b9 (trimmed run): the answer's 82.8782% comes from BUS01a, the evidence line cites BUS01d; reference evidence is BUS01a H23, T23, H29, T29.
Train 4abd19dd: evidence cites the Kaukolämpö row, reference cites AA22/Z22, AA35/Z35, AA48/Z48.
Train 0b7af6de: evidence cites Kaukolämpö, reference cites AA9/Z9, AA11/Z11.
Two of 8 Train lines name the reference's location today (06ffb5b9, 1d78cef6).
Worth 0.2 x c per element, so at most about 0.02 at the current score and about 0.06 at 0.30.
Smallest test: Train 8, count the lines whose sheet and cell (or key=value) appear in the reference evidence; target 6 of 8.
Cost: one Train run, about 5 minutes.
Disproof: the chosen line still names a row the answer does not use on 2e0fb2b9 or 4abd19dd.

### 3. Python finishes the comparison: argmax, closest-to-baseline, ratio of two cells, and the Context's decimals

Mechanism: when the facts hold two or more changes with the same column pair, Python adds "largest difference: X; largest percent change: Y; closest to the earlier value: Z"; when two single-cell results exist and the question has "per", "ratio", "average" or "divide", Python adds both quotients; the fact sentences are formatted to the decimals the Context names (regex over "to (one|two|three|five|N) decimals?", 378 Test questions) instead of the fixed 4 in `ops.fact_lines` (`ops.py:551-557`).
Evidence: Train 4abd19dd names Espoo as fastest with 8.0924% after Python wrote Helsinki +10.7480% (same log); 2e0fb2b9 gives both percentages and never says which is closer; 41108499 has no number because the quotient of bus03 BUS03a_km E29 and bus01 BUS01a P29 is never formed and the plan read "sum of row_label" instead.
Train 0b7af6de prints 8.0681% and 2e0fb2b9 prints 82.8782% against references with two decimals.
Test counts: largest 11, highest 10, least 12, most 10, smallest 4, closest 3, rank 5, compare 28; "per " 30, ratio 19, divide 8, average 17.
Smallest test: Train 4abd19dd, 2e0fb2b9, 41108499 plus 4 Dev questions on the Helsinki sheet (largest rise, fastest growth, ratio of two totals, a two-decimals percentage) judged on the facts.
Cost: 30 minutes plus one Train run.
Disproof: the planner still does not read the two cells a quotient needs (41108499 is the case to watch), so Python has nothing to divide.

### 4. Readers for the files the pipeline never opens: JSON record lists and GTFS zips first

Mechanism: a JSON file that is a list of dicts (or a dict with one list value) becomes a table through `pd.json_normalize`, and a zip whose members are GTFS text files becomes one table per member; both then flow through the existing plan.
Evidence (file structure only, `SourceManifest.csv` plus a top-level parse): pyogrio rejects Records.json, BuildingDetails.json, DCC.json (15,962 records), DLR.json (16,235), records.json (7,531); `ops.case_tables` catches the error and drops the file (`ops.py:150-151, 171-172`).
84 Test questions cite such a file, 35 of them with no other table at all (about 0.11 of the score weight); 22 questions cite seremban_a.zip or seremban_b.zip and no reader opens a zip (`tools.zip_table` exists but nothing calls it).
In total 140 of 600 questions get no table (about 0.22 of the weight); the answer then rests on the guide verdict or on free model code.
Smallest test: a 3-record JSON fixture and a 3-stop GTFS zip in `tests/test_ops.py`, then a Dev question cannot be written because no Train file has these formats (Test sources are inference-only).
Cost: 2 hours; the gain is only measurable on the board.
Disproof: the next submission's buildings_energy score (the JSON-list families are there) does not move.

### 5. Guide material the model never sees: small dict JSON, Notes sheets and non-guide PDFs as passages

Mechanism: `guides.is_guide` also admits a `.json` under 25 kB that parses to a dict (flattened to "key.path: value" lines), the Notes, Cover and ReadMe sheets of a workbook (one passage per note row), and any cited PDF under 40 pages; the existing 7,000-character ranking keeps the budget.
Evidence: `guides.py:33-39` admits only .md, .txt and name-matched .pdf or .docx; 288 Test questions cite a dict JSON that neither path shows (DERIVATION.json, SourceProjection.json, Collection.json, PageMap.json, metadata.json and CKAN records); 64 cite a PDF that is not a guide by name; 44 cite HTML.
Train references 0840316b and 41108499 cite "bus04ii.ods, Notes, note 4" and "bus03.ods, Notes, note 1"; those sheets exist (Notes with a note-number table in every DfT workbook, checked 2026-11-06) and are never passages.
On Test the Notes part is small: 4 workbooks with a Notes sheet plus ReadMe_21022024.xlsx and the Estonian "LOE MIND" sheet, about 16 questions.
The JSON part is large by citation count but I could not check what those files say without reading Test material, so its value is HYPOTHESIS.
Smallest test: Train 0840316b and 41108499 (the only two with a Notes reference) plus Dev: the guide check must pick the Notes passage.
Cost: 1 hour plus one Train run.
Disproof: the verdict on 0840316b stays off "No" with the note in front of it, or the plan prompt grows past the 6,746-character maximum the context cut bought.

### 6. Predicate retarget: run the operation again with the question's own value when the plan dropped it

Mechanism: for every shown predicate whose value is a whole word of the question and whose table the plan used without that predicate, Python runs the same operation with the predicate added and writes both results, the filtered one first.
Evidence: `logs/ctx_ab/dev_ctx2_nf.out` dev09n (Woodland) and dev12n (Group) fail with `where: []` though both predicates are on the list; dev08n flips between runs (`dev_ctx3_nf_h1/h2.out` BAD, `dev_ctx2_nf.out` OK).
`ops.retarget` (`ops.py:465-479`) does this across tables but not across predicates.
150 Test questions contain "how many" and most carry a filter word.
Smallest test: Dev no-file, target 1.000 from 0.833; 2 minutes.
Disproof: the answer model reports the unfiltered number when both are present (check the three Dev answer texts, not only the facts).

### 7. Stop offering prose files as tables

Mechanism: a `.txt` is a table only when it has at least 3 rows and a header without spaces, or its name is a GTFS member.
Evidence: `ops.py:147-149` accepts any `.txt` whose first line has a comma unless the name starts with readme or source; ReadingGuide.txt (two source ids, 64 citations) parses as a 2x6 table and is listed as Tn with its sentence fragments as fields.
Attribution.txt and the DfT severity guidance fail to parse and are dropped, which is fine.
Cost: 10 minutes; test: `ops.case_tables` on those two source ids returns no table.
Disproof: none needed; this only removes noise, and its gain is unmeasurable except through the plan's choices.

### 8. Rasters, point clouds and IFC, by weight: zonal class area first

Mechanism: a `zonal` operation (rasterio `geometry_mask`, cell centres, nodata excluded, geodesic cell area) with the question's class codes as an enum from the raster's values, then LAZ classification counts (laspy) and IFC entity counts (ifcopenshell); each returns value plus locator like the record ops.
Evidence: 66 Test questions cite a .tif (about 0.10 of the weight), 38 a .laz (0.08), 24 an .ifc (0.04); no reader beyond the catalog card exists; Context words nodata (28 questions), HALF_UP (24), EPSG (84).
Smallest test: a 3x3 raster and a cube fixture in `tests/`; the plan quality is again board-only.
Cost: a day; rank it after 1-7 because the first three are hours and apply to every family.
Disproof: a submission with zonal results scores no higher on urban_greenery than one without.

## Where Train is too small

Eight scored questions, three cases, three file families (Helsinki xlsx, DfT ods, Liverpool CSV/GeoJSON/GPKG).
One question flipping moves the Train score by 0.125; the context cut's 2 of 8 to about 4.5 of 8 is two or three questions.
Train cannot decide lever 1 (three yes/no rows), lever 5 (two Notes rows), levers 4 and 8 (no such files) or the rounding question (no judge).
It can show a mechanism fires: 41108499 for the quotient, 4abd19dd for argmax, 2e0fb2b9 for the evidence cell.
Dev decides levers 3 and 6 only on record facts, not on answer text.
The board decides the rest, one submission a day until 2026-12-13, and v4 at about 49-64 s per question (15 rows in 16 minutes) is 8 to 11 hours per full run.

## Found broken or misleading

- README "How it works" and notebook 01 sections 7 and 9 say Python sets the first word of a yes/no answer; `agent.py:197-207` only puts "LEAD WITH" in the prompt, and the model ignored it on 2 of 3 Train yes/no rows.
- `ops.case_tables` loads ReadingGuide.txt as a 2x6 table (`ops.py:147-149`).
- Evidence lines never come from `auto_changes` or `derive_changes` (`ops.py:530-532`), though those are the facts the answers use on the Helsinki and DfT questions.
- Five Case_IDs span two domains, so the per-case weight sum is 0.966; the weights above are approximate.
- README "Now" still says "Next: cut the context"; the cut landed in d68de17.
