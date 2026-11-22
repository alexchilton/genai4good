# Prior table and document QA competitions with small models (2026-11-22)

Label rule: READ = I opened the page or PDF this session. UNVERIFIED = snippet only.

## SemEval-2025 Task 8, DataBench (QA over tables), AILS-NTUA

- URL: https://arxiv.org/html/2503.00435v2
- Code: https://github.com/andrewevag/SemEval2025-Task8-TQA (link taken from the paper, repo itself not opened).
- READ (paper).
- What won: first in both subtasks in the proprietary-model category (Claude 3.5 Sonnet, 85.63% DataBench, 87.93% Lite).
- Small models in the same pipeline: Llama 3.1 8B 65.13% / 67.82%, Qwen2.5-Coder 7B 65.33% / 68.20%, baseline 26%. Small-model predictions were not submitted, so they are not on the official board.
- Mechanism 1: Python computes the answer. The LLM writes a pandas function, the interpreter runs it. This is our architecture.
- Mechanism 2: two-step prompt (name the columns and answer type first, then write code with reasoning comments), nine exemplars, five sample rows, temperature 0.
- Mechanism 3: error-fixing loop. On a failure or a timeout the model sees the faulty code and the error message and rewrites it, up to three attempts for models of 70B or less. Average gain 2.4%. Small models fixed at most about 30% of their errors.
- Fit to us: the paper shows a 7-8B model loses about 20 points to a frontier model on this recipe, so the 3B writer must not generate code. Our split (Python facts, model writes text) avoids that.
- The exemplar plus sample-rows prompt is a possible way to give the 3B model the column meaning. HYPOTHESIS.

## SemEval-2025 Task 8, ITUNLP

- URL: https://aclanthology.org/2025.semeval-1.198
- READ (abstract page). Zero-shot pandas code generation with open LLMs; 8th in Subtask I and 6th in Subtask II among 30 open-source systems that beat the baseline.
- The page does not mention self-correction or voting, and gives no code link.
- Search snippet claims SBU-NLP used self-correction and multi-LLM majority voting. UNVERIFIED, I did not open that paper.

## ScottyPoseidon, SemEval-2025 Task 8

- URL: https://aclanthology.org/2025.semeval-1.285
- UNVERIFIED (snippet only): first among small open-source models, 73.18% / 73.75%, zero-shot pandas code. Base model not captured.

## Zindi RAG for public services (AIntuition / ITU), 2024

- URL: https://zindi.africa/competitions/retrieval-augmented-generation-rag-for-public-services-and-administration-tasks
- UNVERIFIED (snippet only). Llama2 7B, modular design, top-5 retrieved chunks submitted, 10% of the score for documentation. I found no winner write-up.
- Fit to us: the idea of submitting the retrieved chunks as evidence matches our judged "evidence" criterion. HYPOTHESIS.

## Not found

- No Kaggle or Zindi competition with GTFS or GeoJSON QA and a 3B model.
- No winner write-up for the Zindi RAG challenge.
