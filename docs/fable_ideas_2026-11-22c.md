# Review 3: the evidence share, and what the uploads are for (Fable, 2026-11-22 evening)

Scope: read-only review plus four short counts on the Mac CPU, about 18:30-18:45 CET.
No model call, no upload, no code change.
From `dev/labels/` I took one count only (expected elements per row); no label text was printed or copied.
"Measured" means counted from `subs/full600_box.md` (the board file), `scratch/full600_box.jsonl` (its run), `data/raw/Test.csv` and `data/raw/Train.csv`.
I read docs/queue.md, HANDOFF.md (item 0 in full), the evaluation text in docs/competition/pages.md, docs/label_board_calibration_2026-11-18.md, the header of tools/finalize_sub.py and section 2 of docs/fable_review_2026-11-22b.md.
Not read: src/ beyond three grep hits.

## 0. My opinion in five lines

1. The queue works on the 186 + 135 + 38 elements the labels can see; each fix is worth about +0.002 on the board.
   The larger loss is one the labels cannot see, and nobody is working on it.
2. The fit says a file with every key value right would score 0.711 (0.775 x 1.0 - 0.064).
   So about 0.29 is taken by the judge from answers our matcher calls right: half credit, the cap for unsupported statements, and the evidence share.
3. The evidence share is the one piece of that we can change without a model, and the board file gives it the minimum: one line, one source, on all 600 rows.
4. The rule that forces one line came from files that failed for their size.
5. 13 uploads are left for 21 days; "not worth a slot" is the wrong test. A slot is worth using whenever the file differs from a scored file in exactly one thing.

## 1. What I measured

### 1.1 The board file's evidence

- Evidence lines per row: 1 on 600 of 600 rows; distinct sources cited per row: 1 on 600 of 600.
- Bytes: answers 128,789, evidence 75,715, whole file 236,317 of 262,144; the median evidence line is 108 bytes.
- The run itself produced more: 2 or more evidence lines on 579 rows (8 or more on 209), and 2 or more distinct sources on 507 rows.
  `tools/finalize_sub.py` keeps the first line and drops the rest.
- Numbers in the uploaded answers (2 or more digits, years left out): 1,588.
  In the uploaded evidence line: 526 (33.1%).
  In any evidence line the run produced: 732 (46.1%).
  On 140 rows a dropped line holds an answer number that the kept line lacks.
- Caveat: an answer number can be a computed value that no source cell holds, so 100% is not the target; the locator matters more than the quoted number.

### 1.2 What the organisers' own evidence looks like

- Train has 9 rows with reference evidence; of the 8 I read, 6 cite more than one locator (two to four cells, or two files, or a cell plus a note).
- The reference lines are locators only ("file, sheet, cell"); none carries a quoted claim.
- Test questions list 2 or more Source_IDs on 574 of 600 rows (4 or more on 457).
- The labels expect 2 or more elements on 504 of 600 rows.

### 1.3 What the rules say the judge does

- Question score = mean over elements of 0.8 x correctness + 0.2 x correctness x evidence support.
- Evidence support per element: 1 for a complete reference, 0.5 for incomplete, 0 for missing or wrong.
- "Unsupported or contradictory statements relevant to an element prevent full correctness credit for that element."

### 1.4 The arithmetic

- Board 0.5866 = c x (0.8 + 0.2 x e), with c the mean correctness and e the mean evidence support on correct elements.
- If e is 0.5 today (one locator where the reference has several), c is 0.652 and raising e to 0.75 is worth +0.033; to 1.0, +0.065.
- If e is already 0.9, c is 0.599 and the whole headroom is +0.012.
- Nobody knows e. HYPOTHESIS: it is nearer 0.5 than 0.9, because 6 of 8 references need several locators and we send one.
- For scale: the four fixes shipped today add 35 elements, about +0.002 labels each.

## 2. Ideas, ranked by expected gain per hour

### 1. An evidence-only upload (not in the queue)

- What it changes: nothing in any answer; the evidence block only.
  Step a, no format risk: still one line, but the locator field names every cell, row or page behind the answer's numbers ("sheet S, cells H23, T23, H29, T29"), the claim text is cut to pay for it, and the locator cap of 80 goes up.
  Step b: one line per distinct source that backs an answer number (two or three lines), on the 507 rows where the run cited a second source.
- What must be true for it to win: the judge gives 0.5 for a reference that names one of several needed locators, and 1 when all are named.
- Cheapest test: there is no offline test; the 9 Train references are too few.
  Python only, about half a day for step a (the locators exist in the trace), then one upload.
  Because the answers are byte-identical, the board difference is the evidence effect alone.
- Size: the evidence block may grow by about 26 KB as it is; cutting each claim to 40 characters frees about 30 KB more (ESTIMATE from the 108-byte median line).
- Expected gain: ESTIMATE +0.01 to +0.04 for step a and b together; 0 if e is already near 1.
- Risk: step b may be rejected by the scorer (check 1 below); step a cannot be.

### 2. Delete what the facts do not support (the Python half of G1, no model)

- What it changes: a sentence of the answer is deleted when it holds a number that is in no fact line and is not an arithmetic result Python computed; a lead "Yes" or "No" that disagrees with the computed verdict is replaced by the verdict.
  Deletion only, no rewriting, so it does not wait for the second Mac.
- What must be true: the judge applies the cap of 1.3 (half credit at most) often enough; and the deleted sentences do not carry label elements.
- Cheapest test: Mac CPU, minutes.
  First the count: rows with an unsupported number, rows whose lead disagrees.
  Then the label score of the edited file: 0 elements may be lost.
  Then one upload, the only thing changed against the board file.
- Expected gain: ESTIMATE +0.005 to +0.02; I have no count yet, so this is the least grounded number in this file.

### 3. Units and scope on elements the matcher calls OK (a count first)

- Why: the rules say a matching number with the wrong unit or geographical scope is incorrect; our matcher accepts the number.
  This is a candidate for part of the 0.29.
- What it changes: after the count, a Python check that every number the answer takes from a fact line keeps the unit and the entity name of that fact line.
- Cheapest test: Mac CPU, minutes: for the 1,144 OK elements, count those whose number stands in the answer without the unit token that follows it in the fact line.
- Expected gain: unknown until the count; ESTIMATE +0.00 to +0.01.

### 4. Use the spare uploads as paired readings (changes the upload rule)

- What it changes: the rule "upload only with a label lead of +0.05" (calibration note, 2026-11-18).
  That rule would have blocked full600_box, which gained +0.036 on the board for a label lead of +0.024 over m10_final.
- New rule: one upload a day while the model work waits, each differing from a scored file in one factor: evidence only (idea 1a), evidence lines (1b), deletions (2), the appended fact line (`scratch/box_af120_final.md`, already built).
- What must be true: the same file scores the same twice, so a paired difference is exact.
  Not checked for this board; the first spare slot can re-upload full600_box to learn the judge's noise.
- Expected gain: none by itself; it turns four ESTIMATE ranges above into numbers in four days.

### 5. From the queue, my order

- G2 (line and page joins, 20 elements): do it; same kind and size as today's fixes, about +0.002.
- G1's model half and G4: wait for the second Mac, as planned.
- G3 (sentence embedder, 18 elements): below ideas 1-3; it needs a rules answer and adds a model for about +0.002.
- G5: see check 4.

## 3. Checks: things that are wrong or missing

1. **"More than one evidence line fails the scorer" was never separated from file size.**
   The header of tools/finalize_sub.py lists the failed files as having 3-6 evidence lines, markup, and so on; its own `--max-bytes` comment says every failed file was 276 KB or more and every passing one 230-247 KB.
   The sample file shows the evidence as a bullet list.
   Missing check: was any file with two evidence lines and under 256 KiB ever rejected? If none exists, step 1b is the test.
2. **The label-to-board fit is used as a forecast and it has now missed by 2 sd** (0.552 predicted, 0.5866 scored).
   Its slope (0.775) and its intercept say the judge removes a share of the credit that grows with the score; the fit should be redone with the new point and the new matcher, and read as "what the labels cannot see", not as a gate.
3. **HANDOFF.md contradicts itself.**
   The header says "state on 2026-11-17 08:55".
   The Board section says full600_box scored 0.5866 on 2026-11-22; the table below says "not uploaded"; Next steps 1 and 2 ask Alex to upload it.
4. **The second selected file.**
   The final rank takes the better full-Test score of two selected files, and the public board is a hidden subset.
   The plan selects m10_final + full600_box, the same pipeline one week apart.
   If idea 1 scores, the second pick should be the file that differs most in kind (evidence-rich), not the second-best public number.
5. **Not checked by me:** whether the trace's locators are fine enough for step 1a on every row (the board file's own locators range from "page 24" to "IfcSpace 119"); the two-digit number count in 1.1 treats "24" in "page 24" as a number on both sides.
