# Report-text retrieval and figure arithmetic (branch `alex/report-retrieval`, 2026-11-13)

Status: **the regression passes (2026-11-13 02:08, below); not merged.**
The branch also holds the two fixes of `docs/struct80_2026-11-13.md` (groups 2 and 3, commit 712ea67).
No Test submission has been built from it.

## Regression: main (3810dbf) against this branch (712ea67)

Both arms from frozen copies of `src`, `qwen2.5-3b-trim` Q4_K_M on Ollama, temperature 0, one after the other (`logs/regression_2026-11-13.log`, not in git).

| set | rows | main | branch | gate |
|---|---|---|---|---|
| Dev named | 12 | 1.000 | 1.000 | 1.000 |
| Dev no-file | 12 | 1.000 | 1.000 | 1.000 |
| synthetic | 29 | 0.983 | 0.983 | 0.983 |
| labelled Test, old 35 | 35 | 0.971 | 0.971 | 0.900 |
| labelled Test, fresh 39 | 39 | 0.759 | 0.784 | none |
| Train | 8 | | 1 answer reworded, same figure (41108499: 6.07 km) | |

No row went from right to wrong.
One row went from wrong to right (a7e846be), and 29606bcf now has one of its two figures (5.17%).
12 of the 127 answer texts changed.
Read one by one: aa6b4cf0 lost its restated claim ('This means every route ... runs on every date'); 7357a6a2 is shorter and right; 39bbd4e0 gained a false 'the report does not provide information about ...' before the right figure; d28c224c is wrong on both arms in different words; the others are rewordings.
`run_answers.found` is loose, so a contradiction inside an answer does not show in these scores.

## Why

`subs/m10_final.md` scored 0.5508 on the board (2026-11-12).
Graded by hand on the fresh 39 (`docs/m10_misses_2026-11-12.md`), about 70% of its loss is missing or wrong information.
Transport is the weakest domain (0.63), and inside it the report-text rows: 4 labelled rows score 0.375 against 0.79 for the 6 structured rows.
Report text is 36 transport rows in 7 cases; over all domains 118 Test rows have a PDF or HTML report in scope.

## Causes found in `textfacts.sentence_facts` (traced on a7e846be and 29606bcf)

| cause | measure over the Test report sources | change |
|---|---|---|
| a sentence cut by a page break is two half sentences | 96 page ends in the 6 larger PDFs do not end a sentence | the unfinished last sentence of a page is joined to the first of the next; locator `page 8 to page 9` |
| words were compared by their first 6 letters, so 'crash' never met 'crashes' | 67 of the 118 report rows have such a singular/plural pair | `_key`: singular, without a final 'e', then 6 letters |
| a PDF's running header or page number sits inside sentences | burgos.pdf: one header on 22 of 22 pages; kenya.pdf and accra.pdf: one footer on 20 or more | `_strip_running`: a first or last line repeated on at least half the pages, and a bare page number, are removed |
| a 'when / what period' question has no preference for a stated period | 13 of the 118 report rows match a loose date pattern | `WHEN_Q`, `PERIOD`, `DATE`: a sentence with a stated range enters the ranking for a date question |
| with plurals matching, generic sentences outrank the ones naming the question's places | found as a regression on 076e61fe | +3 per proper name of the question in the sentence |

## Arithmetic the 3B gets wrong

With the right sentence in the facts, the drafts for 45,000 of 870,000 read 30%, 50% and 3.5%, and for 125 of 255 read 47.62%, 46% and 29.10%.
Python now states the result as a fact line:

| form | where | example |
|---|---|---|
| part of a whole, both in the question | `question_arithmetic` | '125 of its 255 firms ... what percentage, and how many outside?' |
| two percentages in the question | `question_arithmetic` | '46% and 45.7%: how far apart in percentage points?' |
| share from one sentence's counts | `figure_arithmetic` | 'what percentage of the tweets were crash reports?' |
| ratio from one sentence's counts | `figure_arithmetic` | 'how many reports per distinct crash?' |
| a report share applied to a hypothetical count | `figure_arithmetic` | 'imagine 1,000 deaths ...; if the report's shares applied, how many?' |

A figure is used only when exactly one figure of the sentence is followed most closely by the noun; a tie gives no fact.
On the 600 Test rows the arithmetic adds a line on 5 rows, all in case 3c661371 (10005598, 29606bcf, 39ebdbbd, 4d72e11f, c68a97aa); all 5 pairings were read and are right.
It is narrow: the other report questions that ask for a computed figure need arithmetic on table rows.

## Reach

The text facts of 97 of the 272 Test rows that have any text fact change (first measure: 94 rows; 35 buildings_energy, 32 transport, 27 urban_greenery).
Only the 36 rows below were re-answered and read.

## Check: the 36 report-text transport rows

Cases 3c661371, 48c86e06, 7c94e265, 022ce3aa, 1cfaae85, 0230134a, bf457b93.
Old `textfacts.py` (main at 9f4ed68) against this branch, same model and runtime (`qwen2.5-3b-trim`, Q4_K_M on Ollama), temperature 0.

| | old | new |
|---|---|---|
| refusal-style answers | 9 | 6 |
| answers changed | | 22 |
| clearly better | | 7 (10005598, 29606bcf, 39ebdbbd, c68a97aa, a7e846be, 470ed480, 5c65005b) |
| likely better, source page not re-read | | 1 (4d72e11f: 25 of 77 = 32.47%) |
| clearly worse | | 1 (ac0f2f90) |
| possibly worse | | 1 (41fbafa1: 'Figure 11' for Figure 2) |

ac0f2f90: the second sampled draft corrected the slide; `pick_draft` kept a draft that repeats the question's false claim.
That is a selector fault and is open.
29606bcf states 5.17% and still leaves out the 1.50 reports per crash, though the fact line holds it.
d05d2011 is a refusal on both (m10 on vLLM named the counties): the answering sentence went from rank 4 to rank 7 in the ranking, not yet traced.

## Tests

`tests/test_textfacts.py`: 11 new tests on invented text (twins of the Test misses); 180 pass in the whole suite.
The first four were run against the old code and fail there.

## Open

- The 61 other changed rows have not been read.
- d05d2011's rank; the `pick_draft` fault on ac0f2f90.
- Next: label about 15 rows across STATS19 (24 rows), Capital Bikeshare (24) and the metropolitan GTFS snapshot (32), which hold 20 of the 41 transport cases and have about 8 labelled rows between them.
