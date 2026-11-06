# Ideas and ranked plan, 2026-11-05

Written by Fable from the repo state at 22:33 CET on 2026-11-05.
No Test question was answered while writing this.
Skipped: I did not run any model, and I did not measure parameter counts. The counts below come from my memory of model cards, so check them.

## 0. The fact that changes the plan

Train and Test are different shapes.
Train has 3 cases built from spreadsheets: Helsinki xlsx, DfT .ods and Liverpool trees.
Test has 58 distinct Context strings across about 30 dataset families.
These include GTFS journey planning, WorldCover zonal rasters, CityJSON and 3DBAG roof and volume geometry, IFC, LAZ, STATS19, SQLite graphs, PDF papers and historical map JPGs.
Only 4 of the 600 Test questions name a file, so the named-file restriction in `retrieve.py` almost never fires on Test.
568 of 600 Test rows cite a guide-like file: SourceGuide, Analysis.md, ReadingGuide, METHODS, CODES, Readme, dictionary or PageMap.
These guides hold the definitions, the screening rules and the caveats that the interpretation questions test.
About 124 questions contain "Can I / Could we / Is that / Should we", and about 150 contain "how many".
Many questions are traps: the expected answer is "No, because <guide sentence>", sometimes followed by one number.

`logs/train_refs.out` (mtime 22:31:43, process 62792 still running at 22:33) has 2 answers so far.
Both are wrong: zone 1912/A1 was called insufficient, and [z] was not read as "not applicable".

## 1. Architecture

The rule: Python decides everything it can, and the 1.7B model only picks from lists that Python built.
Free-form code generation failed 0/9 and 0/7, and the failures were invented paths, keys and constants.
Each of those failures is impossible if every slot is an enum.

### 1a. Case dossier (deterministic, built once per case)
- A card for each source: format, layers and sheets, CRS, row count, field names, and 5 distinct values per field.
- Guide documents split into numbered passages, P1..Pn, with a locator for each (file, heading or line, physical PDF page).
- A parser that reads the Context into a `Conventions` object with regex: EPSG code, decimals per quantity (areas 0.1 km², shares 0.01 pp, hectares 5 dp), HALF_UP or ties-to-even, stored vs displayed values, radius boundary inclusive, service date and time zone, "counts mean records".
- The case's sibling questions.
  274 questions contain "that / those / the selected / same", so a question often needs its siblings to resolve what it refers to.

### 1b. Router (no generation)
Split multi-part questions on "?" and on coordinated asks.
Route each part to one of these types: RECORD (filter, count, distinct, group, min/max), ARITH (difference, percent, share, ratio over cells), SPATIAL2D (area, distance, buffer, intersection, bbox, point-in-polygon), RASTER (zonal class area or share), GEOM3D (surface area from coordinates, tilt, volume, Z span), GTFS (service active on a date, departures, earliest arrival with a transfer rule), DATE, DOCFACT (a printed figure in a PDF), INTERPRET (yes/no plus reason, or insufficient).
Use keyword rules plus nearest-neighbour search over type descriptions with an embedding model.
Embedding models are non-generative, so they are allowed.
Every question also runs INTERPRET (see 1e), because most numeric questions carry a caveat element.

### 1c. Typed operation library, which the model only parameterises
Each operation has a JSON schema.
Python fills its enums from the dossier: `source` ∈ case source IDs, `layer` ∈ that source's layers, `field` ∈ that layer's fields, `value` ∈ the observed values that match a question token.
The model fills the schema through Ollama's `format` JSON-schema option, with thinking off.
Prefer multiple choice to free text.
Python pre-matches question strings to field values (for example "Uni Irchel, Winterthurerstr. 190" matches `strasse`), and the model picks one candidate.
Thinking off saves tokens, because a choice from an enum needs no chain of thought.

Libraries for the operations:
- 2D geometry: geopandas `to_crs(Conventions.epsg)`.
  "Do not repair" means shapely `.area` on the raw ring, with no `make_valid`.
  Use `pyproj.Geod` for ellipsoidal distance.
- Raster: rasterio with `geometry_mask(all_touched=False)`, which selects cells by centre.
  Compute geodesic cell area per row latitude, and exclude nodata 0.
- 3D: decode CityJSON vertices with transform scale and translate.
  Use Newell's method for ring area minus holes, the plan area as the XY projection, tilt from the normal, and volume from the divergence theorem over a closed solid.
- IFC: ifcopenshell. LAZ: laspy (classification counts, withheld bit, US survey foot).
- GTFS: build a service-day table from `calendar` and `calendar_dates`, then a connection-scan earliest-arrival search with a max-legs limit, a minimum transfer time, and `pickup_type`/`drop_off_type` restrictions.
- STATS19 and SQLite: joins on exact keys only.

Each operation returns `(value, provenance)`.
Provenance means the source ID plus sheet!cell, or layer + key=value, or file + column, or page.
Evidence lines come from provenance mechanically: `SRC_x | <original file>, <locator> | <claim with the number>`.
That matches the Train evidence style ("zones-2026-06-23.geojson, properties.reference=1912/A1"; "bus03.ods, Notes, note 1").

### 1d. Verify
Run 2 or 3 alternative parameterisations: the top-2 model choices, and stored vs displayed values.
Flag empty filters and results that are off by more than 10x.
If the alternatives disagree and one of them is the Context default, keep that one.

### 1e. Interpretation track
Retrieve the top 6 guide passages with BM25 plus embeddings, then a cross-encoder reranker.
The model returns `{"verdict": "yes|no|partly|cannot_determine", "reason": "<=40 words", "passage": "P3"}`, with `passage` as an enum.
Footnote codes ([z], [x], nodata, SANS REMPLACEMENT, 0.00E+00) get a deterministic code dictionary from guide and Notes sheets, and that dictionary is put in front of the model.
For "insufficient" questions, Python checks whether the missing quantity exists in any field or passage of the dossier.
Population, generation and walking distance are examples of quantities that are not in the data.

### 1f. Compose (template, not prose)
`<Verdict>. <numbers, each with unit and rounding from Conventions>. <reason, which cites the guide>.`
Python formats every number.
The model never retypes a number.
This addresses the rule that a wrong unit or scope scores 0.

Budget per question: 1 router confirmation + 2 to 4 slot fills + 1 interpretation + 0 to 2 retries, which is 8 calls or fewer and about 1,500 tokens.
That is well under 15 calls and 12,000 tokens.

## 2. Local evaluation

1. A dev set of 80 to 120 questions that we write ourselves on the 22 Train source files, in the Test styles: calculations, traps ("Can I sum...?"), insufficient, code meaning, and chained siblings.
   Train sources are allowed for development.
   For each question, write the elements, the expected value, the tolerance at the stated rounding, and the expected locator.
2. A numeric auto-judge: take the numbers from the answer, match them to the elements at the stated decimals, and check that the unit token is present.
   This judge is deterministic and costs nothing.
3. An LLM judge for verdict and reason elements only, for example qwen3-coder:30b on Ollama, or Claude, using the 1 / 0.5 / 0 rubric.
   A large judge at development time is not part of the submitted system.
   Calibrate it on the 9 Train references first: it must give the reference answers ≥0.9.
4. Unit tests for each operation, on synthetic fixtures with known answers: a 100 m square in EPSG:2056, a cube for volume, a 3-stop GTFS feed, and a 3x3 raster.
5. Coverage of other formats: build a few cases from public data of the same formats from different publishers (another city's GTFS, another WorldCover tile).
   Only evaluate on them, never train on them.
   AllowedDatasets bans learned adaptation on "this source family, its public copies or derivatives", so ask the organisers on the forum before using any data from the same family.
6. The board is the only real judge.
   There are 20 submissions in about 37 days, so spend about 1 per architecture change, each with a stated hypothesis.

## 3. Model

Keep qwen3:1.7b (about 1.7B per the model card).
With enum-constrained JSON, the model mostly chooses from lists, and coding strength matters less.
Candidates under 3.0B to A/B on the slot-fill dev set: Qwen2.5-Coder-1.5B-Instruct and granite-3.3-2b-instruct.
Measure them; do not pick one from its reputation.
Over the limit or uncertain: Qwen2.5-3B and Qwen2.5-Coder-3B (3.09B), Llama-3.2-3B (3.21B), SmolLM3-3B (about 3.08B), and Phi-4-mini (3.8B).
Gemma-3n-E2B has more than 2B raw parameters.
If a 3.09B model looks attractive, ask the organisers before using it.
**HYPOTHESIS (unverified):** in this design, the gain from a better retriever and reranker (no size limit) is larger than the gain from a better model.

## 4. Test patterns a generic system should use

- The Context holds the conventions for the case.
  Parse it as data and do not show it to the model as prose.
- The guide files define the screening rules word for word (for example, Analysis.md defines "Poor-and-tall" by exact strings).
  Retrieve them for every question.
- Questions in a case are chained ("that group", "the selected transfer").
  Give the model the sibling questions, and give it the facts computed for them.
  Order inside a case is unknown, so solve the questions that define something first: the ones without anaphora.
- Trap structure: a premise is stated ("Someone summed...", "A colleague says...") and the answer corrects it.
  Lead with the correction, then give the right figure.
- "Hypothetical" scenarios give their inputs (60% coverage, 200 Wp/m², £0.07/kWh).
  Python must take these numbers from the question text and must not let the model retype them.
- Count vs distinct: "counts mean records unless unique keys are requested" occurs in many Contexts, so make it an explicit RECORD parameter.
- Citation rules differ per case: "Cite physical PDF pages; printed labels are two lower", and PageMap.json.
  Put them in the locator builder.

## 5. Ranked next steps

1. **Dev set plus judge (section 2, items 1 to 4).**
   It works when the current `agent.py` gets a reproducible dev score, the judge gives the Train references ≥0.9, and two runs give the same number.
2. **Interpretation-first submission: dossier + guide retrieval + verdict template for all 600 questions, with no computation yet.**
   This is cheap, it covers the trap and insufficient elements, and it gives a board number for the interpretive share.
   It works when the public score is above 0 and, ideally, above 0.1658.
   Record the per-domain score if Zindi shows it.
3. **The RECORD operation family with enum slot filling, over CSV, GeoJSON attributes, xlsx/ods and SQLite.**
   This covers most of the about 150 "how many" questions and the Train spreadsheet questions.
   It works when dev RECORD and ARITH elements are ≥70% correct with 0 invented fields, and the next submission goes up.
4. **The Conventions parser plus the deterministic composer.**
   It works when the dev set has 0 elements lost to a wrong unit or wrong rounding.
   Check this with a judge category for each failure reason.
5. **Geometry operations in order of Test frequency:** 2D area and distance (Berlin, Zürich and Lille, about 96 rows), then raster zonal (about 28), then GTFS (about 44), then CityJSON and 3DBAG 3D (about 15), then IFC, LAZ and STATS19.
   It works when each operation passes its synthetic unit test, and each family adds a measurable gain on the board, with one submission per family pair.
