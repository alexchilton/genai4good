# Review 2: Python-only fixes for the PIPELINE class (Fable, 2026-11-22 afternoon)

Scope: read-only review plus small checks on the Mac.
I ran no model, no Ollama, no vLLM and no upload.
"Measured" means computed on the Mac on 2026-11-22 about 17:00 CET from `scratch/full600_box.jsonl` (the run behind `subs/full600_box.md`, board 0.5866), `dev/labels/all.jsonl`, `data/cache/tables`, `data/cache/ocr` and the page texts of `src/textfacts.pages`, with `tools/match.found2`.
The check scripts are in the session scratchpad (`g4g_a.py` to `g4g_e.py`), not in the repo.
No label text is printed here: rows are named by ID, and patterns are described from the questions and the traces.
I read HANDOFF.md, docs/m10_misses_2026-11-12.md and docs/report_retrieval_2026-11-13.md first.
All weights below are shares of the Zindi-shaped label score (per case, then per domain), so they add up to the 0.2145 that the run loses on the labels in my recount.
Board gain is an ESTIMATE at the HANDOFF's rate (+0.003 labels is about +0.002 board).

## 0. Short answer

1. PIPELINE is 186 elements and 0.111 of label score, a little over half of all loss (0.2145).
2. 50 of those elements are distinctive values that already sit verbatim in one parsed unit (a cached PDF table row, a sentence, an OCR line) and never reach the fact list: 0.026 of label score.
   This is selection, it is Python-only, and it can be gated without a model: "is the element in the fact list now".
3. The largest single fix is to choose table rows by their own cells, not by the table caption: 20 elements in about 11 rows already parsed, 19 of them with a simple anchor to the question.
4. The structured half (76 distinctive elements, 0.044) is not one bug; four general operations cover the patterns I read: time intervals, arithmetic stated in the question, two-file key comparison, a file's technical facts.
5. A route to the board that needs no model run exists: `scratch/append_fact.py` appends a fact line the answer lacks; new facts from the fixes below flow through it.

## 1. Where the PIPELINE loss is (measured)

Totals on full600_box: OK 1,144 elements, PIPELINE 186, WRITER or DROPPED 173.
Label score lost: 0.2145 in all, 0.1109 PIPELINE, 0.1035 WRITER and DROPPED.
PIPELINE by domain: urban_greenery 0.0413, transport 0.0397, buildings_energy 0.0299.
115 rows have a PIPELINE miss; 22 of them are refusal-style answers; 25 rows miss every element; 73 of 153 cases are touched and the top 10 cases hold 33% of the loss.

Split of the 186 elements by where the value is ("distinctive" = a decimal, a number of 100 or more, or a string of 4 or more letters; short values match by chance and are counted apart):

| where the missed value is | elements | weight |
|---|---:|---:|
| structured sources (lookup, join or computation), distinctive | 76 | 0.0438 |
| verbatim in report or guide page text, distinctive | 22 | 0.0121 |
| verbatim in a cached PDF table, distinctive | 19 | 0.0096 |
| yes/no verdict not in the fact list | 13 | 0.0109 |
| structured sources, short value | 9 | 0.0111 |
| image source, not in the OCR text, distinctive | 9 | 0.0047 |
| text-only sources, value not verbatim (derived), distinctive | 9 | 0.0037 |
| verbatim in cached OCR text, distinctive | 8 | 0.0032 |
| others (short values in tables, text, OCR; value already in the question) | 21 | 0.0118 |

For the 50 distinctive elements that sit verbatim in one unit, the anchor that would have found the unit:

| unit | anchor between the question and the unit | elements | rows | weight |
|---|---|---:|---:|---:|
| table row | 2 or more question words in the row | 13 | 5 | 0.0060 |
| table row | a number quoted in the question is in the row | 4 | 4 | 0.0025 |
| table row | a proper name of the question is in the row | 2 | 1 | 0.0012 |
| table row | none | 1 | 1 | 0.0007 |
| sentence | a proper name of the question | 5 | 3 | 0.0028 |
| sentence | 2 or more question words | 6 | 4 | 0.0024 |
| sentence | a number quoted in the question | 2 | 2 | 0.0008 |
| sentence | none | 9 | 9 | 0.0060 |
| OCR line | a proper name of the question | 1 | 1 | 0.0003 |
| OCR line | none | 7 | 5 | 0.0030 |

## 2. Fixes, ranked by label weight per hour of work

Every fix below is Python in `src/`, changes only the fact list, and has the same cheapest test.
Cheapest test for all: rebuild the facts for the 600 rows with no model call, then count PIPELINE elements that are now found in the fact list, and count OK elements whose fact line disappeared (must be 0).
Where: Mac CPU, minutes.
Then the usual gate on synthetic twins and the regression sets before any answer is rewritten.
To reach the board without a model run: `scratch/append_fact.py` (measured today at +0.003 to +0.006 labels on the old facts) appends the new fact lines; the file is 236,317 bytes of 262,144, so about 25 KB are free.
A fix counts only if it follows a pattern seen on several rows; the row IDs I read are listed so that the check can be made on the other rows.

### 1. Pick table rows by their cells, not by the caption (textfacts.cell_table_facts)

- What it changes: today a cached PDF table is read only when the question names it ("Table 2") or shares 3 content words with the table (docstring, line 627).
  Change: score every row of every in-scope cached table against the question (content words, numbers quoted in the question, proper names); admit the best rows whatever the caption says; keep the cap of 4.
  Add one group fact when the question asks how many items fall in each class: the count of rows per value of a category column or per ID prefix.
- Measured reach: 20 distinctive elements in about 11 rows sit in cached table rows and are in no fact line; 19 of the 20 have one of the three anchors.
  Weight 0.0104, plus part of the 0.0051 of short values in tables.
  (The first table counts 19: one element is found in a table row and in a page sentence.)
  Rows read: 54cc3f4c, d8a4bdae (case 1cfaae85), 851c36d1, 65723dc8 (case 0f39dd6d), 18a9e136.
- What must be true for it to win: the 3B writer uses a table row when it is in the facts.
  The run's own rate says yes for 87% of elements that are in the facts (1,144 OK against 173 WRITER or DROPPED).
- Cost: half a day with twins.
- Gain, ESTIMATE: +0.005 to +0.008 labels, about +0.004 board.
- Risk: more rows per question push other facts out; cap by score, and check the 97 rows whose text facts changed on 2026-11-13 for losses.

### 2. Arithmetic that the question states, applied to the looked-up value (textfacts.question_arithmetic)

- What it changes: today Python does part-of-whole, percentage-point gaps and three report forms (docs/report_retrieval_2026-11-13.md).
  Add the chain forms: "undo the division by k", "p% of that at r per unit", "a length at a stated scale", unit conversion of the result; the fact line states the formula and the result at the decimals the question implies.
- Measured reach: the cue (assume, suppose, hypothetical, undo, convert, imagine, per square metre, scale) is in 63 Test questions; 14 of those rows have a PIPELINE miss, 26 elements, weight 0.0144 (13% of the PIPELINE loss).
  Rows read: d28c224c (base value in the facts, the product not), fa50a0da (the model did the product itself and missed by 0.01), 968e0e92.
- What must be true: the base value in the fact list is the right one.
  In fa50a0da it was not (a total over all buildings instead of the one building), so this fix alone recovers only part.
- Cost: half a day.
- Gain, ESTIMATE: +0.004 to +0.007 labels, about +0.003 board.

### 3. Sentence anchors before ranking (textfacts.sentence_facts)

- What it changes: before the ranking, admit at most 2 sentences that hold a number quoted in the question, or a proper name of the question together with a figure.
- Measured reach: 22 distinctive elements sit verbatim in a page sentence; 13 have an anchor (5 proper name, 6 two words, 2 quoted number), weight 0.0060; 9 have none (0.0060) and need something else.
  Rows read: de16b9dc, 4955ecfb (case 7c94e265), 79b9a1c9, adf804e8.
- What must be true: the anchored sentence is the answering one, not another that repeats the figure; the 2026-11-13 run found exactly that failure once (076e61fe), hence the cap of 2.
- Cost: 2-3 hours.
- Gain, ESTIMATE: +0.003 to +0.005 labels.

### 4. Clock intervals, and a filter value in the table's own language (ops lookup)

- What it changes, part a: a cell of the form HH:MM-HH:MM gets its length in minutes as a fact, and two such cells in one answer get their difference.
- Part b: when a filter value from the question matches no value of the column, try the column's own distinct values through a small fixed map (English weekday and month names to French, yes/no to oui/non) before falling back to another row.
- Measured reach: the interval cue (interval, duration, how long, minutes, hours, closes) is in 15 Test questions; 6 rows have a PIPELINE miss, 13 elements, weight 0.0099.
  An English weekday is named in 5 Test questions.
  Row read: 1c02e517: the trace shows the lookup returned the row of another weekday than the one asked, and no interval length was computed.
- What must be true: the wrong-row fallback is general and not one file.
  I saw it on one row only; check the other 4 weekday rows and the 15 interval rows before writing code (the rule against one-row triggers).
- Cost: 2-3 hours.
- Gain, ESTIMATE: +0.004 to +0.008 labels; most of it sits in single-row cases, see check 3.

### 5. A sufficiency question needs the second file's value, not only the verdict (verdict path)

- What it changes: when the verdict line is the template "the record alone does not establish it" and a second in-scope table shares a key with the first, look the same entity up in the second table and state its fields as a fact.
- Measured reach: the template is in 6 Test traces; 3 of those rows have a PIPELINE miss, weight 0.0105 (10% of the PIPELINE loss in three rows).
  Sufficiency wording (is that enough, does that mean, can we call, necessarily) is in 26 Test questions; 10 have a PIPELINE miss, weight 0.0171.
  Row read: 15328645: the trace counts matching records in the second file where the question needs that record's state field.
- What must be true: the shared key is found without a model (same values in an id-like column of both tables).
- Cost: half a day.
- Gain, ESTIMATE: +0.003 to +0.006 labels.

### 6. OCR: fuzzy line selection first, then a second OCR pass (tools._tesseract, text facts for images)

- What it changes, part a: for OCR sources only, match question words to OCR words with one edit allowed on words of 5 or more letters; 7 of the 8 distinctive elements that are in the OCR text have no exact anchor because the neighbouring words are misread.
- Part b: a second tesseract pass on the two map sheets: 3 x 3 tiles at twice the size, page-segmentation modes 11 and 6, union of lines with the current 2 x 2, psm 3 text.
- Measured reach: image rows are 15; their PIPELINE loss is 0.0112; 8 distinctive elements are in the OCR text and not selected (0.0032), 9 are not in the OCR text at all (0.0047).
  Rows read: 96b19d08, c1c9e15a, 42ba3d19, 0f22c57c.
- Cheapest test for part b: count how many of the 9 are verbatim in the new OCR text; Mac CPU, a few minutes for two images; no model.
- What must be true: the legend text is legible to tesseract at a larger size; one of the rows read asks for a fill colour, which no OCR gives.
- Cost: 2 hours.
- Gain, ESTIMATE: +0.002 to +0.004 labels.

### 7. Two-file key comparison as an operation (ops)

- What it changes: a new operation that, for an id-like column present in two in-scope tables, states the count of shared keys, keys only in the first and keys only in the second, and whether named values of the question are present in each.
- Measured reach: the cue (shared, only one side, present in, missing from, match by, both files, one-to-one) is in 14 Test questions; 4 have a PIPELINE miss, weight 0.0033; all loss on the 14 rows is 0.0067.
  Rows read: 11d58094, d9a580f4.
  The same fault was two of the three "wrong table" rows in docs/m10_misses_2026-11-12.md, so it is a pattern across three cases.
- Cost: 3 hours.
- Gain, ESTIMATE: +0.002 to +0.004 labels.

### 8. A technical card per file (new small module)

- What it changes: on a question about decoding, coordinate systems or calendar counts, state the file's detected text encoding and decimal mark, the horizontal and the vertical reference codes of a LAZ, GeoTIFF or GeoPackage as two separate facts, and "year Y has 366 days" when a year is counted.
- Measured reach: the cue is in 11 Test questions; 3 have a PIPELINE miss, 6 elements, weight 0.0042.
  Rows read: 42b16149, 2f7e8409, 54bf8891 (the last is in the m10 list as "a side fact never reaches the writer" and is still missed).
- Cost: 3 hours.
- Gain, ESTIMATE: +0.002 to +0.003 labels.

### Sum

The eight weights overlap (one row can carry two cues), so they do not add.
ESTIMATE for all eight together: +0.02 to +0.03 labels in the fact list, about +0.015 to +0.02 on the board if the answers are rewritten, and about half of that through `append_fact.py` alone.
The fit's residual sd is 0.018, so one upload cannot confirm any single fix; the gate is the fact-list count.

## 3. Checks: things that may be wrong in what we measured

1. **The label matcher misses a number written with an ASCII minus.**
   `found()` in `src/run_answers.py` parses "-21.74" as a negative number and compares it with the label and with the label's absolute value, never with its own absolute value.
   Measured: 4 PIPELINE elements in 4 rows become OK when a minus directly before a digit is tolerated; the typographic minus already passes.
   Small, but the class counts (186 / 135 / 38) carry it, and so does every label score.
2. **13 PIPELINE elements are yes/no verdicts** (weight 0.0109, 9 of them in urban_greenery).
   "Not in the fact list" is true, but the verdict comes from the guide step, which is the model, not Python.
   The Python-fixable PIPELINE count is nearer 169 than 186.
3. **The 13 single-row cases hold 14% of the PIPELINE loss** (0.0161 of 0.1109; 13 of 600 rows).
   A case of one row weighs as much as a case of twelve in the Zindi-shaped score.
   Fixes 4 and 5 draw most of their weight from such rows, which is where the rule against one-row triggers bites hardest; the reach counts above (15, 5, 26 questions) are the evidence that the patterns are wider than the rows.
   The per-case weighting itself is our reading of the Evaluation page; if the board averages per row, these weights are wrong by up to a factor of 12.
4. **My recount of the label score is 0.7855; HANDOFF says 0.795 Zindi-shaped for the same run.**
   I scored the `answer` field of `scratch/full600_box.jsonl`; `tools/score_sub_labelled.py` scores the finalised .md file.
   I did not reconcile the two; the weights in this note are from the jsonl.
5. **Short values match by chance.**
   28 PIPELINE elements, apart from the 13 verdicts, are whole numbers under 100 or short strings; "found in a table" for those means little, so I kept them out of every reach count.
   The same weakness is in `found2` when it marks such an element OK in a long answer.
6. **The HANDOFF header says "state on 2026-11-17 08:55 CET"; its content is from 2026-11-22.**
7. **Zero-operation rows.**
   104 Test rows have no operation in the trace and carry 0.0453 of the PIPELINE loss (41%); most are report-text rows, where no operation is expected, but I did not separate those from structured rows where the planner returned nothing.
   That split is one more count on the traces and would say how much of the structured loss is "no plan" against "wrong plan".

## 4. What I did not check

- Any answer rewritten with new facts; nothing here ran a model.
- `src/verdict.py`, `src/ops.py` and the planner prompts line by line; fixes 4, 5 and 7 are described from traces, not from the code.
- Whether the HTML versions of the three papers could supply the tables that pdfplumber misses: the five HTML sources hold no table markup (0 `<table` tags), so they cannot.
- accra.pdf Tables 2 to 5: they are not in the ruled-table cache (it holds Tables 1, 6, 7 and 8); they reach the facts only through the block parser, and I did not measure what it misses.
- WRITER and DROPPED classes; out of scope here.
