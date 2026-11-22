# Queue (every open idea; status updated as each one ends)

Rule (Alex 2026-11-20): nothing is dropped; measured nulls keep their number. Details of each measurement: HANDOFF.md item 0.
Loss classes on the board file (full600_box): OK 1,144 elements, PIPELINE 186, WRITER 135, DROPPED 38.

## Next (ranked)
- G0 (Fable review 2026-11-22c idea 1, ranked first) evidence share: the board file keeps 1 evidence line and 1 source on 600 of 600 rows (tools/finalize_sub.py keeps the first); the run had >= 2 lines on 579 rows; 6 of 8 Train references cite several locators, with no quoted claim; evidence is 0.2 x correctness per element in the rules. The 'one line' rule came from failed files that were all >= 276 KB (never separated from size). Built 2026-11-22 (scratch/evidence_multi.py): subs/box_ev2_final.md = subs/full600_box.md with answers byte-identical and a second evidence line (distinct source/locator from the run) on 572 rows; 248,032 bytes, ASCII, 0 malformed lines. Cost of the byte budget: the claim field is shortened on those rows to the answer numbers that source holds ('value 438') or 'consulted' (585 of 1,172 claims), so the file changes locator count AND claim text. ESTIMATE (Fable): +0.01 to +0.04 if the judge's evidence support is near 0.5 today; risks: a scorer that still rejects 2 lines (a failed upload costs a slot but settles the rule), or claims that read as empty. Not built yet: Fable's step a (one line whose locator names every cell behind the answer, no format risk).
- G1 Post-write Python check: every asked part present, the lead agrees with the computed verdict, else redraft. WAITS for the second Mac (Ollama there; Alex 2026-11-22).
- G2 PDF line and page joins in textfacts: 20 in-text PIPELINE elements sit across a unit break (a sentence split by a line or page end; the carry-over only covers page ends). Python, facts gate.
- G3 Sentence-embedder rerank for paraphrase misses: 18 distinctive elements sit in a kept sentence that shares under 2 words with the question. RULES CHECK FIRST (an extra model in the pipeline).
- G4 WRITER class (135 elements): the writer drops or rewrites facts it was given. Python-only route measured: scratch/append_fact.py +0.003 labels (not worth a slot alone); the rest needs G1.
- G5 Final selection and repo visibility: at the end, when in the top 100 (Alex 2026-11-22: "visibility can happen when we are in top 100 at end as can the selection").

## Done (2026-11-22, Fable review 2026-11-22b)
- SHIPPED fix 1 cell-table rows (+11 elements), fix 3 sentence anchors (+16), fix 7 key overlap (+2), fix 8 CRS parts + encoding / decimal comma (+6); matcher ASCII minus (board file 0.795 -> 0.797 labels).
- NULL fix 2 arithmetic chains (no text-source base value), fix 4 clock intervals (one row), fix 5 counted record (+1 in one row), fix 6 second OCR pass + fuzzy words (+1), wider sentence cap 8 (+4 for twice the text).
