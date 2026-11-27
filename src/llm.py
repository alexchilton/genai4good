"""The one generative model: Ollama chat with the per-question budget (challenge rule: at most 15 model calls and 12,000
generated tokens per question, counted here and enforced)."""
import json
import os
import urllib.request

OLLAMA = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/chat"   # several runs can share a node
MODEL = os.getenv("MUNICIPAL_QA_MODEL", "qwen2.5-3b-trim")   # the one generative model: qwen2.5:3b with 45,763 non-Latin tokens cut to 2.99B parameters (tools/vocab_trim)
MAX_CALLS, MAX_TOKENS, CODE_TRIES = 15, 12000, 6
THINK = True                                    # code calls think (Train 2026-11-06: off scored 0/8, on 2/8); guide and answer calls do not


class Budget:
    def __init__(self):
        self.calls = self.tokens = 0

    def ok(self):
        return self.calls < MAX_CALLS and self.tokens < MAX_TOKENS


def _can_think():
    """Whether the model has a thinking mode (Ollama's capabilities); a model without one gets no think flag.
    LLM_OFFLINE=1 (tools/runtests.py): no server to ask, no thinking."""
    if os.getenv("LLM_OFFLINE") == "1":
        return False
    req = urllib.request.Request(OLLAMA.replace("/api/chat", "/api/show"), json.dumps({"model": MODEL}).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return "thinking" in json.load(r).get("capabilities", [])


CAN_THINK = _can_think()


RETRIES, RETRY_WAIT = 2, 5.0


def _post(data, retries=None, wait=None):
    """POST to the model server, retried on a refused connection, a timeout or a 5xx. A failed request generated no
    tokens and is not counted as a call (the caller counts only the one that answers); a 4xx is not retried."""
    import time
    import urllib.error
    retries = RETRIES if retries is None else retries
    wait = RETRY_WAIT if wait is None else wait
    for k in range(retries + 1):
        try:
            req = urllib.request.Request(OLLAMA, data, {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=600) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code < 500 or k == retries:
                raise
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            if k == retries:
                raise
        time.sleep(wait * (k + 1))


def chat(messages, budget, max_new=3000, think=None, fmt=None, temperature=0, seed=0):
    max_new = max(1, min(max_new, MAX_TOKENS - budget.tokens))
    body = {"model": MODEL, "messages": messages, "think": CAN_THINK and (THINK if think is None else think), "stream": False,
            "options": {"temperature": temperature, "seed": seed, "num_ctx": 16384, "num_predict": max_new}}
    if fmt is not None:
        body["format"] = fmt
    out = _post(json.dumps(body).encode())
    budget.calls += 1
    budget.tokens += int(out.get("eval_count", 0))
    if TRACE:                                   # tools/run_packs.py: every call of a row, for distilling the pipeline
        with open(TRACE, "a", encoding="utf-8") as f:
            f.write(json.dumps({"row": ROW, "call": budget.calls, "messages": messages, "think": body["think"],
                                "format": fmt, "max_new": max_new, "response": out["message"]["content"],
                                "thinking": out["message"].get("thinking", ""), "tokens": int(out.get("eval_count", 0))},
                               ensure_ascii=False) + "\n")
    return out["message"]["content"]


TRACE = os.getenv("LLM_TRACE")                  # path of a JSONL trace of every call (off unless set)
ROW = None                                      # the ID of the row being answered, set by the caller when tracing
