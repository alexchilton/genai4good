# GenAI for Good Challenge: Cities Edition (Zindi technical assessment)

Competition: https://zindi.world/competitions/GenAI-for-Good-Challenge (closes 2026-12-13 04:59 UTC; 1 submission a day, 20 in total, 2 selected).
Team rule: at least 2 people (IEEE: at least 2, all 18+, no companies, a one-year commitment; GENIE.AI framework required; narrative proposal due 2026-12-13 11:59 PM ET on the IEEE funding portal). Code must be released under MIT/Apache at code review.

## Now

- **2026-11-26: team best 0.63469618** = `subs/t6_mcpm_r_final.md` (Tanmay, upload iqaWjcWh; MiniCPM5-2B code agent with refusal gate, commit dabf776, on main since PR #2 2026-11-27). Rank 106 of 301 in the kaggle-board scrape of 2026-12-11 05:33 UTC (102 of 288 on 2026-12-10; 97 of 284 on 2026-12-09; 96 of 282, Alex, 2026-12-08). No more uploads (Alex 2026-11-26, again 2026-12-08); open: the 2 final selections before 2026-12-14 04:29 UTC; next is the report. The lines below are older.
- **2026-11-23: best board score `subs/full600_box.md` 0.5866** (uploaded 2026-11-22; code e5be785, box vLLM bf16, batch-invariant). It was +0.035 above the label fit's prediction (0.552 +- 0.018). Previous best m10_final 0.5508. 10 of 22 uploads used.
- **2026-11-23: evidence probe `box_ev1loc` 0.582781, a NULL** against 0.5866 (-0.0038): the same answers with one evidence line listing every locator of its source and claims cut to 60 characters on 423 rows. Two things changed, so the loss is not attributed to one. `box_ev2` (two lines) also shortens claims and is held; a version that changes only the line count needs bytes (cap 256 KiB; the board file is 236,317). Details: `HANDOFF.md`, `docs/queue.md` G0.
- 2026-11-22: facts-only fixes shipped in `src/` after the board file (no model run yet): PDF cell-table rows (+11 label elements), sentence anchors (+16), key overlap (+2), CRS and encoding (+6), ASCII minus matcher. Measured nulls: arithmetic chains, clock intervals, counted record, second OCR pass (+1), PDF line/page joins (0 of the misses are split). Loss classes on the board file: OK 1,144, PIPELINE 186, WRITER 135, DROPPED 38 elements. Every arm with its number: `notebooks/01_one_question_end_to_end.ipynb` sections 10-11 and `docs/queue.md`.
- Label score vs board (`docs/label_board_calibration_2026-11-18.md`): board = 0.775 x label - 0.064, 7 uploads before the box run, residual sd 0.018; labels cannot rank files closer than about 0.03.
- 2026-11-17: candidate `subs/full600_box.md` (uploaded 2026-11-22, board 0.5866) (code e5be785, box vLLM bf16, batch-invariant, one 600-row run resumed once on the same server). Labels, same 600 rows (`tools/score_sub_labelled.py`): rows 0.797 / Zindi-shaped 0.795 vs board file m10_final 0.759 / 0.771 (board 0.5508) and full600_vllm 0.779 / 0.785 (board 0.5369); vs m10_final 62 rows up, 22 down. Label gains have not predicted the board before (full600_vllm). State and rerun recipe: `HANDOFF.md`; box runner `tools/box_run/`.
- **2026-11-16: `full600_vllm` board 0.5369** (m10_final 0.5508, full600_branch 0.5162, C4W 0.3622). The judge had put it +0.008 above m10_final (`docs/labels_blame_2026-11-14.md`); the board puts it 0.014 below. A hand audit of 12 random labels (`docs/label_audit_2026-11-16.md`) found 0 wrong (9 recomputed from the raw sources, 2 verdicts read, 1 ambiguous not checked): the labels' values are right, but they hold only the key values, while the board's judge also grades completeness, explanation and evidence (20%). So the label score is a value-recall ceiling, not a board predictor. **Final selection (2 of 2): m10_final + full600_vllm**, the two best public scores from different builds.
- **Board (2026-11-12 ~23:35 CET, Alex's paste): `subs/m10_final.md` 0.5508, rank 12** (uploaded by the team about 23:25 CET; v28 was 0.4719, +0.0789). Above us: Egy 0.9689 (3 submissions), Sreniart 0.9582 (2), Molunge 0.9367 (6), KhalidAltamimi26 0.9305 (1), Brightest Sparks 0.8299 (3), andrewoscar 0.7743 (5), AryanMashalkar 0.7221 (2), ahmad_rmq 0.6876 (2), Nessrine 0.6776 (7), AdamsTra 0.6555 (6), oddball 0.5936 (3). Below: SohaibAShah 0.4863. Our labelled samples overrate a build by about the same factor each time: m10 0.825 on the fresh 39 and 0.905 on the old 35 against 0.5508 on the board; v28 0.615 on the old 35 against 0.4719. `submissions/v35.md` (fresh 39 0.759, old 35 0.943) has no board score yet.
- Board (2026-11-10 ~10:30 CET): v28 **0.4719**, rank 6 (team alex_zindis: alexchilt + OrDant). Brightest Sparks 0.8118 (1 submission), AryanMashalkar 0.7221 (2), Nessrine 0.6776 (4), Egy 0.6330 (2), AdamsTra 0.5303 (5). Previous read (2026-11-09 ~14:00): rank 3, Nessrine 0.6776, AryanMashalkar 0.5107, Egy 0.3973.
  v28: commit f73fcdc, all 600 rows on Fable's writer fixes L1-L4, clause trimming, OCR, superlatives, the quote-aware split; refusal-style answers 95 -> 63.
- Before it: v11 **0.3691** (2026-11-08, commit ba38e3f); v7 0.1127 (Python-written answers, qwen3:1.7b); v1 0.0997.
- Submissions: the board shows 6 of 20 used (v1, v7, v11, v28, m10_final on 2026-11-12, and one more that this file did not record; the C4W branch `tanmay/c4w` reports a public score of 0.3622, which may be it); deadline 2026-12-13. Alex uploads; the agent never submits. Open: upload `submissions/v35.md` on a later daily slot to get its board score; build v36 (merged main on Ollama) to separate the code effect from the runtime effect.
- **In progress (Alex, 2026-11-13): branch `alex/report-retrieval`, a draft pull request.** Report-text retrieval fixes and Python figure arithmetic in `src/textfacts.py`; checked on the 36 report-text transport rows only (refusal-style 9 -> 6, 7 clearly better, 1 worse). Not gated: no full regression yet, do not build a candidate from it. See `docs/report_retrieval_2026-11-13.md` on the branch. Next: label rows of the STATS19, bikeshare and metropolitan GTFS families to find the next group.
- Fresh labelled sample (2026-11-09, `docs/test_sample_2026-11-09.md`, labels `dev/test_expected_2.jsonl`): 39 new Test rows score 0.746 on v33 against 0.943 on the old 35 (v28, public 0.4719, scores 0.615 there; v11, 0.3691, 0.427); of 16 wrong rows, 10 lack the answering fact, 1 computes the wrong one, 5 are writing faults.
- Candidates not yet uploaded:
  - `submissions/v30.md`: all 600 rows on two sampled drafts + a Python selector (f23660d): 140 answers changed, 42 refusals (v28 63), 233 KiB.
  - `submissions/v31.md`: v30 plus the 68 raster/LAZ rows re-answered on the lidar conventions (b4cd41a): 4 answers changed, all with correct figures; 2 of them still name the wrong side of a comparison. 238,672 bytes (91.0% of 256 KiB).
  - `submissions/v32.md`: v31 with comparison facts for raster/LAZ zones and a writer check for a comparison its own numbers contradict (b123410, 54949cc); all 600 rows re-answered, 5 answers changed: 076e61fe and 289a8f13 now name the right side, 26d00e48 reworded, 539eea94 and f1a37565 still name the wrong side. 238,694 bytes (91.1% of 256 KiB).
  - `submissions/v33.md`: v32 re-answered on run 73's code (all 600 rows): 123 answers changed, every one traced to the merged code (117 with changed evidence; 6 from the verdict, either/or and code-9 changes); 539eea94 now right. Known regression: 076e61fe (a redraft that fixed one comparison and reversed the other was not re-checked; fix in progress). 235,318 bytes (89.8% of 256 KiB).
    - `submissions/v34.md`: v33 re-answered on run 74's code (teammate merge 73b95e0/545bf42 + fix_order, 99ea768), all 600 rows: 19 answers changed. Fresh 39: 0.759 (24 fully right) vs v33 0.746 (23); old 35: 0.943 both. 076e61fe fixed ('Garissa has the higher ... share'); 7357a6a2 now 'Yes' with the 10,143 blank Site_name count (fresh sample 1 -> 2 of 2). 234,839 bytes (89.6% of 256 KiB). **Best candidate for Friday so far.**
  - `submissions/v35.md`: v34's answers through the write step with `verdict.drop_stray_lead`: a bare 'Yes. ' / 'No. ' lead is dropped where the question has no yes/no part (`has_yes_no` false and no yes/no clause after ':' or a dash). 20 answers changed, all the lead only (e.g. 470ed480 'No. Mandera qualifies ...', 9215659b 'No. There are 6,373,072 point records'); 1f2196ba ('Can you check the 71% finding') is the one debatable. Fresh 39 and old 35 unchanged (0.759 / 0.943: `found` ignores the lead), so the gain is unmeasured locally. 234,756 bytes.
  - **2026-11-11: `tanmay/main-facts` merged into main** (to b8b8ca6: predicate verdict, rangefacts, repair_arithmetic, GRDF, raster boundary, pairfacts, gtfsroute delay, vLLM serving, finalize_sub.py); tests 169 passed. Their candidate `subs/m10_final.md` (one 600-row run of 9c23a30 on vLLM bf16) re-scored with run_answers.found: old 35 0.905 (v35 0.943), fresh 39 0.825 (v35 0.759); 579 of 600 answers differ from v35, mostly runtime (bf16 vLLM vs Q4_K_M Ollama). Next: v36 = merged main on Ollama, to separate the code effect from the runtime effect.
  - The teammate's best candidate always lives on branch `tanmay/main-facts` in `subs/` (one file, replaced, described in `subs/README.md`): https://github.com/alexchilton/genai4good/tree/tanmay/main-facts/subs.
    `dev/trigger_generalisation.py` (results in `dev/trigger_generalisation_2026-11-09.txt`): 7 of the 10 computed-verdict triggers in 73b95e0 / 545bf42 catch 1 of 6 paraphrases of their own question and fire on 1 Test row each.
    On 2026-11-09 it is `m8s_final.md` (m7s + 15 hand-checked rows). Their code up to m7s is in main since run 73 (v33 covers it); 73b95e0 and 545bf42 are merged since run 74.
- Model: `qwen2.5-3b-trim` (see Limits); identical answers to qwen2.5:3b on every gate row.
- Pipeline (branch `main`): Python computes the facts, qwen2.5-3b-trim writes the answer few-shot from them.
- Regression, `src/run_answers.py` (does the expected value appear in the answer) and `src/run_train.py` (8 Train questions, diffed run to run):

  | run | Dev named (12) | Dev no-file (12) | synthetic (29) | labelled Test sample (35) | change |
  |---|---|---|---|---|---|
  | 22 | 1.000 | 0.917 | 0.983 | 0.493 | |
  | 25 | 1.000 | 1.000 | 0.983 | 0.621 | |
  | 27-43 | 1.000 | 1.000 | 0.983 | 0.640 | raster, LAZ, budget batches |
  | 44 | 1.000 | **0.917** | 0.983 | - | writer families: a CSV beside a GeoJSON got the geometry shots (dev10n 28 -> 1); not committed |
  | 45 | 1.000 | 1.000 | 0.983 | 0.719 | family order fixed; refusal guard, number binding, flat sheets, bikeshare (ba38e3f, v11) |
  | 46 | 1.000 | 1.000 | 0.983 | 0.805 | RNB nested records (fc7e8ab, v12) |
  | 47 | 1.000 | 1.000 | 0.983 | 0.805 | GTFS service days and named trips (67708b8, v13) |
  | 48 | 1.000 | 1.000 | 0.983 | 0.805 | simulation CSV + dictionary workbook (49f9285, v14) |
  | 49 | 1.000 | 1.000 | 0.983 | 0.829 | numeric experiment sheet, period series, load panel (d82bebc, v15) |
  | 50 | 1.000 | 1.000 | 0.983 | **0.900** | rule-noted inventories, CityJSON, NEED workbooks, STATS19 (1a58d53, v16) |
  | 51 | 1.000 | 1.000 | 0.983 | 0.900 | forced "No" dropped on computed checks, kept on premise questions (1a3c41f, v17); Train 0 of 8 changed |
  | 52-55 | 1.000 | 1.000 | 0.983 | 0.900 | cleanup, v17 reverted, text facts, format parsing, refactor (3c28e50, e8efc06, 60559c7, f0882f1) |
  | 56-58 | 1.000 | 1.000 | 0.983 | 0.900 | plan repair from synthetic set 2: distinct count of a filtered column, superlative ranking, labelled column picks, short codes before a full stop (6584923, 4fdb38b, 4a832e6) |
  | 59 | 1.000 | 1.000 | 0.983 | 0.900 | OCR for image sources and scanned PDFs (2fe5b61) |
  | 60 | 1.000 | 1.000 | 0.983 | 0.900 | answer sentences split outside quotations (feed886) |
  | 61 | 1.000 | 1.000 | 0.983 | 0.900 | a 'This/These ...' sentence quoted with the one before it (62c7498); Train 1 of 8 reworded, same numbers |
  | 62 | 1.000 | 1.000 | **0.971** | 0.900 | writer fixes L1-L4, first try: a file name alone was rejected as a raw quote (syn26 lost); not committed |
  | 63 | 1.000 | 1.000 | 0.983 | 0.900 | writer fixes L1-L4 from Fable's review (fa586a8) |
  | 64-66 | 1.000 | 1.000 | 0.983 | 0.900 | an invented number drops its clause; no cut inside brackets; trimming only on the last draft (7995f65, 38ed370, f73fcdc; v28) |
  | 67 | 1.000 | 1.000 | 0.983 | **0.871** | Python verdict leads every answer: null, reverted |
  | 68 | 1.000 | **0.917** | 0.983 | 0.914 | sampled drafts, first try: a sample swapped 20.48% for 20.22% (dev06n); not committed |
  | 69 | 1.000 | 1.000 | 0.983 | 0.914 | sampled drafts keep every figure of the temperature-0 draft (f23660d, v30); MiniCPM5-2B in the same pipeline: 0.833 / 0.750 / 0.862 / 0.895 |
  | 69t | 1.000 | 1.000 | 0.983 | 0.914 | the same with qwen2.5-3b-trim: every row and Train identical (9bd4fb3) |
  | 70 | 1.000 | 1.000 | 0.983 | 0.914 | lidar conventions: admissible range, linear percentiles, float64 DSM-DTM, boundary points (b4cd41a, v31) |
  | 71 | 1.000 | 1.000 | 0.983 | 0.914 | comparison facts for named raster/LAZ zones (`common.compare_line`): 'A 19,654.38 m2 > B 15,779.44 m2; highest: A'; every row and Train identical |
  | 72 | 1.000 | 1.000 | 0.983 | 0.914 | writer check `wrong_order`: a sentence whose comparative its own two numbers contradict gets one redraft, fails a sampled draft, and loses in `pick_draft`; it fired on 0 gate rows, every row and Train identical |
  | 73 | 1.000 | 1.000 | 0.983 | **0.943** | merge of `tanmay/main-facts` (berlintrees, zurichtrees, utilityseries, IFC header, PDF cell tables, panelfacts verdicts), `pdf_tables` on pdfplumber (MIT) instead of PyMuPDF (AGPL-3.0, not allowed by the challenge rules), `wrong_order` reads 'code-9' as a name (6a554c4): ae2a9995 now right (Berlin crown footprints), 19c14448 lost its 'Yes. No. No.' lead; Train identical |
  | 74 | 1.000 | 1.000 | 0.983 | 0.943 | merge of the teammate's 73b95e0 / 545bf42 (computed Yes/No triggers, either/or questions, `\b` regex fix, pairfacts) and `writer.fix_order` (a comparative every draft kept reversed is flipped by Python, 076e61fe); every row and Train identical to 73 |

  The Test sample is 35 Test questions whose expected values we read off the source files to find bugs (`dev/test_expected.jsonl`); it is a bug finder, not a board estimate: 0.719 on it came with 0.3691 on the board.
- Synthetic set 2 (`dev/synth2/`: 6 towns, 3 column-name schemes, 8 question families x 4 wordings; wordings 0-1 dev, 2-3 held out, so a fix tuned to the wordings read shows as a gap):
  dev 0.766 -> 0.899, held 0.758 -> 0.827 over 6584923-4a832e6. Still low: count with two filters 0.583, premise No on held-out wordings 0.667.
- Python facts reach 579 of 600 Test rows (table operations or text facts; fact-module lines not counted). Least: the two map images 6 of 15, LAZ 27 of 38, rasters 55 of 66.
  103 answers (17%) are refusal-style ("does not give/provide ..."), 71 of them on questions with a yes/no part; most of those rows had facts.
- Method: one file group at a time, every Test question of the group read against the latest answers; each miss is a Python bug, a missing capability or a writer fault (`docs/batch_ledger.md`).
  A fix is general code; a full regression gates every commit; a repair pass re-answers only the rows the change touches (`make_submission.py` resumes from the previous run's answers).
- Batched so far: about 300 of 600 rows (raster, LAZ, IFC, GTFS pathways and service days, tree layers, SQLite, NeTEx, bikeshare, RNB,
  simulation CSV, ENB2012, eThekwini, EightClients, DCC/DLR inventories, 3DBAG, NEED, STATS19, part of PDF).
  Not yet: the accra/burgos/kenya HTML+PDF reports (36), PVGIS (16), Kenya road safety (12), the Tombstone map images (15), certificates (7), about 200 rows in groups not yet read.

## Plan to the next upload (Friday 2026-11-13)

Owner in brackets. Ticked when done; this list is replaced, not appended, after each upload.

- [x] (agent) v34: fresh 39 0.759 vs v33 0.746, old 35 0.943 both, 19 answers changed, 076e61fe and 7357a6a2 both fixed.
- [ ] (agent) Facts missing (10 of the 16 fresh-sample misses): add the missing computations, one pattern across several rows each, checked on unread rows (no one-row triggers).
- [x] (agent) Facts missing, retrieval (2026-11-09 evening): pypdf column-merge cause disproved; plural stemming tried and reverted (0 labelled gains, d05d2011 lost); a date-range fact not built (2 of 600 questions). See `docs/test_sample_2026-11-09.md`.
- [x] (agent) Stray Yes/No lead on questions without a yes/no part: v35 (20 answers).
- [ ] (agent) Refusals with the answer in the facts: 18 of 30 refusal redrafts in v34 still refuse (d05d2011 has the counties in F4); some are correct (29bf25fc).
- [ ] (agent) Written wrong (5 misses), then Fable's writer levers L5-L6.
- [x] ~~(teammate) 3 failing tests~~: wrong, retracted 2026-11-10. `tools/runtests.py` does not support `@pytest.mark.parametrize` and passes None for each parameter; under `python -m pytest` they pass (main 21 of 21 in `test_computed_verdicts.py`; tanmay/main-facts 88 of 88 with `test_verdict_predicates.py`).
- [ ] (agent) Make the gate run the parametrized tests (run pytest, or teach `tools/runtests.py` parametrize); ask the teammate which they prefer.
- [ ] (Alex + agent) tanmay/main-facts 41b4f67 (2026-11-10 08:04 IST): one predicate vocabulary replaces the per-question verdict triggers (19 files, +513/-38; paraphrase test on 66 + 54 phrasings). Not merged; to be measured on the fresh 39 / old 35 before Friday.
- [ ] (agent) Thursday night: full 600-row build of the best code; score it on both samples.
- [ ] (teammate) Push your current best to `subs/` on `tanmay/main-facts` by Thursday so it is compared in the same table.
- [ ] (agent) Reproduce one full build in an Ubuntu 24.04 container (the review environment: RTX 4090, apt tesseract/poppler) and record any answer differences in `docs/SOLUTION.md` section 6.
- [ ] (Alex) Friday: upload the best candidate by the fresh 39-row sample (agent recommends one Thursday night).
- [x] (agent) `docs/SOLUTION.md`: licence (MIT, `LICENSE`), Ollama version (server 0.33.3), the teammate's modules drafted from their commits, the trigger limit.
- [x] (agent) `--questions <csv>` in `src/make_submission.py` for fresh cases (smoke-tested on 2 Test rows); documented in `docs/SOLUTION.md` section 7.
- [ ] (Alex) `docs/SOLUTION.md` TO FILL: team name, your Zindi ID, both countries; the two selected submissions at selection time.
- [ ] (teammate) Check the paragraph drafted about your modules in `docs/SOLUTION.md` section 2, and add limits in section 8.
- [x] (Alex) Application: narrative proposal and GENIE.AI (Alex 2026-11-22: the use case is added on GitHub already) (`docs/competition/application_checklist.md`), due 2026-12-13; Q&A 19 Nov.
  - Draft 1 of the narrative proposal (Pristina), 2026-11-10: `docs/proposal/narrative_draft.md` (all sections, 15,118 of 19,000 characters, each under its limit: `python docs/proposal/count.py`) and the architecture diagram `docs/proposal/architecture.png` (grey native GENIE.AI, blue customised, orange new). `[CHECK]` marks facts for Alex and the teammate: emails, countries, bios, the final LLM (team name: alex_zindis). The repo must be public before the portfolio link works.

## Regenerate the submission (code review)

The review reruns each solution on Ubuntu 24.04 with one RTX 4090 (forum, 2026-11-10). Full setup, versions and the OCR-cache note: `docs/SOLUTION.md` section 6.

    apt-get install -y tesseract-ocr poppler-utils && curl -fsSL https://ollama.com/install.sh | OLLAMA_VERSION=0.33.3 sh
    python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt && tar -xzf dist/data-cache.tar.gz
    MUNICIPAL_QA_MODEL=qwen2.5-3b-trim .venv/bin/python -u src/make_submission.py --tag repro && .venv/bin/python -u src/make_submission.py --tag repro --write

## Task
Answer 600 Test questions (buildings_energy 261, urban_greenery 191, transport 148; 155 cases) from 188 source files
(spreadsheets, GeoJSON/GPKG/GML, GTFS, PDF, IFC, LAZ, TIF). Answer in English plus evidence (source id | locator | claim).
Score per required answer element: 0.8 x correctness + 0.2 x correctness x evidence; averaged per case, per domain, domains equal.

## Limits
One generative model: we use `qwen2.5-3b-trim`, and only it processes Test material.
It is qwen2.5:3b with 45,763 non-Latin tokens cut from its tied embedding: 2,992,216,064 parameters, under the starter notebook's `parameter_count <= 3_000_000_000` assert (qwen2.5:3b itself has 3,085,938,688).
Build it with `tools/vocab_trim/README.md`; run 69's gate gave identical answers on every row with both models. <= 15 calls and 12,000 generated tokens per question (thinking and retries count).
Other tools (OCR, embeddings, reranking, GIS, calculation) allowed if they are not generative.
Test sources are inference-only: no training, fine-tuning or pseudo-labelling on them.
We may not answer or hand-code individual Test questions; only the one small model processes Test material.

## How it works

One question, step by step, with every prompt and reply printed: `notebooks/01_one_question_end_to_end.ipynb` (kernel "genai4good (.venv)").

    guides.passages      Python: the cited guides cut into numbered passages P1..Pn (keyword ranking, no embeddings)
    ops.case_tables      Python: every cited file as tables (sheets, CSV, GeoJSON/GPKG/GML, GTFS zips, SQLite, IFC spaces)
    model call 1         plan: up to 4 typed operations, every field an enum of Python's lists (Ollama JSON schema)
    ops.execute          Python: runs the plan, plus column profiles (filled rows, sum vs a Totals row found by its sum), changes, group ranks
    model call 2         guide check: verdict (yes / no / cannot settle), passage id, one-sentence reason
    file-family modules  Python, no model: raster (zonal stats), lazfacts (point-cloud header, classes, flags), ifctables
                         (spaces, footprints, separations), gtfsroute (step-free pathways, timetables, transfers),
                         layerfacts (registers split across layers: shares, radius, box, circles), textfacts (PDF/HTML
                         tables and sentences, XML/JSON metadata, the question's own arithmetic and timestamps),
                         graphtables (property-graph SQLite as tables per label and relationship: link counts, breakdowns,
                         CityGML roof surfaces with Newell 3D area and tilt, OSM bounding boxes), xmltables (record XML such
                         as NeTEx as tables; added/removed/shared IDs between two editions), budgetfacts (the costs of the
                         records a question names against a budget it states), panelfacts (a daily and an hourly table of
                         one series: coverage, absent hours, named dates, year codes, totals, reconciliation, flag means),
                         recordfacts (JSON arrays of nested records with geometry: named records and their links,
                         projected footprints with and without holes, marker distances, shared addresses), gtfsservice
                         (active services and trips on a date after calendar_dates exceptions, named trips, UTC times),
                         simtable (a large simulation CSV with a dictionary workbook: CSV lines, units and ranges, shortlist
                         ranking, per-line formulas), featuretable (an all-numeric experiment sheet: fixed features, ties,
                         Pareto fronts, workbook-vs-CSV joins), periodseries (one row per period label: changes, ranges,
                         loss formula, screens), loadseries (interval load panels: day energy, caps, tariffs, budgets),
                         inventoryfacts (inventories whose analysis note defines the screens), cityjsonfacts (3DBAG pages:
                         roof mesh areas, closed-solid volumes, roof screens), needfacts (statistics workbooks with
                         side-by-side year tables), stats19facts (coded collision/vehicle/casualty tables with a code list)
    verdict              Python's own check (a column profile, "the budget covers it", "no route") decides yes/no;
                         else a guide cannot_determine on a yes/no question becomes No (18 of 18 labelled rows are No);
                         a sufficiency question ("is that enough to", "can we promise", "does this show", "say whether
                         this proves") is No unless a computed fact says Yes (4 of 4 labelled such rows are No);
                         a guide yes whose reason shares no word with the question gives no verdict at all
    facts                at most 14 numbered lines F1..F14, the verdict line first
    model call 3         qwen2.5:3b writes the answer from WRITE_SYS, one rule line and two invented few-shots for the file
                         family (table, document, geometry, raster, transit, points; a cited CSV/XLSX keeps the table shots)
    writer checks        a sentence whose number sits under the wrong year or excluding/including clause is dropped and the
                         model is re-asked once; a "does not give" answer while a fact line holds the question's measure is
                         re-asked once with that line named; no affirming sentence after a No
    checks               _prune drops a sentence with a number not in the facts or one off the question's topic;
                         a sentence contradicting a fact is rewritten; clean_refs strips "F3"-style citations
    make_submission.py   one paragraph and exactly one evidence line per question: the line holding the answer's numbers

## What failed and why

- **The submission file must be at most 256 KiB (262,144 bytes)**, Zindi's only file requirement (2026-11-09); `make_submission.py --write` refuses a larger file. Earlier this read "several evidence lines break the scorer": the same answers with 1-12 lines failed twice ("An unexpected error has occurred during scoring") and with one line scored 0.0997; HYPOTHESIS (sizes not recorded): those files were over 256 KiB, so the limit is bytes, not lines. v28 226 KiB, v30 233 KiB.
  v7 failed the same way with answers up to 9,467 chars (455 kB); capped at 600 chars and 240 per evidence line (320 kB) it scored 0.1127.
- **Thinking off scored 0 of 8 on Train** for the code calls; it is on for them and off for the guide and answer calls.
- **A polygon in the prompt swamped it**, and **facts cut at 3,500 characters** dropped the change sentences: geometry is reduced to its area, and the change sentences come first.
- **Free-form code from the model** answered 2 of 8 Train questions (v1); typed operations over Python's lists answer about 3.5 of 8.
- **Too much context for a small model.** The plan saw up to 10,582 characters and 136 predicate lines (every year of every sheet). Showing only the predicates the question matches, sheet rows once and identical tables once took Train from about 2 to about 4.5 of 8.
- **Our Dev scores were not reproducible.** Predicate order came from a Python set, which changes per process; at temperature 0 that changed answers. The 1.000 no-file score was a lucky order; deterministic it is 0.833.
- **The model ignores instructions about form.** It ignored "LEAD WITH" on 2 of 3 Train yes/no questions, returned `partly` on 6 of 8, and named the wrong city after Python had printed the winner's numbers. Python now writes the lead word and names the winner, at the top of the facts.
- **The evidence line cited the first operation**, not the cells behind the answer's numbers (2 of 8 on the reference's cells). Python's own changes had no evidence line at all.
- **The model's prose lost the numbers Python had computed.** With the right value in the facts on 1.000 of Dev named, the model-written answers kept 0.667 ("the computed facts do not provide..."). Python now writes the answer.
- **The empty-plan instruction was an exit the 3B model took** on 13-18 of 24 Dev questions; without it qwen2.5:3b's Dev no-file went 0.000 -> 0.458.

- **A count over all 600 before the families worked.** The v9 full run was stopped at 34 answers: about 240 questions cite
  formats the pipeline could not read yet. Batches of 10 per family found the bugs faster.
- **The guide overruled Python's own checks.** "The budget of 800 covers it" was computed and the lead said "No." from a
  guide cannot_determine (01258147); computed checks now carry the verdict.
- **Column names grounded invented numbers.** "105_Number" let the model's invented "105 flat labels" pass the number check.
- **One table per question missed split registers.** Two tree layers in three formats each: the planner read the park layer only.
- **The 3B converts units itself and the number check then drops the sentence.** It turned 40.73 ha into 0.41 km² (correct, but not in the facts), so both drafts were dropped and a "does not give" answer came out. Area lines now carry both units for the class the question names.
- **Years inside file names were not grounded.** "17.35% in the newer 2021 map" was dropped because 2021 only appeared as `cape_town_2021.tif`.
- **Two verdict rules chained into a wrong No.** A guide yes demoted for sharing no word with the question became cannot_determine, which the 18-of-18 rule turned into No: "No. Yes, ..." (4c7b0f6d).
- **One few-shot set for every family taught the wrong form.** The table shots made the 3B write a raster area as a table change and answer a 400 m zone question with the shot's "order PO12" (v10 30da4003). Per-family shots fixed that, but checking geometry before table sent the Liverpool rows (CSV + GeoJSON) to the geometry shots: dev10n 28 -> 1, and Train 3 claimed duplicates (run 44). The family order is now table first.
- **The planner cannot express a date-by-hour coverage question.** For "29 February 2012, which hour label is absent" it looked up `casual = 29`; for annual growth it reported two single days (985, 2,294). Of 24 bikeshare rows about 17 were wrong in v10.
- **Nested JSON records were flattened into nothing.** 30 RNB rows (footprints, address links, parcels) were answered "does not give" or with invented figures; with `recordfacts` about 25 of 32 are right in v12.
- **The waiter that writes the submission failed on a missing folder.** The snapshot had no `submissions/`; the 600 answers were safe in the JSONL and the file was written by hand.
- **A slicing edit deleted most of a module.** An edit replaced "from the first match to the return" and the first match was the block it had just inserted (needfacts, 2026-11-08); rewritten whole. Prefer exact-string edits.
- **One table name matched every file.** "-casualty-" is inside all three "dft-road-casualty-statistics-*.csv" names, so the collision file was read as the vehicle and casualty tables (22 errors); matched on "statistics-<table>" now.
- **A building on two API pages was counted twice.** Mesh volumes came out at exactly twice the published b3_volume_lod12/22; with one copy they match (675.0 vs 675.09 m³).
- **Regressions slowed from 20 to 80 minutes** while another session's cron and my own module tests ran together (swap 10.5 of 11 GB): no heavy tests while a regression runs.
- **Python computed the parts but not the decision.** The pair's two costs were in the table and the budget in the Context; nothing added them up (3c58d4ae, 997.01 over).

- **A coverage count read the wrong field.** The answer record's `facts` holds the table-operation facts only; text facts and fact-module lines go into the prompt. Counted from `facts`, PDFs had facts on 39% of rows; counting text facts too, 99%.
- **A tokeniser fix offered junk filters.** Stripping a sentence's full stop from every token (for 'ward A1.') offered '07:25.' as stop_sequence 25 and 'division by 67.' as cnt 67 on 9 Test rows; only letter-digit codes get it now. The superlative trigger matched 'at least'.
- **OCR is noisy on hand lettering.** The Tombstone notes read 'Streets rot paved', '7 Indeperidcnt Hose Carts'; a whole 6,510 px sheet merged the index's three columns, 2 x 2 tiles keep them apart. Colour fills, storey numbers and roof marks need vision, which the rules exclude.

## Setup and working together

Branches: `main` only; work happens on it directly in the main checkout (no worktrees). `tanmay/c4w` is our teammate's MiniCPM5-2B code-agent
pipeline (separate history; public 0.3622). Old branches are kept as tags: `archive/write`, `archive/prompt` (an unmerged prompt arm), `archive/fix`.
Work on your own branch if you prefer, and say in this README what it changes.

    python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
    brew install tesseract poppler ollama                          # OCR and the model server
    # data: Zindi's files into data/raw/, then: tar -xzf dist/data-cache.tar.gz
    # model: build qwen2.5-3b-trim as in tools/vocab_trim/README.md (needs `ollama pull qwen2.5:3b` first)
    .venv/bin/python -W ignore tools/runtests.py .                 # all tests should pass

Keep this README current in the same commit as the change: the "Now" section, the regression table and `docs/README.md`.

## Running the gate

Tests: `.venv/bin/python -W ignore tools/runtests.py .` (pytest-style, no pytest needed).

Regression gate, commit and a submission in one chain (Ollama with `qwen2.5-3b-trim`, or set `MUNICIPAL_QA_MODEL`):

    TRAIN_ANY=1 SYNTH=1 tools/repair_chain.sh N PREV "files to commit" MSGFILE BASE_TAG NEW_TAG IDS_JSON

It runs Dev, Dev without files, Synthetic and the 35 labelled Test rows plus Train, and stops unless the scores are at least
1.000 / 1.000 / 0.983 / 0.900 (Train unchanged against run PREV unless `TRAIN_ANY=1`). It then commits FILES, snapshots
`src`, answers the rows in IDS_JSON on top of `logs/test_BASE_TAG.jsonl`, and writes `submissions/NEW_TAG.md` (refused over 256 KiB).
`SYNTH=1` also runs synthetic set 2 (`dev/synth2/`: invented towns and files, no Test material) on the snapshot.
Logs and snapshots go to `scratch/chain/` (gitignored; override with `J=`).

Data: download Zindi's files into `data/raw/` (gitignored). Our parsed-file and OCR caches ship as `dist/data-cache.tar.gz`
(13 MB, made from Test sources: keep this repo private); unpack from the repo root with `tar -xzf dist/data-cache.tar.gz`
to get `data/cache/` (GTFS graphs, XML, IFC, LAZ and OCR results), so a first run skips OCR and the slow parses.

## Layout
- `data/raw/` (gitignored): Zindi files. `SourceMaterials.zip` was served by Zindi under the name
  `SRC_535ab8cab643__3dbag_page_a.json`; renamed. Extracted to `data/raw/sources/`, all 188 SHA256 match SourceManifest.csv.
- `notebooks/StarterNotebook.ipynb`: the organisers' starter (Ollama qwen3:1.7b baseline); `notebooks/01_*`: our step-by-step notebook (`make_nb01.py` builds it; sections 0-9 run one Train question through the fix pipeline, sections 10-11 hold every board score and measured null, updated 2026-11-23).
- `src/`: our pipeline (`agent.py`, `ops.py`, `facts.py`, `guides.py`, `compose.py`, `tools.py`, `catalog.py`, `make_submission.py`) and the
  file-family modules (`raster.py`, `lazfacts.py`, `ifctables.py`, `gtfsroute.py`, `layerfacts.py`, `textfacts.py`,
  `graphtables.py`, `xmltables.py`, `budgetfacts.py`, `panelfacts.py`, `recordfacts.py`, `gtfsservice.py`, `simtable.py`, `featuretable.py`,
  `periodseries.py`, `loadseries.py`, `inventoryfacts.py`, `cityjsonfacts.py`, `needfacts.py`, `stats19facts.py`, `keyfacts.py` (multi-column keys, blank vs zero, two or three tables compared on their shared id column), `techfacts.py` (a delimited file's encoding and decimal mark)). `common.py`: the helpers several modules shared as identical copies (months, number format, words). Per-file caches in `data/cache/` (laz, ifc, graph, xml).
  `src/run_answers.py`, `src/run_train.py`: the regression; logs in `logs/fix_ab/`.
- `dev/`: 12 Liverpool questions with and without file names (`dev_record*.jsonl`), 29 synthetic questions (`dev_synth.jsonl`),
  35 labelled Test questions (`test_expected.jsonl`). `docs/batch_ledger.md`: every batch miss, its class and its fix (copied from `logs/`). `tests/`: 127 tests, each naming the wrong answer it prevents (`test_ops.py` record operations, `test_facts.py` fact-module bugs, `test_writer.py` answer checks, `test_textfacts.py` text facts); run with `tools/runtests.py` (above) or pytest. `dev/synth2/`: synthetic set 2 (generator, runner, rescorer and its files).
- `submissions/`: every Markdown file we built, v1-v33 (tracked; `make_submission.py --write` refuses one over 256 KiB). `docs/ideas/`: Fable's plans and reviews (index in `docs/README.md`).
- `tools/`: `repair_chain.sh` (gate + commit + repair pass), `runtests.py`, `vocab_trim/` (the 3B-limit model). `dist/data-cache.tar.gz`: parsed-file and OCR caches.
