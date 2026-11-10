# A fresh labelled Test sample: where v33 loses (2026-11-09)

The 35 labelled Test rows in `dev/test_expected.jsonl` were fixed one by one until they scored 0.900, so they stopped finding new faults.
This is a second sample, drawn fresh: 40 Test rows not labelled before, 17 buildings_energy, 13 urban_greenery and 10 transport (pandas `sample`, `random_state=11`).
Each expected answer was computed in Python from the cited source files, or read from the source image for the Tombstone map; no second model touched Test material.
The labels are in `dev/test_expected_2.jsonl` (39 rows; bc6e84f3 is left out because the question does not say which nation's workbook it means).
They are a separate file so the regression gate's 0.900 threshold on the old 35 keeps its meaning.

## Result

Scored with `run_answers.found` (every expected element must appear in the answer text) on `submissions/v33.md`:

| sample | element score | rows fully right |
|---|---|---|
| old 35 (worked on until 0.900) | 0.943 | 32 of 35 |
| new 39 (fresh) | 0.746 | 23 of 39 |

`found` is loose (a "No" anywhere in the answer counts), so the fresh number is an upper bound.
The 0.20 gap between the two samples is the size of the over-fit to the old 35.

## Every candidate on the fresh 39

| file | public board | fresh 39 (element score) | rows fully right |
|---|---|---|---|
| v11 | 0.3691 | 0.427 | 11 |
| v28 | 0.4719 | 0.615 | 18 |
| v30, v31, v32 | not uploaded | 0.628 | 19 |
| v33 | not uploaded | 0.746 | 23 |

The two uploaded files keep their board order here, so the fresh sample ranks the way the board does (two points only).

By hand, the 40 rows split as follows:

| class | rows | what it means |
|---|---|---|
| right | 19 | |
| partly right | 5 | main fact right, a contradictory or off-topic sentence, or a wrong ID |
| facts missing | 10 | the fact that answers the question never reached the writer |
| facts wrong | 1 | the plan computed the wrong quantity |
| written wrong | 5 | the fact lines held the answer; the writer reversed or garbled it |

So of the 16 wrong rows, 11 are missing or wrong facts and 5 are writing.
A writer LoRA could at most address the 5 (and the 5 partly right); the facts side is twice as large.

## The facts-missing rows, grouped by cause

- Text retrieval misses the answering sentence (2): a7e846be (Burgos fieldwork January-June 2022), 29606bcf (870,000 tweets, 45,000 crash reports, 30,000 crashes).
  Corrected 2026-11-09 evening, measured on v34: the pypdf column-merge cause was wrong. pypdf, `pdftotext` and `pdftotext -layout` all hold the sentences ('45,000' once, '870,000' twice, 'June 2022' twice).
  The loss is in `textfacts.sentence_facts`: a7e846be's answering sentences ('Conducted between January and June 2022', 'between 1 January 2022 and 30 June 2022') share no word with the question; 29606bcf's '45,000 were reports of crashes on Twitter' shares only 'report' ('crashes' cuts to 'crashe', not 'crash').
  Tried and reverted: singular before the 6-letter cut in `common.words` changed the sentence facts of 32 of 600 Test rows, gained none of the labelled rows and lost d05d2011's answering sentence (3 of 3 expected values in the facts before, 0 after); 29606bcf still missed it.
  Not built: a date-range fact for 'what period / when was it conducted' questions (2 of 600 Test questions ask it: a one-row trigger).
- Moved to written wrong: d05d2011. Its v34 facts hold the answer (F4: 'the pragmatic scenario, also identified Samburu, Mandera, and West Pokot counties ...'); the writer refused, and the refusal redraft (shown F1, the fact with most shared words) refused again.
  In v34, 30 rows took the refusal redraft and 18 still refuse after it (some correctly, e.g. 29bf25fc's trap question).
- Metadata notes not used as facts (2): 1e95c9f4 (UCI note "clients created after 2011 are recorded as zero"), d28c224c (windspeed x 67 = 9.00 never computed; no unit is documented).
- Cross-file checks not done (2): d9a580f4 (coverage table says LaSalle and Saint-Laurent are included; their codes 13 and 27 are not in current.csv), 121f2e2d (2,389 stop rows across two archives are 2,265 distinct stop_id).
- Calendar arithmetic (1): 54bf8891 (2012 is a leap year: 366 x 96 = 35,136, not duplicates).
- Optimisation not implemented (1): 1253846b (best pair of study areas under a 23,000 budget: North quay + Inspection corridor, 17,538.88).
- OCR of a handwritten legend (1): 96b19d08 (Tombstone sheet 1: 55 hydrants; City Water Works pipe "for family use only").

## The written-wrong rows

- 0193ab0c: numerator and denominator swapped (fact `('Am Zwirngraben', 7, 16, 43.75)`, answer "out of a total of 7").
- 7357a6a2: verdict "No" with the counts that make it Yes (the teammate's trim-aware verdict, merged in 5afe774, postdates v33; check v34).
- 1f776d8e, aa6b4cf0: "No ... Yes" contradictions (Fable's L6).
- 3347be93: one of two counts dropped and the other mislabelled.

## Per-row labels

| ID | expected | v33 | class |
|---|---|---|---|
| 2fa84d08 | 2014/2015, 2015/2016, 2016/2017, 2017/2018 (loss 7.70/10.71/7.58/7.12%) | labels right; 2014/15 loss printed 7.58 (is 7.70) | right (one wrong number: written) |
| f6c07c4f | 2008/2009, 1,897,005 kVA | right | right |
| 34e9567c | 15/16, 125,304 | right | right |
| 9c31aaef | 2007/2008, 11,163.19 GWh | right (evidence line is the catalogue, not the sheet) | right (evidence weak) |
| 1f683eb8 | all-row 215.53; equal-weight 215.51 | right | right |
| 1724856f | -93.28%; No, many parameters differ | right | right |
| 1e95c9f4 | No: metadata says clients created after 2011 are recorded as zero; first positive 2013-01-01 00:15:00 | affirms "no demand"; "in 2013" | facts missing (publisher note not surfaced) |
| 54bf8891 | 35,136; No: 2012 is a leap year, 366 x 96 = 35,136 | count right; suggests duplicates | facts missing (leap-year check) |
| b6131c7d | 13.40 m (13,400 mm) | right | right |
| 79c5834d | do not touch; 0.12 m; No | right | right |
| ab52bffb | 4 distinct (5 Building objects, one on both pages; numberReturned 3+6 vs features 2+3) | 4, with a stray "No." lead, no explanation of the counters | partly (written: lead; facts: counter explanation missing) |
| bc6e84f3 | Scotland: All dwellings 1,684,346 = All houses 1,242,210 + All flats 356,928 + Unknown 85,208 (E&W: 18,942,019 = 16,492,207 + 2,449,812); the question does not name the nation | calls 1,242,210 (All houses) the total, then names 1,684,346 as All dwellings | facts wrong (plan summed the All Houses column as "the total") |
| 1d6a4082 | 8,704.6 kWh; 2.32 (15,295.8 vs 6,591.3) | right | right |
| 30da4003 | 1ZCBVGT8J9B2 244.70 m, 9P9Q7A1KN78Z 321.98 m, F4MYKX9KMHRT 360.38 m | right | right |
| 96b19d08 | Huachuca Water Co's works: reservoir 26 miles from and 1800 ft above Allen Street, water in 7" pipes to town limits, 55 hydrants; No: City Water Works Co's pipe is "for family use only" | "map does not provide information" | facts missing (OCR of the handwritten legend unreadable: "ywrsiles", "LTpes") |
| e386822f | 24,049,593 records / 1 km2 = 24.05 per m2; No (a nominal spec is not disproved by one tile's record count) | right | right |
| 1253846b | North quay study + Inspection corridor; 17,538.88 units; 333,938 pixels = 20,871.13 m2 (DSM-DTM >= 6 m, centre rule) | "data does not give" | facts missing (no pair-under-budget search for raster zones) |
| 6705ba92 | class 2 9,270,522; class 9 5,169,935; 38.55% | right | right |
| 00805c1a | Tilia 438 of 1,233 = 35.52% | right | right |
| a964c39a | No overlap; gap 1.97 m (centres 6.72 m, radii 1.75 + 3.00) | right | right |
| 0193ab0c | Am Zwirngraben 7 / 16 = 43.75% | "43.75% ... out of a total of 7 records" (numerator/denominator swapped) | written wrong (fact line had 7, 16, 43.75) |
| 2bbd6309 | 6,060 nonblank; 37.33% of 16,235 | right | right |
| 7357a6a2 | Yes: 10,143 trim-blank Site_name, 0 JSON nulls | "No, cannot find", then the right counts | written wrong (verdict; the teammate's trim-aware verdict merged in 5afe774 is after v33) |
| 1f776d8e | Act_height 15.0, Height 4, Age 0; No: Age 0 is an undocumented code, not a planting date | "No ... Yes, Age=0 does establish" | written wrong (contradictory lead, Fable's L6) |
| 3347be93 | register only 10,234; inventory BK_ only 6,321 (70,908 shared); No: string mismatches between snapshots, not planting or felling | "Only 10,234 keys occur only in the inventory BK_ group and only in the register"; 6,321 missing | written wrong (both counts were in the fact line) |
| 52e3a554 | No: the 3D parts view is a bounded model subset, not a verified present-day measurement | No, but the reason talks about height extents | partly (verdict right, reason off-topic) |
| af51e25c | No: geometrie_gdo null in all 81,142 records, but every record has a Point geometry | right | right |
| d9a580f4 | No: LaSalle (13) and Saint-Laurent (27) are not among the 13 ARROND codes in current.csv | "Yes, present" | facts missing (coverage table never checked against the CSV's codes) |
| aa6b4cf0 | 20261231; No: services have weekday flags and date windows (24 calendar rows, e.g. T2 Saturdays only 30 Oct - 5 Nov) | "No ... This means every route runs on every date" | written wrong (contradictory, L6) |
| 01f0de00 | No bikes (bikes_allowed 2 prohibits); wheelchair_accessible 1 = accommodation | both right, then "the bicycle flag ... is not provided" | partly (contradictory tail sentence) |
| 3f802599 | Do not label it inaccessible: a blank child inherits its parent; parent vic:rail:BBN (Blackburn Railway Station) has wheelchair_boarding 1 | value right, but names the lift's own ID as the parent (lookup matched every "Lift 1") | partly (facts wrong: name lookup across stations) |
| a7e846be | No: published 2025; fieldwork January to June 2022 | "not 2025 ... fieldwork was carried out in 2025" | facts missing (the methods sentence was not retrieved) |
| d05d2011 | Samburu, Mandera and West Pokot (8 counties over 2 h for vehicle only; 11 for the pragmatic scenario 7) | "the report does not specify" | facts missing (the results sentence was not retrieved) |
| a5cef3fb | south; tile S33E030 (window bottom -30.0, boundary extends below) | right | right |
| 11a6a660 | Yes 3 / No 54 (accra survey block, as read in e8efc06; not re-read today) | right | right |
| fbb9044e | 04:45 and 23:25 (route N57, Tuesday 3 Nov 2026) | right | right |
| 1f2196ba | 71% of RTC deaths were pedestrians in Nairobi, 2012-2018, not Kenya | No, but no corrected headline with place and period | partly (written) |
| 29606bcf | 45,000 of 870,000 = 5.17%; 1.5 reports per crash (30,000 unique) | "does not provide" | facts missing (pypdf column merge) |
| 121f2e2d | 2,265 distinct stop_id of 2,389 rows; No, records are not physical stops | "2,389 represents different stop IDs" | facts missing (no cross-archive distinct count) |
| d28c224c | 0.1343 x 67 = 9.00; No, no unit is documented | "value before division is 0.1343" | facts missing (the multiplication was not computed) |

## Patterns checked on all 600 v34/v35 answers (2026-11-09 evening)

Each was counted over all 600 rows before building anything, so a fix needs several rows (no one-row triggers).

| pattern | rows | action |
|---|---|---|
| bare 'Yes. '/'No. ' lead on a question with no yes/no part | 28 (20 dropped) | built: `verdict.drop_stray_lead`, v35 |
| refusal redraft still refuses with the answer in the facts | 2 of the 18 still-refusing (d05d2011 F4; 4a234914: 33 of 194 = 17.01% never divided); the other 16 are correct refusals or the facts lack it | not built |
| share/percentage asked, no % in the answer | 18 of 85; an 'N of M' pair to divide in only 2 (48fc0042 in the answer, c68a97aa in the question) | not built: each of the other 16 lacks a different computation |
| a later sentence opens with the opposite verdict word | 2 (1f776d8e, 76114296 'No. Yes, you can quote ...') | not built |
| 'what period / when was it conducted' | 2 of 600 questions | not built |

What is left on the fresh sample is row-specific (cross-file checks, metadata notes, a leap-year count, a budget search, a handwritten legend).
