# The three use cases, and which one fits our pipeline

Written 2026-11-09 from the three use-case PDFs in this folder. The narrative proposal must pick exactly one (Official Rules section 7).

## What each city wants

| | Pristina, Kosovo: Transit Route Planning | Rivne, Ukraine: Energy Advisory | Skopje, North Macedonia: Green Infrastructure |
|---|---|---|---|
| User | the city's mobility planners | residents, homeowner-association chairs, SMEs, and the city's Energy Efficiency Office | PE Parks and Greenery staff who keep the Green Cadastre current |
| MVP | natural-language questions over route/schedule, traffic and resident-feedback data; summaries with source links; flag routes that may no longer match demand; human decides | a guided building-profile questionnaire; compare typical retrofit measures; rough cost/effect/payback from **approved calculation logic**; an exportable report | extract tree removals, planting and obligations from permits, drawings and Bills of Quantities (scanned PDFs, Word, maybe CAD); match them to Cadastre locations; propose GIS updates for expert approval |
| Out of MVP scope | GIS layers and unstructured documents | energy audits of industrial processes | a public app |
| Data | GTFS-like routes and schedules, traffic counts, GPS, IoT hub, complaints | building records in **XLSX/CSV**, audits (PDF/DOCX), Ukrainian standards turned into calculation tables, a measures/cost catalogue | Cadastre GIS, heat-island and biotope maps, permits and drawings |
| Language | mostly Albanian (Latin script), some Serbian, English | Ukrainian (Cyrillic) | mostly Macedonian (Cyrillic), some Albanian |

## How each matches what we built

Our pipeline: Python reads each file format and computes the facts, a small model writes the answer from them, every number is checked against the facts, evidence lines cite the source cell or page, and the answer says what the data cannot establish.

- **Rivne (energy): the closest match.** The use case asks for exactly that split: "Numerical estimates should use approved calculation logic; AI-generated explanations should remain traceable to these inputs", and the tool "should distinguish verified records, user-reported information, reference assumptions, and calculated results". Its data is mostly XLSX/CSV, where our table operations are strongest. Buildings and energy is also the largest Test domain (261 of 600 questions), so the technical assessment already exercises it (NEED workbooks, energy certificates, the building-stock simulation, ENB2012, load panels). Team capability (20% of the panel score) can point to energy-sector work.
- **Pristina (transit): a good second.** "The gap here is evidence synthesis, not data collection" over structured route, schedule and traffic data, with source links and no automatic decisions. We have GTFS and NeTEx readers (route, service days, transfers). The MVP excludes GIS and documents, which keeps it small. Albanian is Latin script.
- **Skopje (greenery): the weakest fit.** Its core is extraction from scanned Macedonian permits and technical drawings, possibly CAD, and then geo-matching. Our GIS side (tree inventories, rasters, LiDAR) fits the Cadastre part, but OCR of hand-made documents was one of our recorded failures, and document extraction is the bulk of this MVP.

## One thing to check before choosing Rivne or Skopje

`qwen2.5-3b-trim` dropped 4,122 Cyrillic tokens to pass the 3B limit (tools/vocab_trim). It keeps the byte-level pieces, so it can still read and write Cyrillic one byte at a time, but how well it does so is untested.
The 3B limit binds the Zindi assessment and the finalists' rerun of it; a prototype for Ukrainian or Macedonian users could use the untrimmed model or another one. Either way the proposal should say how the product handles Ukrainian or Macedonian text.

## Recommendation and the team's leaning

On pipeline fit alone: Rivne, then Pristina.
2026-11-09: the teammate prefers **Pristina (transit)**, because they will work on it with their professor (Alex). Pristina is the close second on fit (structured data, source links, GTFS/NeTEx readers already built, Albanian in Latin script), and an academic partner strengthens Team Capability (20% of the panel score).
Open: the final choice and who writes the narrative proposal (due 13 Dec 2026, 23:59 EST).
