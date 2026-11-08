# Test batches of 10: what each miss is

Kinds: PY = Python bug (fixed in general code), MISSING = capability not built, PROMPT = model has the right facts and writes wrong.

## Batch 1 (Test 1-10), 2026-11-07

| ID | Kind | What | Status |
|---|---|---|---|
| 0281d61c | PY | Years down the rows: Python named a "winner" between customers and kWh; false rewrite "Largest change in Year:" | fixed 554dea8 |
| 01711f46 | PROMPT | 3B copied the PO12 few-shot's days sentence onto a raster answer | fixed 554dea8 (prune drops ungrounded sentences) |
| d808f079 | PY | Gap in kWh when the question asks GWh | fixed 554dea8 |
| 0193ab0c | MISSING | Street groups with >= 10 records and a Tilia share filter (group then filter) | open |
| 01f0de00 | MISSING | GTFS trip attributes (bikes_allowed, wheelchair) for a "selected replacement trip" | open |
| 01258147 | MISSING | IFC corridor footprint area | open |
| 0044bdd2 | MISSING | PDF figures (repair costs before/after) | open |

## Batch 2 (Test 11-20), 2026-11-07

| ID | Kind | What | Status |
|---|---|---|---|
| 0296d851 | PY | Guide said cannot_determine on a yes/no question, no verdict line, 3B wrote "Yes ... remove them" | fix: cannot_determine -> No (18/18 labelled yes/no rows are No) |
| 02b49f14 | PY | Raster fact had no zone coverage; a 1-of-2 record "share" (50%) was taken as coverage | fix: coverage % of zone; drop 1-of-<=10 shares |
| 06ac27b3 | PY | "a full 2008 column" had no op; 3B called the November cell "505,355 populated months" | fix: FULL_Q -> count_blank on that column |
| 045f80fd | PROMPT | Guide check said cannot_determine though the passage says "Do not infer a semantic label"; 3B said it could be labelled tree canopy | covered by cannot_determine -> No; recheck |
| 05464cf6 | PROMPT | "made and confirmed in the frozen files": PO12 few-shot bleed again | open |
| 033363ff | MISSING | Flatten nested addresses x ext_ids and join: row count | open |
| 046cefe8 | MISSING | Catalogue description text (consumption test thresholds) not read | open |
| 0658934a | MISSING | CityGML roof surfaces (orientation, tilt); Python read a GTFS stop table instead | open |

Correction to batch 2: "cannot_determine -> No" was fitted on 18 premise questions; 06ac27b3 and 08632a10 are data checks
(expected Yes). It now applies only when no column profile computed the check.

## Batch 3 (Test 21-30), 2026-11-07

| ID | Kind | What | Status |
|---|---|---|---|
| 06ac27b3 | PY | "full 2008 column": Totals row counted as a month (13 of 13) | fix: column_profile, total row = sum of the others (any language); verdict from the named column |
| 08632a10 | PY | "2010 total by adding the months ... agree with the Totals row": no op summed the months; verdict No contradicted Yes | fix: column_profile (sum vs total row), verdict from it |
| 0946babd | PY | "highest monthly entry 2009 vs 2010": no op gave a column's max with its row label; no facts | fix: column_profile extremes; verdict "same" from labels |
| 094b1a00 | PY | X1 = 0.98, X7 = 0.10: float columns never offered as filters | fix: float value next to its column name becomes a predicate |
| 0af88b7d | PY | "mean after keeping strictly positive values, number removed": no > 0 filter; answer said none removed (30 are) | fix: POSITIVE_Q -> mean > 0 and count <= 0 |
| 0b24a2ac | PY | Guide "yes" with an unrelated reason settled "does this show no crown models" | fix: a yes whose reason shares no content word with the question -> cannot_determine |
| 06ac27b3 | PROMPT | Adds a guess about why the dates differ though the question says not to | open |
| 076e61fe | ? | No facts at all (Garissa vs Wajir ownership and access) | trace next |
| 09b82bdd | MISSING | LAZ header x/y extrema rectangle and density | open |
| 0a6abad0 | MISSING | Which join keys between two files | open |

## Batch P1 + P2 (first 20 PDF/HTML-only Test questions), 2026-11-07, after textfacts.py

P1 by my reading: about 1 usable before, 6-7 after. P2: about 3 of 10.

| ID | Kind | What | Status |
|---|---|---|---|
| 241eb132 | PY | "Could you express..." read as yes/no -> "No." lead | fixed: any "can/could/would you <verb>" is a request, except confirm/verify and ability phrasings ("from these files", "alone") |
| 076e61fe | PY | Garissa named lower though 14.5 > 10.7 | fixed: header ending "Total" labels the last cell; Python names lower/higher |
| 0f0bc4fc | PY | 86 unaccounted needs N vs row sum | fixed: caption N - row sum, shares of both |
| 36603af3 | PY | 270.4 vs 87.4 minutes quoted, model may not subtract | fixed: compared_figures (same clause, same unit, thresholds skipped) |
| 25902f49 | PY | Coord_X definition not retrieved | fixed: quoted identifiers score like numbers |
| 0f0bc4fc | PROMPT | Says denominator 1914, Python gave 1,828 shares | open |
| 23c0498d | PROMPT | "2024" without "September" | open |
| 0d64fd67, 350ff8f9 | PROMPT | Two-part yes/no: second sentence contradicts the lead | open |
| 11a6a660 | MISSING | Yes/No count table (physical health improved) | open |
| 18a9e136, 54cc3f4c | MISSING | Distance-band table; checklist requirement counts | open |
| 39bbd4e0 | MISSING | 68.91 not among the facts | open |
| 44e888ea | MISSING | Two years' figures from two sentences -> percentage changes | open |
| 470ed480 | MISSING | Upper end of a printed range [a-b] (ranges dropped now) | open |
| 3d73a427 | MISSING | Outside-two-hours national figures | open |

Regression 26 side effects, fixed before commit: note (.txt) quotes made Train 0b7af6de drop +31.02 GWh
(sentences now from PDF/HTML only); metadata leaves on 19c14448 (count file only for count questions, leaves need 2 shared words).

## Batches L1 (LAZ), I1/I2 (IFC), G1 (GTFS), 2026-11-07

L1 by my reading: 4-5 of 10 after lazfacts.py. I2: 2 of 10 before the verdict fix. G1: 6 of 10 computed by Python.

| ID | Kind | What | Status |
|---|---|---|---|
| 01258147 | PY | Charge 766.09 and "budget covers it" computed, but the guide's cannot_determine made the lead "No." | fixed: a computed check carries a verdict and overrides the guide (verdict line) |
| 104a966e | PY | Same: bbox 351.78% above the footprint, lead "No." | fixed: overstate verdict from bbox > footprint |
| 79c5834d | PY | Touch verdict computed from the planar gap | fixed (same mechanism) |
| 17c8a8c6 | PY | 3B wrote 105 distinct flat labels; "105_Number" grounded it in _prune | fixed: numbers inside identifiers ("105_Number") do not ground |
| 17c8a8c6 | PROMPT | After the fix the 3B drops the 80 figure instead of writing it | open |
| 0070918e | PY | My 5-tuple change broke route_facts' 4-tuple unpack (exception swallowed) | fixed |
| 524c7138 | MISSING | One named stop + route: airport-bound N57 departures in a window | fixed: departures where the trip goes on; "-bound" word filters later stops |
| b97306eb | PY | No platform in the question; Context gives "entrance X to platform 1, stop Y" | fixed: the Context's one entrance -> platform pair; 330 + 30 s, latest start 08:51:30 |
| 5affc88c | PY | "La Trobe St" matched entrances at 3 stations; route-existence verdict | fixed: named entrances limited to the target's station; "No route" carries No |
| f0432119 | PY | Out/back lines mislabelled; model contradicted itself | fixed: one line with both minima (36 s / 36 s) and a same/differ verdict |
| 190c08e7 | PROMPT | Heated True 285 / False 0 in the facts; model said it cannot tell | open |
| 4b82882b | MISSING | Filtered area sum (flat label 1 AND category) over the IFC table | open |
| 67693a5a | MISSING | IfcProject phase label | open |
| 6e23617a | MISSING | Workbook requirement names vs model property names | open |
| 6bf68aff | MISSING | GTFS delay scenario | open |

## Batch T1 (first 10 Berlin tree-register questions, 2 layers x 3 formats), 2026-11-07

By my reading: 1 of 10 before layerfacts.py, 6 of 10 after.

| ID | Kind | What | Status |
|---|---|---|---|
| 0df244bf | MISSING | Per-layer share: planner read the park layer only | fixed: layerfacts per-layer + pooled share, "equally" verdict (31.50% vs 44.05%) |
| 2e6b0310 | MISSING | Distinct labels across both layers (71 was park only) | fixed: art_bot 94, gattung 36 |
| 2d756935 | MISSING | Points within 20 m of a named tree, both layers | fixed: 8 |
| 1ae0ebbd | MISSING | Overlap of two crown circles | fixed: 189.39 m2 (lens area) |
| 4283d79d | MISSING | Separation of two timestamps with offsets | fixed: question timestamps in UTC, 0.046 s |
| 00805c1a | MISSING | "Latin genus" -> gattung (not gattung_deutsch), both layers combined | open: needs an English-German column link; no glossary added (schema-specific) |
| 0193ab0c | MISSING | Streets with >= 10 records and Tilia share <= 50%: highest share with ties | open: group share with a group-size filter |
| 3f951fa1 | MISSING | "owner label" -> eigentuemer value counts; 3B invented "Stadt"/"Bundesland" | open |
| 41f0526b | PROMPT | Calls 55 at Spandauer Strasse a whole-street total; the extract is a window | open |
| 38845aa6 | OK | Licence name and link from the guide | - |

## Batches R1, R2 (raster, 20 of 66 GeoTIFF Test questions), 2026-11-07
Readings are mine; no labels.
R1 start: about 1 of 10 right. R1 after the fixes: 7 of 10. R2: 5 of 10, then 9 of 10 on the recheck.

| ID | class | miss | fix |
|---|---|---|---|
| 0c8afc53 | PY | the 3B converted 40.73 ha to 0.41 km² itself; the pruner dropped both drafts as invented | the named class in both units (raster.py) |
| 1f1d2109, 4400acff, 14703786 | PY | "the 2021 map" dropped: 2021 only appears inside cape_town_2021.tif | years after `_` in file names are grounded (_numbers_ok) |
| all no-value answers | PROMPT | "The FACTS show ..." despite the rule | "the FACTS" -> "the records" |
| 3c58d4ae | MISSING | the pair's costs never added up against the 23,000 budget | budgetfacts.py: named records' costs vs a stated budget, verdict when asked whether it fits |
| 4400acff | PY | "say whether this proves which city is greener" was not a yes/no question | PROOF_Q joins the sufficiency rule -> No |
| 4c7b0f6d | PY | "No. Yes, ...": a guide yes demoted for no shared word became cannot_determine, then the 18-of-18 rule made it No | the demotion leaves no verdict; 0b24a2ac keeps its No through SUFFICIENCY_Q (checked) |
| 170daeee, 4c7b0f6d | PY | change written as "+12,362.57 km²" (a ha value) | the edition change line in both units |
| 8d950ba0 | PY | "class-2" not read as class 2; no elevations; feet only | `[\s-]` in the class regex, per-class z range in lazfacts, metres beside US survey feet |
| 917d20c9 | MISSING | first-or-last returns, each record once | single-return count; first + last − single |
| 69df102e | MISSING / PROMPT | the colleague's withheld + noise sum not checked; the right line was ninth | the naive sum and its double count in the exclusion line, moved first; numbers now right, the explanation still garbled |
| 1253846b | MISSING | best pair under the budget maximising the union of DSM−DTM ≥ 6 m pixels | not built: 2 of 600 Test rows use this context |
| 14703786 | MISSING | 449 km² is 4,492,815 cells (2021 tree inside the City) x 100 m²; we answer for the whole raster | not built: 1 of 600 |
| 9215659b | PROMPT | the 3B invented "100 or so buildings" | open |

## Batch R3 (raster), 2026-11-07
5 of 10 by my reading, 7 of 10 after the fixes.

| ID | class | miss | fix |
|---|---|---|---|
| b0c7ef9d | MISSING | ground area of one 25 cm pixel | pixel size and area line (PIXEL_Q) |
| 97eb78f5 | MISSING / PROMPT | naive sum, union, double count over two zones; Analysis.md defines the >= 6 m layer as DSM−DTM | union line; DIFF_Q also reads cited .md/.txt notes; the 3B still calls the union "the naive sum" |
| a5cef3fb | PY / MISSING | "Is the gap to the south or the west?" got a "No." lead; no tile | CHOICE_Q: no lead; _gap: the uncovered part, its side, the grid tile (S33E030); the 3B adds a contradicting sentence |
| a672a8a9 | PROMPT | "No. 'Measured canopy area' is an okay label" | open |
| b5196d31 | MISSING | acquisition window from the project metadata | open |

## Batch R4 (raster), 2026-11-07
5 of 10 by my reading, 8 of 10 after the fixes.

| ID | class | miss | fix |
|---|---|---|---|
| ce6bdea1 | PY | "at least 30 US survey feet" not read as a threshold | THRESH takes "US survey" before the unit: 974 of 12,985 cells |
| c55d7801 | MISSING / PROMPT | "which of the six study areas" names none; then the 3B copied the first zone line | every polygon when ALL_ZONES_Q; a ranking line that leads with the winner and replaces the zone lines: Inspection corridor 29.02% |
| d63c8f87 | PY | "the same northern extract": Cape Town's edition change led | a raster whose file-name word the question uses is the only one read: 11.70% |
| c402917d | MISSING / PY | "how green", "counting farms"; "Cape Town" did not find "City of Cape Town" | vegetation total with and without cropland; city/municipality words are generic: 76.37% / 58.46% (2021) |
| 4400acff | PY (mine) | "greener" fired the green total and the 3B used it as the tree share | `\bgreen\b` |
| c7c8644a | PROMPT | the header date taken as the flight date; temporal_coverage 2019-06-07 to 2019-09-21 is in the facts | open |

## Batch R5 (raster), 2026-11-07
4 of 10 by my reading. Facts fixed for 5 of 6 misses; the 3B then mis-wrote 4 of them, which is what the writer check below is for.

| ID | class | miss | fix |
|---|---|---|---|
| e356b57c | PY / PROMPT | the question's own six-class set got the generic vegetation total; then the 2021 total written under 2020 | named_classes sums the classes named (non-X names nothing); writer check (year binding) |
| e634b339 | MISSING / PROMPT | Tree cover -> Built-up cell transition | transition line, 237,025 cells, 16.88 km²; the 3B still wrote an older 70.43 km² |
| e9b4268e | MISSING / PROMPT | share with water excluded; then the two shares swapped | excluding-water segment (13.19% vs 13.08%); writer check (excluding/including binding) |
| e7c1c500 | MISSING / PROMPT | header z in metres; "could be described as the tallest building" after No | z in metres beside feet; writer check (affirming sentence after No) |
| ee3dff0a | MISSING | LAZ records inside a named polygon | zone_facts: 3,050,313 records, 37.77% class 2 (right) |
| e49b1535 | verdict | "Can we take built-up as roof area?" answered Yes | open: widening the No rule to "take X as Y" would also hit 4c7b0f6d, a Yes |

## Writer check (bound_numbers in agent.py), 2026-11-07, not yet regressed
After the draft: a No lead drops an affirming sentence; a number beside a year must share a fact segment with that year (a file's _2020 counts);
a number in an excluding/including clause must come from a segment that does or does not exclude. On the first draft a caught sentence
triggers one rewrite request naming it; the second draft is pruned. Offline on about 60 recorded answers (R1-R5, N1, S3, T4 traces):
it caught e356b57c, e9b4268e, e7c1c500, a672a8a9 and nothing else.

## 2026-11-08: groups read whole against v10/v11 (no labels; my reading)

- **Capital Bikeshare day.csv/hour.csv, 24 rows.** v10: about 17 of 22 wrong or refusals (planner looked up `casual = 29` for 29 February 2012; "annual totals" were single days 985 and 2,294; "730 hourly records" for the catalogue's 17,389).
  Missing capability: date-by-hour coverage. Fix: `src/panelfacts.py` (coverage and absent hour labels, named dates, year codes, totals per year and month, daily-vs-hourly reconciliation, column identities, extremes, flag means, rates). v11: most right; writer faults left: a refusal sentence before correct facts (77a19e2e), "absent hour 24" for the fact's 4 (0e000229).
- **RNB Records.json / BuildingDetails.json, 32 rows.** v11: about 3 right. Missing capability: nested JSON records with geometry and link lists. Fix: `src/recordfacts.py`. v12: about 25 of 32 right; writer faults left: 108e75f2 (same building said different), 2ce7e6d7 (1 parcel link for 14), 8037ac50 (0 for 19 with no address), bfdf71bf (self-contradicting verdict), be1abd2b (a gap in m²).
- **GTFS routes.txt feed, 32 rows.** v11: about 12 right. Missing capability: service days with calendar_dates exceptions, the Context's labelled trips, times past 24:00 and UTC, location_type breakdown, parent records. Fix: `src/gtfsservice.py` (fires on 16 rows). Pathway questions stay with `gtfsroute`.
- **Refusals in v11: 122.** By question: 47 direct questions answered only with a refusal, 36 direct with a refusal plus numbers, 39 premise questions ("can we ... from these files alone") where a No is expected. Spread over many groups; no single group above 10.

## 2026-11-08 (morning): table and structured-file groups read whole

| Group | Rows | Before (my reading) | Module | After |
|---|---|---|---|---|
| Urban Building Energy Stock CSV + ReadMe | 24 | about 2 right | simtable | about 19 right (v14) |
| ENB2012 workbook + CSV | 24 | about 4 | featuretable | most right (v15) |
| eThekwini electricity + FBE workbooks | 24 | about 5 | periodseries | most right (v15) |
| EightClients load panel | 24 | about 2 | loadseries | most right (v15) |
| DCC/DLR inventories + Analysis.md | 36 | about half | inventoryfacts | facts right on about 32 (v16) |
| 3DBAG CityJSON pages | 11 | none | cityjsonfacts | facts right (volumes match published) |
| NEED consumption workbooks | 12 | about 1 | needfacts | facts right |
| STATS19 collision/vehicle/casualty | 26 | about 2 | stats19facts | facts right on about 22 |

Writer faults left over correct facts (all groups): a forced "No." before a computed yes, the wrong fact line (3rd-ranked row, whole-file count), swapped numbers (370/8), premise questions answered "Yes", unit leaks from the few-shots ("calendar days"). The forced No is split by question type in run 51.
