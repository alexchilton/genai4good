# Deterministic vLLM serving (alternative to Ollama)

The pipeline talks to Ollama's `/api/chat` (`src/llm.py`). On a GPU cluster we serve the same model, `qwen2.5-3b-trim`, with vLLM and put `ollama_shim.py` in front of it; the shim maps temperature, seed, `num_predict` and JSON-schema `format` onto vLLM's OpenAI endpoint and reports completion tokens, so `llm.Budget` still counts the 12,000-token limit.

**Determinism.** With vLLM's defaults the answer to a question depends on which other requests share its batch: different batch shapes change the floating-point reduction order, one greedy token flips, and the rest of the answer follows. Prefix caching does the same through reused KV blocks. Two runs of the same 100 Test rows (8 shards in parallel against one server) gave:

| vLLM settings | answers that differ between the two runs | fact dicts that differ |
|---|---|---|
| defaults (prefix caching on) | 39 of 100 | 16 of 100 |
| `VLLM_BATCH_INVARIANT=1`, `--no-enable-prefix-caching` | **0 of 100** | 0 of 100 |

Python's hash seed does not matter: the code-only facts (fact modules and text facts) were identical for all 100 rows under `PYTHONHASHSEED=1` and `=2`. The invariant mode costs about half the throughput.

    MODEL_DIR=/path/to/q25_3b_vt ./tools/vllm_serving/serve.sh      # vLLM 0.33.0 on port 8000, the shim on 11434
    OLLAMA_URL=http://127.0.0.1:11434 MUNICIPAL_QA_MODEL=qwen2.5-3b-trim .venv/bin/python -u src/make_submission.py --tag repro

Answers from vLLM and from Ollama are not token-identical (different kernels); each runtime is reproducible on its own.
