# Our latest best submission

Only one file lives here: the current best candidate from `tanmay/main-facts`. It is replaced, not added to.

## m6_final.md (9 Nov 2026, not yet uploaded)

- **Base:** `submissions/v31.md`. Every row our fact code does not touch keeps v31's answer exactly.
- **Re-answered:** 120 rows whose facts changed. The writer was qwen2.5-3b-trim on vLLM, with the same pipeline as `main`.
  - 10 PDF cell-table rows (Kenya/PVGIS): `textfacts.cell_table_facts`.
  - 24 IFC rows: `ifctables` header, storeys, Z range, selections.
  - 32 Zürich tree rows: `zurichtrees`.
  - 32 Berlin tree rows: `berlintrees`.
  - 24 eThekwini workbook rows: `utilityseries`.
- **Hand-check against v31:** we read every changed answer against the facts and the source.

  | Group | Rows | Better | Worse |
  |---|---|---|---|
  | IFC + PDF tables | 34 | ~15 | ~2–4 |
  | Zürich | 32 | ~17 | 2 |
  | Berlin | 32 | ~12 | 2–4 |
  | eThekwini | 24 | ~13 | ~1 |

- **Regression (run_answers):** dev 1.000 / 0.750, synthetic 0.937, labelled Test 0.876 → 0.905.
- **File:** 233,148 bytes and 600 blocks, checked with `finalize_sub.py`.

**Known still wrong:** 748e2730 (gives the share inside one hour as the share outside), e825044e ("seven" storeys; it should say 5), c63a9596, deb66739 (compares 1997/1998 with 1998/1999 instead of 1996/1997). 63004a12 now puts Wajir first, but the order and figures after it are still wrong.
