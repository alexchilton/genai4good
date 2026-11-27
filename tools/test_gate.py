"""Candidate gate: run the test suite (tools/runtests.py) on a code copy and pass only when every failure is a known
one (tests/known_failures.txt). The run scripts call it before a full Test run; a run whose gate fails still runs,
but its submission is not finalized.

usage: python tools/test_gate.py ROOT     -> prints 'TEST_GATE pass|FAIL ...', exit 0 / 1"""
import subprocess
import sys
from pathlib import Path


def main(root):
    root = Path(root).resolve()
    p = subprocess.run([sys.executable, str(root / "tools/runtests.py"), str(root)], capture_output=True, text=True,
                       timeout=1800)
    fails = {l[5:].strip() for l in p.stdout.splitlines() if l.startswith("FAIL ")}
    kf = root / "tests/known_failures.txt"
    known = {l.strip() for l in kf.read_text().splitlines() if l.strip() and not l.startswith("#")} if kf.exists() else set()
    tail = (p.stdout.strip().splitlines() or ["no output"])[-1]
    new = sorted(fails - known)
    ok = p.returncode == 0 and not new and tail.endswith("pass")
    print(f"TEST_GATE {'pass' if ok else 'FAIL'}: {tail}; {len(fails & known)} known failures"
          + (f"; NEW: {new}" if new else "") + ("" if p.returncode == 0 else f"; runner exit {p.returncode}"))
    if not ok and not new:
        print(p.stderr[-2000:])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
