"""Ollama-compatible front for a vLLM OpenAI server, so Alex's src/llm.py (Ollama /api/chat) runs unchanged against any
HF model we serve with vLLM. Only the fields llm.py uses are mapped:
  /api/show  -> {"capabilities": [..., "thinking"?]}        (SHIM_THINK=1 when the model has a thinking mode)
  /api/chat  -> /v1/chat/completions: think -> chat_template_kwargs.enable_thinking, options.temperature/seed/num_predict,
                format ("json" or a JSON schema) -> response_format; reply {"message": {"content"}, "eval_count"}.
eval_count = completion tokens INCLUDING thinking, so the 12,000-token rule is still counted by llm.Budget.
usage: SHIM_VLLM_JSON=runs/vllm/q35_2b.json SHIM_PORT=11434 python ollama_shim.py
"""
import json
import os
import re
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CFG = json.load(open(os.environ["SHIM_VLLM_JSON"]))
URL, MODEL = CFG["url"].rstrip("/") + "/chat/completions", CFG["model"]
THINK = os.environ.get("SHIM_THINK", "0") == "1"
PORT = int(os.environ.get("SHIM_PORT", "11434"))
LOCK = threading.Lock(); STATS = {"calls": 0, "tokens": 0, "errors": 0}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith("/api/tags"):
            return self._send({"models": [{"name": MODEL}]})
        if self.path.startswith("/stats"):
            return self._send(STATS)
        self._send({"status": "ok"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if self.path.startswith("/api/show"):
            return self._send({"capabilities": ["completion"] + (["thinking"] if THINK else [])})
        if not self.path.startswith("/api/chat"):
            return self._send({"error": "unsupported"}, 404)
        o = body.get("options", {})
        req = {"model": MODEL, "messages": body["messages"], "temperature": o.get("temperature", 0), "seed": o.get("seed", 0),
               "max_tokens": int(o.get("num_predict", 3000)),
               "chat_template_kwargs": {"enable_thinking": bool(THINK and body.get("think"))}}
        f = body.get("format")
        if f == "json":
            req["response_format"] = {"type": "json_object"}
        elif isinstance(f, dict):
            req["response_format"] = {"type": "json_schema", "json_schema": {"name": "out", "schema": f}}
        try:
            r = urllib.request.Request(URL, json.dumps(req).encode(), {"Content-Type": "application/json"})
            with urllib.request.urlopen(r, timeout=900) as resp:
                out = json.load(resp)
        except Exception as e:
            with LOCK: STATS["errors"] += 1
            return self._send({"error": str(e)[:300]}, 500)
        msg = out["choices"][0]["message"]; text = msg.get("content") or ""
        text = re.sub(r"(?s)^.*?</think>\s*", "", text) if "</think>" in text else text   # a template that leaves the think block in content
        n = int(out.get("usage", {}).get("completion_tokens", 0))
        with LOCK: STATS["calls"] += 1; STATS["tokens"] += n
        self._send({"message": {"role": "assistant", "content": text, "thinking": msg.get("reasoning_content") or ""},
                    "eval_count": n, "done": True})


class Server(ThreadingHTTPServer):
    request_queue_size = 512      # 16 clients connecting at once overflowed the default backlog of 5 (connection reset)
    daemon_threads = True


Server(("127.0.0.1", PORT), H).serve_forever()
