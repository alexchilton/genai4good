"""Run pytest-style test functions without pytest: supplies tmp_path and a monkeypatch with undo."""
import importlib, inspect, os, sys, tempfile, traceback
from pathlib import Path
os.environ["LLM_OFFLINE"] = "1"                 # src/llm.py: no model server is asked at import
root = Path(sys.argv[1]); sys.path[:0] = [str(root / "tests"), str(root / "src")]
class MP:
    def __init__(s): s.undo = []
    def setattr(s, obj, name, val=None, raising=True):
        if isinstance(obj, str):
            mod, name, val = obj.rsplit(".", 1)[0], obj.rsplit(".", 1)[1], name; obj = importlib.import_module(mod)
        s.undo.append((obj, name, getattr(obj, name))); setattr(obj, name, val)
    def setitem(s, d, k, v): s.undo.append((d, k, d.get(k), "item")); d[k] = v
    def setenv(s, k, v):
        import os; s.setitem(os.environ, k, v)
    def chdir(s, p):
        import os; s.undo.append((os, "_cwd", os.getcwd(), "cwd")); os.chdir(p)
    def close(s):
        for u in reversed(s.undo):
            if len(u) == 4 and u[3] == "item": u[0].__setitem__(u[1], u[2]) if u[2] is not None else u[0].pop(u[1], None)
            elif len(u) == 4: __import__("os").chdir(u[2])
            else: setattr(*u)
tot = bad = 0
for f in sorted((root / "tests").glob("test_*.py")):
    try: mod = importlib.import_module(f.stem)
    except Exception: tot += 1; bad += 1; print("FAIL", f.stem, "(import)"); traceback.print_exc(limit=3); continue
    for n, fn in inspect.getmembers(mod, inspect.isfunction):
        if not n.startswith("test_") or fn.__module__ != mod.__name__: continue
        mp = MP(); kw = {}
        for a in inspect.signature(fn).parameters:
            kw[a] = Path(tempfile.mkdtemp()) if a == "tmp_path" else mp if a == "monkeypatch" else None
        tot += 1
        try: fn(**kw)
        except Exception: bad += 1; print("FAIL", f.stem, n); traceback.print_exc(limit=3)
        finally: mp.close()
print(f"{tot - bad} of {tot} pass")
