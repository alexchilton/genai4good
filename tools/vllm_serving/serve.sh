#!/bin/bash
# Serve qwen2.5-3b-trim with vLLM so that answers do not depend on what else is in the batch, then put the
# Ollama-compatible shim in front of it so src/llm.py runs unchanged (OLLAMA_URL=http://127.0.0.1:$SHIM_PORT).
#   MODEL_DIR=<path to the trimmed HF checkpoint> ./tools/vllm_serving/serve.sh
# Measured 2026-11-10 (100 Test rows answered twice, 8 parallel shards, one server): default vLLM settings changed
# 39 of 100 answers between the two runs; with VLLM_BATCH_INVARIANT=1 and prefix caching off, 0 of 100 changed.
set -e
MODEL_DIR=${MODEL_DIR:?path to the qwen2.5-3b-trim checkpoint}
PORT=${PORT:-8000}; SHIM_PORT=${SHIM_PORT:-11434}; TAG=${TAG:-qwen2.5-3b-trim}
export VLLM_BATCH_INVARIANT=1 VLLM_NO_USAGE_STATS=1
vllm serve "$MODEL_DIR" --served-model-name "$TAG" --port "$PORT" --max-model-len 16384 --seed 0 \
  --no-enable-prefix-caching --limit-mm-per-prompt '{"image":0,"video":0}' &
VLLM=$!
until curl -s "http://127.0.0.1:$PORT/v1/models" | grep -q "$TAG"; do sleep 5; kill -0 $VLLM; done
echo "{\"url\": \"http://127.0.0.1:$PORT/v1\", \"model\": \"$TAG\"}" > /tmp/vllm_$TAG.json
SHIM_VLLM_JSON=/tmp/vllm_$TAG.json SHIM_PORT=$SHIM_PORT python "$(dirname "$0")/ollama_shim.py"
