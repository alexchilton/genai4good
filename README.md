# GenAI for Good Challenge: code-agent pipeline (C4W)

Our pipeline for the Zindi GenAI for Good Challenge (Cities Edition): 600 Test questions over 188 source files
(spreadsheets, CSV, GeoJSON/GPKG, GTFS, PDF, IFC, LAZ, rasters, SQLite), answered with one small model.

**Public leaderboard: 0.3622** (9 Nov 2026, file `C4W_final.md`, 248 KB). This repository is exactly the code snapshot that
produced that file (`code_md5 dc6bd9301a4441991de72c78b9e2419c`), with unused training/datagen experiments removed.

## How it works

The model writes Python, a sandboxed REPL runs it against the question's source files, and the model reads the output.
Before the first model call, Python prepares a brief from the source pack so the small model starts from facts:

| flag | module | what Python adds before call 1 |
|---|---|---|
| `--preload` | `preload.py` | LAZ / raster / vector / GTFS loaded into variables, reader guards |
| `--csvdialect` | `preload.py` | sniffed CSV dialects applied to `pd.read_csv` |
| `--entities` | `kit.trace_entities` | where the question's names and numbers occur in the files |
| `--passages` | `kit.retrieve` | BM25 passages from long documents (PDF/HTML) |
| `--typed` | `typed.py` | IFC and SQLite parsed into DataFrames with profiles |
| `--digest` | `digest.py` | the guide sentences bearing on the question, verbatim |
| `--lidar` | `lidar.py` | point-cloud and DSM-DTM brief per study polygon |
| `--codes` | `codes.py` | question phrases resolved against the pack's code lists |
| `--premise` | `valueindex.py` | quoted numbers in the question searched in the data |
| `--contract` | `contract.py` | final answer checked: numbers must come from code output; evidence built from code |

The loop is capped at the competition limits: at most 15 model calls and 12,000 generated tokens per question.

- **Model:** `openbmb/MiniCPM5-2B`, served with vLLM 0.33.0, thinking off, temperature 0.
- **Data access:** `packs.py` maps Source_IDs to files. `dossier.py` builds and caches per-file profiles.
- **Code execution:** `agent_code.py` runs the loop and `repl.py` / `repl_worker.py` provide the sandbox.

## Run

```bash
# 1. serve the model (one GPU, ~20 GB)
vllm serve openbmb/MiniCPM5-2B --served-model-name base2d --port 8291 --max-model-len 40960 --gpu-memory-utilization 0.9 --trust-remote-code
echo '{"url": "http://localhost:8291/v1", "model": "base2d"}' > runs/vllm/base2d.json

# 2. answer Test (resumable; one JSON record per question in runs/c4w_Test/rec/)
bash run_c4w.sh

# 3. write the submission, then cap it to Zindi's 256 KiB limit
python -I scripts/make_submission.py --run runs/c4w_Test --out subs/C4W.md
python -I scripts/finalize_sub.py subs/C4W.md subs/C4W_final.md --sample data/raw/SampleSubmission.md --test data/raw/Test.csv
```

Zindi files go in `data/raw/` (sources extracted to `data/raw/sources/`). Profiles and parsed caches go to `cache/`.

## Evaluation (no Test labels)

`scripts/judge_run.py` grades a run against a reference run with an LLM judge using the published rubric. `scripts/paired.py` compares two runs question by question.
`scripts/by_format.py` and `fail_map.py` break the differences down by file format. The reference and judge models are used only for evaluation; they never see training data built from Test.

## What we learned

- **File size limit.** Zindi's scorer fails any file over **256 KiB**. Every 276 to 750 KB file we uploaded gave "unexpected error during scoring", and the 248 KB one scored.
  `finalize_sub.py` shortens evidence claims first, then locators, then the answer cap, until the file is at most 250,000 bytes.
- **Noise.** Identical runs differ on about 90% of answers. The per-question paired sd is about 0.29, so on 600 questions a gain under about 0.025 is noise.
  None of our 14 harness levers was significant on its own.
- **csv/geojson.** These questions were the largest loss. About 41% of the misses were a wrong column or filter, 18% a missed documentation rule and 14% a misread question.
  About two thirds of the loss is on questions the model solves in some runs and fails in others.
- **Broken tools.** 22 answers say a tool failed: IFC helpers, rasterio functions, geometry indexing. 15 of them are buildings_energy.
- **Hedged answers.** The model often answers "cannot be determined" where a teammate's pipeline commits to a Yes/No verdict with the computed number.
