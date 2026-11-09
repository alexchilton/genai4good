# Our latest best submission

Only one file lives here: the current best candidate from `tanmay/main-facts`. It is replaced, not added to.

## m7s_final.md (9 Nov 2026, not yet uploaded)

m6 (below) plus 11 bike-share rows whose facts or yes/no status changed after two fixes.
- **Changes:**
  - `panelfacts` checks now carry their own Yes/No: the cnt identity, all 24 hour labels, a dropped leap day, the instant join and weathersit 4. The guide's "cannot determine" no longer becomes "No" on those rows.
  - "1 of the 24 hour labels absent: hour label 4" replaces "absent hour labels: 4", which had been read as four labels missing.
  - `has_yes_no`: a question whose yes/no-shaped sentences each name their own answers gets no Yes/No lead. Over the 600 rows this changed only f35043c9 and ded0a7ba.
- **Which rows were swapped in:** the rows were picked by a fixed rule, not by reading the answers: a row's m7 answer replaced m6's only where its facts or yes/no status differ.
- **Result by hand:** 8 better (0e000229, 25f916dc, 30fe1345, 35422437, 3bd94b72, 634441d4, befcb93c, f35043c9), 1 worse (a34b2f74 now names hour 5), 2 neutral.
- **File:** 232,646 bytes.

### m6 (the base of m7s)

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
- **File:** 233,148 bytes (m6 itself; no longer kept here).

**Known still wrong:** 748e2730 (gives the share inside one hour as the share outside), e825044e ("seven" storeys; it should say 5), c63a9596, deb66739 (compares 1997/1998 with 1998/1999 instead of 1996/1997). 63004a12 now puts Wajir first, but the order and figures after it are still wrong.
