"""Teacher client: DeepSeek V4.1 Flash (1017) on Featherless, with automatic key rotation.

Keys are read from zindigenai4good/.env (FEATHERLESS_API_KEY, FEATHERLESS_API_KEY_V2..V5) or the environment; values are
never printed or logged. A key is benched for the rest of the process on budget/auth errors (401/402/403 or a body that
mentions credit/budget/quota/balance) and for a cool-down on rate limits (429) or overload (5xx); the call moves to the
next key. Raises AllKeysExhausted when no key can serve.

Use only for Train / synthetic / judge work. Never send outputs made from Test material into training data.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

MODEL = os.environ.get("G4G_TEACHER_MODEL", "deepseek-ai/DeepSeek-V4.1-Flash-1017")
URL = "https://api.featherless.ai/v1/chat/completions"
ENV = Path(__file__).resolve().parents[2] / ".env"
KEY_NAMES = ["FEATHERLESS_API_KEY"] + [f"FEATHERLESS_API_KEY_V{i}" for i in range(2, 10)]
BUDGET_WORDS = re.compile(r"credit|budget|quota|balance|insufficient|payment|limit exceeded|plan", re.I)


class AllKeysExhausted(RuntimeError):
    pass


def _env_vals() -> dict:
    vals = {}
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8", errors="replace").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip().strip('"').strip("'")
    vals.update({k: os.environ[k] for k in KEY_NAMES + ["DEEPSEEK_API_KEY"] if os.environ.get(k)})
    return vals


def _load_keys() -> list[tuple[str, str]]:
    vals = _env_vals()
    return [(k, vals[k]) for k in KEY_NAMES if vals.get(k)]


# Official DeepSeek API (used instead of Featherless when DEEPSEEK_API_KEY is set). 'deepseek-flash' is served by
# DeepSeek-V4.1-Flash-1017 = the same teacher/judge model. USD per 1M tokens (api-docs.deepseek.com, 6 Nov 2026):
# peak = 01:00-04:00 and 06:00-10:00 UTC Mon-Fri; every other hour (and weekends) is off-peak at half price.
DS_URL = "https://api.deepseek.com/chat/completions"
DS_MODEL = "deepseek-flash"
DS_PEAK = {"hit": 0.006, "miss": 0.30, "out": 1.20}


def ds_peak(t: float | None = None) -> bool:
    g = time.gmtime(time.time() if t is None else t)
    return g.tm_wday < 5 and (1 <= g.tm_hour < 4 or 6 <= g.tm_hour < 10)


def ds_cost(u: dict, peak: bool) -> float:
    f = 1.0 if peak else 0.5
    hit = u.get("prompt_cache_hit_tokens", 0)
    miss = u.get("prompt_cache_miss_tokens", max(0, u.get("prompt_tokens", 0) - hit))
    return f * (hit * DS_PEAK["hit"] + miss * DS_PEAK["miss"] + u.get("completion_tokens", 0) * DS_PEAK["out"]) / 1e6


class Teacher:
    def __init__(self, model: str = MODEL, timeout: float = 300):
        self.model, self.timeout = model, timeout
        self.extra: dict = {}
        self.url = URL
        ds = _env_vals().get("DEEPSEEK_API_KEY")
        self.official = bool(ds) and os.environ.get("G4G_TEACHER_PROVIDER", "deepseek") == "deepseek"
        if self.official:                     # same model, official endpoint, pay per token
            self.url, self.model = DS_URL, DS_MODEL
            self.keys = [("DEEPSEEK_API_KEY", ds)]
            # wait out peak hours (half price off-peak) unless G4G_ALLOW_PEAK=1
            self.offpeak_only = os.environ.get("G4G_ALLOW_PEAK", "0") != "1"
            # default NON-thinking (6x cheaper; r=0.947 vs the old thinking judge on 100 answers). G4G_THINKING=enabled
            # turns reasoning on (teacher agent work that needs it).
            self.extra["thinking"] = {"type": os.environ.get("G4G_THINKING", "disabled")}
        else:
            self.keys = _load_keys()
            self.offpeak_only = False
        if not self.keys:
            raise AllKeysExhausted(f"no Featherless keys found in {ENV} or the environment")
        self.dead: set[str] = set()            # benched for this process (budget / auth)
        self.cool: dict[str, float] = {}       # name -> time when usable again
        self.i = 0
        self.lock = threading.Lock()
        self.usage = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "rotations": 0, "cost": 0.0}

    def _next_key(self) -> tuple[str, str]:
        with self.lock:
            n = len(self.keys)
            for _ in range(2 * n):
                name, key = self.keys[self.i % n]
                self.i += 1
                if name in self.dead:
                    continue
                if self.cool.get(name, 0) > time.time():
                    continue
                return name, key
            live = [k for k, _ in self.keys if k not in self.dead]
            if not live:
                raise AllKeysExhausted("every key is out of budget or rejected")
            wait = min(self.cool.get(k, 0) for k in live) - time.time()
        time.sleep(max(1.0, wait))
        return self._next_key()

    def chat(self, messages: list[dict], max_tokens: int = 2048, temperature: float = 0.0, **extra) -> str:
        return self.chat_full(messages, max_tokens, temperature, **extra)[0]

    def chat_full(self, messages: list[dict], max_tokens: int = 2048, temperature: float = 0.0, **extra):
        """Returns (content, usage dict)."""
        body = {"model": self.model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature, **self.extra, **extra}
        data = json.dumps(body).encode()
        while self.offpeak_only and ds_peak():
            time.sleep(60)
        if self.official and self.usage["cost"] >= float(os.environ.get("G4G_BUDGET_USD", "2.0")):
            raise AllKeysExhausted(f"budget cap reached (${self.usage['cost']:.2f}; raise G4G_BUDGET_USD to continue)")
        for attempt in range(4 * max(1, len(self.keys))):
            name, key = self._next_key()
            req = urllib.request.Request(self.url, data=data, headers={
                "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    out = json.loads(r.read())
                if "choices" not in out:
                    err = json.dumps(out)[:400]
                    if any(w in err for w in ("capacity", "overloaded", "try again", "server_error", "unexpected error", "timeout")):
                        time.sleep(min(60, 10 * (attempt + 1)))
                        continue
                    raise RuntimeError(f"teacher reply without choices: {err}")
                u = out.get("usage") or {}
                with self.lock:
                    self.usage["calls"] += 1
                    self.usage["prompt_tokens"] += u.get("prompt_tokens", 0)
                    self.usage["completion_tokens"] += u.get("completion_tokens", 0)
                    self.usage["cost"] += ds_cost(u, ds_peak()) if self.official else float(u.get("cost") or 0)
                return out["choices"][0]["message"].get("content") or "", u
            except urllib.error.HTTPError as e:
                msg = e.read().decode("utf-8", "replace")[:300]
                with self.lock:
                    self.usage["rotations"] += 1
                    if e.code in (401, 402, 403) or (e.code == 400 and BUDGET_WORDS.search(msg)):
                        self.dead.add(name)
                    elif e.code == 429 or e.code >= 500:
                        self.cool[name] = time.time() + min(60, 5 * (attempt + 1))
                    else:
                        raise RuntimeError(f"teacher HTTP {e.code}: {msg}") from None
            except (urllib.error.URLError, TimeoutError):
                with self.lock:
                    self.cool[name] = time.time() + 10
        raise AllKeysExhausted("retries exhausted")

    def status(self) -> dict:
        return {"keys": len(self.keys), "benched": sorted(self.dead), **self.usage}


if __name__ == "__main__":
    t = Teacher()
    print(t.chat([{"role": "user", "content": "Reply with exactly: OK"}], max_tokens=8))
    print(t.status())
