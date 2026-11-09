"""Model clients with one interface: chat_full(messages, max_tokens, temperature) -> (text, usage).

- Teacher (DeepSeek V4.1 Flash on Featherless, key rotation): g4g.teacher.Teacher
- Local OpenAI-compatible server (vLLM) for the <= 3B candidate: OpenAIChat(base_url, model)
"""
from __future__ import annotations

import json
import urllib.request


class OpenAIChat:
    def __init__(self, base_url: str, model: str, timeout: float = 600, extra: dict | None = None):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model, self.timeout, self.extra = model, timeout, extra or {}
        self.usage = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0}

    def chat_full(self, messages, max_tokens=2048, temperature=0.0, **extra):
        body = {"model": self.model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature,
                **self.extra, **extra}
        req = urllib.request.Request(self.url, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            out = json.loads(r.read())
        u = out.get("usage") or {}
        self.usage["calls"] += 1
        self.usage["prompt_tokens"] += u.get("prompt_tokens", 0)
        self.usage["completion_tokens"] += u.get("completion_tokens", 0)
        return out["choices"][0]["message"].get("content") or "", u

    def chat(self, messages, max_tokens=2048, temperature=0.0, **extra):
        return self.chat_full(messages, max_tokens, temperature, **extra)[0]


def make(spec: str):
    """'teacher' or 'vllm:<base_url>|<model>'."""
    if spec == "teacher":
        from g4g.teacher import Teacher
        return Teacher()
    if spec.startswith("fl:"):          # any Featherless-hosted open model, e.g. fl:Qwen/Qwen3.5-2B[|nothink]
        from g4g.teacher import Teacher
        name, _, flag = spec[3:].partition("|")
        t = Teacher(model=name)
        if flag == "nothink":
            t.extra = {"chat_template_kwargs": {"enable_thinking": False}}
        return t
    if spec.startswith("vllm:"):          # vllm:<base_url>|<served model name>[|nothink]
        parts = spec[5:].split("|")
        extra = {"chat_template_kwargs": {"enable_thinking": False}} if "nothink" in parts[2:] else {}
        return OpenAIChat(parts[0], parts[1], extra=extra)
    if spec.startswith("vllmfile:"):      # vllmfile:<endpoint json written by the GPU task>[|nothink]
        path, *flags = spec[9:].split("|")
        ep = json.load(open(path))
        extra = {"chat_template_kwargs": {"enable_thinking": False}} if "nothink" in flags else {}
        return OpenAIChat(ep["url"], ep["model"], extra=extra)
    raise ValueError(spec)
