# Solution documentation (draft for the Zindi code review)

Draft written 2026-11-09 against main at 51c4d4a, ahead of the final selection.
The rules ask finalists for "executable code, model details and data provenance", and the code review checks "end-to-end reproducibility, source eligibility, the separation of Train and Test materials, and compliance with the model-call and token limits" (`docs/competition/pages.md`, lines 85 and 154).
This file answers those points in that order.
Lines marked **TO FILL (Alex)** or **TO FILL (teammate)** still need their owner.
Update the commit, the submission names and the numbers when the two final submissions are selected.

## 0. OPEN (2026-11-27): this file still describes the Qwen2.5-3B pipeline, not the team best

The team best (board 0.634696, `subs/t6_mcpm_r_final.md`, Tanmay, 26 Nov) runs MiniCPM5-2B with the LoRA `mcpm_ag1` and the code agent (refusal gate, commit dabf776, merged into main 2026-11-27 via PR #2).
If it is selected, sections 1, 3, 4 and 5 must describe it. Questions only Tanmay can answer (**TO FILL (Tanmay)**):
- Exact base checkpoint (HF id and revision), its total parameter count, and the LoRA's rank and size; is the merged model still "one model in the 3B class"?
- Where the LoRA's training traces came from: which questions (Train only, or also Test/pack questions?), which teacher (the 27B named in docs/harness_audit_2026-11-26.md: model id and licence), and the script and commit that produced them. Section 5 (Train/Test separation) depends on this answer.
- Calls and tokens per question with the code agent on (the 15 calls / 12,000 tokens rule): which log shows the maximum over the 600 rows.
- The code agent's sandbox: what it may import and read (for section 2 and the code review).
- The command that rebuilds `subs/t6_mcpm_r_final.md` from a clean checkout (section 6).

## 1. Team and submissions

- Zindi team alex_zindis: Alex Chilton (Zindi ID alexchilt) and Tanmay Mohan (Zindi ID OrDant).
  **TO FILL (Alex)**: both countries (not recorded in the repo).
- Contributors to this code: Alex (`main`), the teammate (`tanmay/main-facts`, merged into `main` in 8b948ea and 5afe774; `tanmay/c4w` is their separate MiniCPM5-2B pipeline, not part of the selected submissions).
- Selected submissions: **TO FILL (Alex)** at selection time: the two file names, their commits and public scores.
  Candidates as of 2026-11-09: v28 (public 0.4719, commit f73fcdc), v33 (commit 454d7d2), v34 (building).
- Licence of our code: MIT (`LICENSE`, added 2026-11-09), as the rules require a permissive licence (Apache 2.0, MIT or equivalent).
  The model weights keep their own licence (section 3).

## 2. What the solution does

For each of the 600 Test questions it writes an English answer and one evidence line (source id | locator | claim).
Python computes every fact from the cited source files; one small local language model plans which operations to run, checks the question against the cited guide, and writes the answer from the computed facts.

    guides.passages      Python: the cited guides cut into numbered passages (keyword ranking)
    ops.case_tables      Python: every cited file as tables (sheets, CSV, GeoJSON/GPKG/GML, GTFS, SQLite, IFC)
    model call 1         plan: up to 4 typed operations, every field an enum of Python's lists (Ollama JSON schema)
    ops.execute          Python: runs the plan
    model call 2         guide check: verdict, passage id, one-sentence reason
    file-family modules  Python, no model: raster, point clouds, IFC, GTFS, PDF/HTML text, XML, budgets, panels, ...
    verdict              Python's own check decides yes/no where a computed fact settles it
    facts                at most 14 numbered fact lines
    model call 3         the model writes the answer from the facts (two sampled drafts plus the temperature-0 draft)
    writer checks        Python drops or re-asks sentences whose numbers are not in the facts or contradict them
    make_submission.py   one paragraph and one evidence line per question

The full step list is in the README ("How it works"); `notebooks/01_one_question_end_to_end.ipynb` prints every prompt and reply for one question.

The teammate's modules (drafted from their commits; **teammate to check and correct**):
file-family fact modules for Berlin and Zürich tree inventories (`berlintrees`, `zurichtrees`), eThekwini electricity and FBE workbooks (`utilityseries`), IFC headers and selections, and panel data (`panelfacts`);
PDF cell tables (`tools/pdf_tables`, on pdfplumber, MIT, after PyMuPDF's AGPL-3.0 was ruled out), one fact per question-relevant row with every column named;
complete column pairs (`pairfacts`);
computed Yes/No verdicts where the guide check returns cannot_determine, and either/or questions answered without a Yes/No lead (73b95e0, 545bf42).

## 3. Model details

- The one generative model: `qwen2.5-3b-trim`, served by Ollama on the same machine.
- What it is: Qwen2.5-3B-Instruct (`ollama pull qwen2.5:3b`) with 45,763 non-Latin tokens removed from its tied embedding, so it has 2,992,216,064 parameters (the original has 3,085,938,688), under the starter notebook's `parameter_count <= 3_000_000_000` check.
  How to build it: `tools/vocab_trim/README.md`.
  Regression run 69 gave identical answers on every gate row with the original and the trimmed model.
- Exact checkpoint: Ollama `qwen2.5:3b` (weights blob `sha256-5ee4f07…`), trimmed by `tools/vocab_trim` to the GGUF with sha256 `2f7225ef4ec1b358bb34e94c66d2a8b623929b29229d56192aa0502807fa690a`; total parameters 2,992,216,064 (no active/effective split; quantisation does not change the count).
- Organisers' forum answer (2026-11-10): the limit is "one openly available generative model in the 3B class, including models with around 3.1B or 3.2B total parameters", counted as total parameters, unchanged by quantisation, with the exact checkpoint and total count documented in the repo. So the untrimmed Qwen2.5-3B (3,085,938,688) is also allowed; we keep the trimmed model unless the team decides otherwise.
- No fine-tuning, no adapters, no other generative model anywhere in the Test path.
- Weights licence: Qwen Research License (the model card, checked 2026-11-09). The Zindi rules allow openly available pretrained models under their own licences.
- Settings, in `src/llm.py`: temperature 0 and seed 0 for the plan, the guide check and the main draft; the two extra answer drafts are sampled at temperature 0.6 with fixed seeds (`src/writer.py`); `num_ctx` 16,384.
- Non-generative tools used: tesseract 5.5 (OCR) and poppler `pdftoppm`; GIS and table parsing through the pip packages in `requirements.txt`. One reranker, non-generative: `src/rerank.py` scores (question, report sentence) pairs with the cross-encoder `Xenova/ms-marco-MiniLM-L-12-v2` (Apache-2.0, about 33M parameters, ONNX on the CPU through `fastembed==0.9.1`, one thread so scores repeat run to run); it only orders report sentences for `textfacts.sentence_facts` and writes no text. Without fastembed or the model files (or with `G4G_RERANK=0`) the pipeline falls back to word ranking. Model files: `FASTEMBED_CACHE_PATH`, default `cache/fastembed` (downloaded on first use). (Forum answer 2026-11-10: models are allowed for embeddings or relevance scores only, never to generate text.)

## 4. Model-call and token limits

The rule: at most 15 model calls and 12,000 generated tokens per question, thinking and retries included.
`src/llm.py` enforces it per question: `MAX_CALLS, MAX_TOKENS = 15, 12000`; every call goes through one `Budget` object, a call is refused once either limit is reached, and `num_predict` is capped at the tokens left.
The build log prints the calls and tokens of every question (`logs/v33_build.out`: typically 4-6 calls and a few hundred tokens).

## 5. Data and the separation of Train and Test

- Data used: only the competition files (Train.csv, Test.csv, SourceMaterials.zip, SourceManifest.csv), downloaded to `data/raw/` (not in the repo). All 188 source files match the SHA256 in SourceManifest.csv.
- No external datasets. **TO FILL (Alex/teammate)**: list any dataset added after approval in AllowedDatasets.csv (none as of 2026-11-09).
- Test material is inference-only: nothing is trained, fine-tuned, pseudo-labelled or tuned per question on Test sources.
  The pipeline's rules, few-shot examples and modules were developed on Train, on the Dev questions in `dev/` (Liverpool, written by us from non-Test files) and on synthetic questions over invented towns and files (`dev/synth2/`).
- `dev/test_expected.jsonl` holds expected values for 35 Test questions that we computed by hand from the sources, used only as a bug finder in the regression gate; it is never used to train anything and never enters a submission.
- The LLM judge in `src/judge.py` (a second, larger local model) runs on Train and synthetic answers only, never on Test material.
- Caches: `dist/data-cache.tar.gz` holds parsed-file and OCR caches made from the Test sources, so a rerun skips slow parses. It is derived data only (no answers); without it the first run parses and OCRs the sources from scratch.
  Regenerating it: the pipeline writes every cache itself on first use (for example `src/lazfacts.py` writes `data/cache/laz/<source id>.json`), so `rm -rf data/cache`, one full run of `src/make_submission.py`, then `tar -czf dist/data-cache.tar.gz data/cache` rebuilds it with the settings in the code.
  Organisers' forum answer (2026-11-10): OCR output, parsed files, chunks and retrieval indexes built from permitted sources may be included, with the scripts and settings to regenerate them; Test-derived artifacts are for inference only and may not train or adapt a model. Ours are inference-only.

## 6. How to reproduce a submission

The organisers' review environment (forum answer, daniil_zindi, 2026-11-10): each solution in its own Linux container on an Ubuntu 24.04 LTS host with one NVIDIA RTX 4090 (24 GB VRAM); system packages may be installed with `apt-get`; the README must give the command that regenerates the submission.

### On the review machine (Ubuntu 24.04)

    apt-get update && apt-get install -y python3.12 python3.12-venv tesseract-ocr poppler-utils curl git
    curl -fsSL https://ollama.com/install.sh | OLLAMA_VERSION=0.33.3 sh   # the server version our runs used
    ollama serve &                                                       # uses the GPU if the container sees it
    git clone <repo> && cd genai4good && git checkout <selected commit>
    python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
    # Zindi's files into data/raw/ (extract SourceMaterials.zip to data/raw/sources/)
    tar -xzf dist/data-cache.tar.gz                                      # parsed-file and OCR caches (strongly recommended, see below)
    ollama pull qwen2.5:3b                                               # then build qwen2.5-3b-trim: tools/vocab_trim/README.md
    .venv/bin/python -m pytest -q tests                                 # the gate (pytest: tools/runtests.py ignores parametrized tests)
    MUNICIPAL_QA_MODEL=qwen2.5-3b-trim .venv/bin/python -u src/make_submission.py --tag repro
    .venv/bin/python -u src/make_submission.py --tag repro --write       # -> submissions/repro.md

Versions we used (2026-11-10): Python 3.12.0, Ollama server 0.33.3 (client 0.32.14), Tesseract 5.5.1, Poppler (`pdftoppm`) 26.03.0.
**HYPOTHESIS (unverified):** Ubuntu 24.04's `apt` packages are older (about Tesseract 5.3 and Poppler 24.x); a different Tesseract can read a scanned page differently and change an answer.
The OCR cache in `dist/data-cache.tar.gz` holds our OCR output, so with it the review run reads the same text we did; without it the pages are OCR'd again with whatever Tesseract is installed.
**TO DO (agent):** run the full build once in an Ubuntu 24.04 container (the WSL box can run one) to check that it reproduces the selected file, and record the differences here.

### On our machine (macOS)

Apple M4 Pro, 24 GB, macOS; a full run of 600 questions takes about 2.5 hours (`logs/v33_build.out`).

    python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
    brew install tesseract poppler ollama
    # then as above from "tar -xzf" on

With temperature 0 and fixed seeds, reruns on our machine give the same answers (v31 to v32 changed 5 answers, all traced to code changes).
**HYPOTHESIS (unverified):** a different machine, GPU or Ollama version may change a few sampled tokens; we have not rerun on other hardware.
Ollama: server 0.33.3, client 0.32.14 (`ollama --version`, 2026-11-09).
Alternative runtime: vLLM 0.33.0 behind an Ollama-compatible shim (`tools/vllm_serving/`). With batch-invariant kernels and prefix caching off, two runs of the same 100 Test rows gave identical answers (0 of 100 changed; 39 of 100 with vLLM's defaults). A submission built there is one full run of one commit, never a mix of rows from different runs.
**Check at selection time** that the selected runs used the same runtime and server version (Ollama 0.33.3 for the v-series, vLLM 0.33.0 for the m-series).

## 7. Fresh cases

The organisers may run the solution on unseen cases.
The pipeline needs a CSV with the Test columns, the cited source files in `data/raw/sources/` and their rows in `data/raw/SourceManifest.csv`.
`src/make_submission.py` reads `data/raw/Test.csv` by default; `--questions <csv>` reads any other file (smoke-tested on 2 rows, 2026-11-09):

    MUNICIPAL_QA_MODEL=qwen2.5-3b-trim .venv/bin/python -u src/make_submission.py --tag fresh --questions new.csv
    .venv/bin/python -u src/make_submission.py --tag fresh --questions new.csv --write   # -> submissions/fresh.md

**TO FILL (Alex)**: confirm how the organisers will hand over fresh cases (CSV path, where new source files go).

## 8. Known limits

- Questions whose sources are not covered by a file-family module get an answer from the generic table operations only, and often a "the data does not establish it" answer.
- The output file must stay under 256 KiB; v33 uses 235,318 bytes (89.8%).
- The computed-verdict triggers generalise weakly: 7 of the 10 in 73b95e0 / 545bf42 catch 1 of 6 paraphrases of their own question (`dev/trigger_generalisation.py`, results in `dev/trigger_generalisation_2026-11-09.txt`).
  On fresh cases those questions fall back to the guide check.
- **Teammate to add**: other limits in the parts they built.
