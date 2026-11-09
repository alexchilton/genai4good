"""Parent side of the persistent sandbox. One worker process per question; restarts on timeout or crash."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from pathlib import Path

WORKER = Path(__file__).with_name("repl_worker.py")


class Repl:
    def __init__(self, boot_file: str, cwd: str, timeout: float = 180, mem_gb: int = 16, max_out: int = 8000):
        self.boot, self.cwd, self.timeout, self.mem_gb, self.max_out = boot_file, cwd, timeout, mem_gb, max_out
        self.p = None
        self._start()

    def _start(self):
        env = dict(os.environ, G4G_REPL_BOOT=self.boot, G4G_MEM_GB=str(self.mem_gb), OMP_NUM_THREADS="2",
                   OPENBLAS_NUM_THREADS="2", MKL_NUM_THREADS="2", PYTHONIOENCODING="utf-8")
        self.p = subprocess.Popen([sys.executable, "-I", str(WORKER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=open(os.path.join(self.cwd, "worker.err"), "a"), cwd=self.cwd, env=env, text=True, encoding="utf-8",
                                  bufsize=1)
        line = self._read(120)
        if line is None:
            raise RuntimeError("repl worker failed to boot")

    def _read(self, timeout):
        box = []
        t = threading.Thread(target=lambda: box.append(self.p.stdout.readline()), daemon=True)
        t.start(); t.join(timeout)
        return box[0] if box and box[0] else None

    def run(self, code: str) -> str:
        if self.p.poll() is not None:
            self._start()
        try:
            self.p.stdin.write(json.dumps({"code": code}) + "\n"); self.p.stdin.flush()
        except Exception:
            self._start()
            return "ERROR: worker died; state was reset. Re-run your setup code."
        line = self._read(self.timeout)
        if line is None:
            self.kill(); self._start()
            return f"TIMEOUT after {self.timeout:.0f}s: the worker was restarted and ALL variables were lost."
        try:
            r = json.loads(line)
        except Exception:
            return "ERROR: unreadable worker reply"
        out = r.get("out", "") + (("\n" + r["err"]) if r.get("err") else "")
        if len(out) > self.max_out:
            out = out[: self.max_out // 2] + f"\n... [{len(out) - self.max_out} chars cut] ...\n" + out[-self.max_out // 2:]
        return out or "(no output)"

    def kill(self):
        try:
            self.p.kill(); self.p.wait(5)
        except Exception:
            pass
