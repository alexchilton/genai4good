"""Code agent: the model computes what the fact modules did not, by writing Python against the cited files.

The fixed fact modules were written for the Test files; on new packs they miss most asks (27B inside the h12 pipeline:
0.278 on the 322 invented-pack rows, its answers saying "the facts do not hold X"). Here the model sees one card per
file (catalog.card + catalog.profile), the helper API (tools.API_DOC) and the facts the pipeline already found, writes
one python block per turn, reads its printed output, and ends with FINAL lines: '<what> = <value> [<file>, <locator>]'.
Those lines go into the numbered facts, so the writer and every guard downstream work as before.

Harness rules (audit 2026-11-26, docs/harness_audit_2026-11-26.md):
- Values are executed, not typed: a FINAL number must appear in what this row's code printed, in the facts the
  pipeline gave the agent, or in the question. Unbacked lines get one retry turn, then are dropped. A value passed to
  final(what, value, unit, file, locator) inside the code is taken from the namespace as it is.
- Malformed replies are repaired locally (an unterminated fence, bare code, 'Final:'), not with a model call.
- Errors carry deterministic hints (close column names for a KeyError, defined names for a NameError).
- Old outputs are shortened only when the conversation would overflow the server's context.
- The code runs in a per-row worker process (forkserver): a mutated cache, module or cwd dies with the row, and a
  stuck C call is killed by the parent. Inside it numpy/random are seeded, today's date is frozen, and the string hash
  seed is fixed, so a rerun prints the same thing.

The namespace persists between turns (a notebook). Calls and tokens come out of the question's Budget (15 / 12,000),
and the agent leaves RESERVE_CALLS / RESERVE_TOKENS for the writer. On only when CODE_AGENT=1 (A/B).
"""
import contextlib
import difflib
import io
import os
import re
import signal
import traceback

import catalog
import tools


def chat(*a, **k):
    """llm.chat, imported on first use: the sandbox worker imports this module and must not probe the model server."""
    from llm import chat as c
    return c(*a, **k)


ON = os.getenv("CODE_AGENT", "0") == "1"
MAX_STEPS = int(os.getenv("CODE_AGENT_STEPS", "6"))
RESERVE_CALLS, RESERVE_TOKENS = 4, 2500
STEP_TOKENS = 900
TEMP = float(os.getenv("CODE_AGENT_TEMP", "0"))   # >0 only for teacher sampling (several attempts per training row)
SEED = int(os.getenv("CODE_AGENT_SEED", "0"))
OUT_CHARS = 2000
CARD_CHARS = int(os.getenv("CODE_AGENT_CARD_CHARS", "20000"))   # all cards together (was 14000 before the profiles)
PROFILE = os.getenv("CODE_AGENT_PROFILE", "1") == "1"         # catalog.profile under each card
SANDBOX = os.getenv("CODE_AGENT_SANDBOX", "1") == "1"         # per-row worker process; 0 = exec in this process
VERIFY = os.getenv("CODE_AGENT_VERIFY", "1") == "1"           # FINAL numbers must be backed by printed output
FINALFN_DOC = os.getenv("CODE_AGENT_FINALFN", "0") == "1"     # tell the model about final(); off for models trained without it
NUM_CTX = 16384                                               # llm.chat's num_ctx
TIMEOUT = 90
TODAY = (2026, 1, 1)                                          # date.today() / datetime.now() inside the agent's code

SYS = """You are a careful data analyst. You answer a question about the data files listed below by running Python.

""" + tools.API_DOC + """
  path(sid) -> the file's path, for formats without a helper: sqlite3.connect(str(path(sid))) (list tables with
    SELECT name FROM sqlite_master), laspy.read(path(sid)) (point clouds), rasterio.open(path(sid)) (GeoTIFF),
    ifcopenshell.open(str(path(sid))) (IFC); also importable: sqlite3, laspy, rasterio, ifcopenshell, pyproj,
    networkx, json, re.
F maps each file name to its source ID, e.g. F["trees.geojson"] == "SRC_...".

How to work:
- Each turn, reply with exactly ONE ```python``` block and nothing else. It runs in a persistent namespace; print()
  only what you need to see (short: counts, a few rows, the final numbers). You then get the printed output.
- First read the guide / notes / codebook files (text(sid)) when present: they define filters, exclusions, sentinel
  values (e.g. -999, blank, [z]), units, snapshot dates and how to count. Apply them.
- Compute every number with code from the files. Never type a value from memory or estimate.
- Check what you compute: number of rows matched, units, the scope the question asks for (area, period, status).
- When you have everything the question asks for, reply with FINAL: followed by one line per result:
  FINAL:
  <what it is> = <value with unit> [<file name>, <locator: sheet/cell, column=value, feature id, page>]
  Give every part the question asks (counts, totals, shares, the yes/no verdict with its reason).
  If a part cannot be computed from the files, write: <what> = not available [<file>, <why>].
"""
FINALFN_SYS = """- Instead of typing FINAL lines you may end with code that calls final(what, value, unit="", file="",
  locator="") once per result; the values are then taken exactly as your code computed them.
"""

GATE = os.getenv("CODE_AGENT_GATE", "")       # "missing": run only when the fact modules found no answering value


def wanted(lines):
    """A 3B agent's facts override right module facts (t3b_ag2b: dev_synth 0.977 -> 0.635), so with GATE=missing
    the agent runs only where the modules came up empty."""
    if GATE not in ("missing", "refusal"):
        return True
    return not lines or any("No computed value answers" in l for l in lines)


def retry_after(answer):
    """GATE=refusal: the modules' lines were not empty but did not answer (wrong scope on unseen files: mcpm_ag1 packs
    0.408 ungated vs 0.265 gated). The writer's own refusal is the signal; a row it answered keeps the modules' answer."""
    if GATE != "refusal":
        return False
    from writer import REFUSE
    return bool(REFUSE.search(answer or ""))


CODE = re.compile(r"```(?:python|py)?[ \t]*\n(.*?)```", re.S)
OPEN_FENCE = re.compile(r"```(?:python|py)?[ \t]*\n(.*)$", re.S)          # the reply ended before the closing fence
CODE_START = re.compile(r"^(?:import |from \w|print\(|for |with |def |if |[A-Za-z_][\w\[\]\"'.]*\s*=[^=])")
FINAL_MARK = re.compile(r"^[ \t]*\**[ \t]*FINAL[ \t]*\**[ \t]*:|^[ \t]*Final[ \t]*:", re.M)


def _cards(sids, m):
    out, per = [], max(600, CARD_CHARS // max(len(sids), 1))
    for s in sids:
        try:
            c = catalog.card(s, m)
            if PROFILE:
                p = catalog.profile(s, m)
                c += ("\n" + p) if p else ""
            out.append(c[:per])
        except Exception as e:
            out.append(f"[{s}] card failed: {type(e).__name__}")
    return "\n\n".join(out)


# ---------------------------------------------------------------------------------------------------------- executor

def _freeze_and_seed(freeze=True):
    """Same output on every rerun: seeded generators, a fixed 'today', no wall clock in what the model computes.
    freeze=False (exec in the pipeline's own process) seeds only: the pipeline's own dates stay real."""
    import datetime as dt
    import random
    import numpy as np
    random.seed(0); np.random.seed(0)
    if not freeze or getattr(dt.datetime, "_frozen", False):
        return
    y, mo, d = TODAY

    class FrozenDateTime(dt.datetime):
        _frozen = True

        @classmethod
        def now(cls, tz=None):
            return cls(y, mo, d, tzinfo=tz)

        @classmethod
        def today(cls):
            return cls(y, mo, d)

        @classmethod
        def utcnow(cls):
            return cls(y, mo, d)

    class FrozenDate(dt.date):
        @classmethod
        def today(cls):
            return cls(y, mo, d)
    dt.datetime, dt.date = FrozenDateTime, FrozenDate


def _namespace(sids):
    import datetime
    import numpy as np
    import pandas as pd
    import json
    import math
    import sqlite3
    g = {"np": np, "pd": pd, "datetime": datetime, "json": json, "math": math, "re": re, "sqlite3": sqlite3,
         "__name__": "agent", "__finals__": []}
    for k in ("name", "cell", "cells", "find_cells", "table", "vector", "layers", "pdf_pages", "docx_paragraphs",
              "docx_tables", "text", "zip_table", "load_json", "path"):
        if hasattr(tools, k):
            g[k] = getattr(tools, k)
    try:
        import geopandas as gpd
        import shapely
        g.update(gpd=gpd, shapely=shapely)
    except Exception:
        pass
    F = {}
    for s in sids:
        try:
            F[tools.name(s)] = s
        except Exception:
            pass
    g["F"] = F

    def final(what, value, unit="", file="", locator=""):
        g["__finals__"].append((str(what), _fmt(value), str(unit or ""), str(file or ""), str(locator or "")))
    g["final"] = final
    return g


def _fmt(v):
    """A computed value as the fact text prints it: integers plain, floats to 6 decimals without trailing zeros."""
    try:
        import numpy as np
        if isinstance(v, np.generic):
            v = v.item()
    except Exception:
        pass
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        return str(int(v))
    if isinstance(v, float):
        return f"{v:.6f}".rstrip("0").rstrip(".")
    return str(v)


def _hint(e, g):
    """Deterministic help for the errors a small model loops on, so it does not spend a turn discovering names."""
    import pandas as pd
    if isinstance(e, KeyError) and e.args:
        key = str(e.args[0])
        names = []
        for k, v in list(g.items()):
            if k.startswith("_"):
                continue
            if isinstance(v, pd.DataFrame):
                names += [str(c) for c in v.columns]
            elif isinstance(v, dict) and v is not g and len(v) < 500:
                names += [str(k) for k in v]
        names = list(dict.fromkeys(names))
        close = difflib.get_close_matches(key, names, n=6, cutoff=0.5)
        if close:
            return f"HINT: there is no key {key!r}; close names: {close}"
        if names:
            return f"HINT: there is no key {key!r}; available: {names[:40]}"
    if isinstance(e, NameError):
        mine = [k for k, v in g.items() if not k.startswith("_") and not callable(v) and type(v).__name__ != "module"]
        return f"HINT: names defined so far: {mine[:40]}"
    return ""


def _exec(code, g, timeout=None):
    """Run one block in namespace g -> (printed output with any error, [final() records]). timeout=None: no alarm
    (the worker's parent enforces it)."""
    buf = io.StringIO()
    n0 = len(g.setdefault("__finals__", []))
    old = None
    if timeout and hasattr(signal, "SIGALRM"):
        def alarm(*_):
            raise TimeoutError(f"code ran longer than {timeout}s")
        old = signal.signal(signal.SIGALRM, alarm); signal.alarm(timeout)
    try:
        with contextlib.redirect_stdout(buf):
            exec(compile(code, "<agent>", "exec"), g)
        err = ""
    except BaseException as e:                  # the model's code may raise anything, SystemExit included
        tb = traceback.format_exception(type(e), e, e.__traceback__)
        err = "ERROR: " + "".join(tb[-3:])[-800:]
        h = _hint(e, g)
        err += ("\n" + h) if h else ""
    finally:
        if old is not None:
            signal.alarm(0); signal.signal(signal.SIGALRM, old)
    out = buf.getvalue()
    if len(out) > OUT_CHARS:
        out = out[:OUT_CHARS] + f"\n... ({len(out) - OUT_CHARS} more characters cut; print less)"
    return (out + ("\n" + err if err else "")).strip() or "(no output: print what you need)", list(g["__finals__"][n0:])


def _worker(conn, sids):
    """Child process: one namespace for one row; reads code, answers (output, finals); exits on None."""
    _freeze_and_seed()
    g = _namespace(sids)
    while True:
        code = conn.recv()
        if code is None:
            break
        try:
            conn.send(_exec(code, g))
        except Exception as e:                  # an unpicklable output: say so, keep the notebook
            conn.send((f"ERROR: the output could not be returned ({type(e).__name__})", []))


class Notebook:
    """The agent's persistent namespace. Sandboxed: a fresh interpreter per row (`python codeagent.py --worker`, talking
    over a socketpair; killed on timeout, then restarted with an empty namespace). Not multiprocessing: its spawn and
    forkserver children re-import the parent's main script, and the run scripts have no __main__ guard (every agent
    row would rerun its shard). Not sandboxed (CODE_AGENT_SANDBOX=0, or no pass_fds on Windows): exec here."""

    def __init__(self, sids, sandbox=None, timeout=TIMEOUT):
        self.sids, self.timeout = list(sids), timeout
        self.sandbox = SANDBOX if sandbox is None else sandbox
        self.proc = self.conn = None
        self.g = None
        if self.sandbox:
            try:
                self._start()
            except Exception:
                self.sandbox = False
        if not self.sandbox:
            _freeze_and_seed(freeze=False)
            self.g = _namespace(self.sids)

    def _start(self):
        import json
        import socket
        import subprocess
        import sys
        from multiprocessing.connection import Connection
        if sys.platform == "win32":
            raise OSError("no pass_fds on Windows")
        mine, theirs = socket.socketpair()
        env = dict(os.environ, PYTHONHASHSEED="0")   # fixed str/set hash order in the worker
        self.proc = subprocess.Popen([sys.executable, os.path.abspath(__file__), "--worker", str(theirs.fileno()),
                                      json.dumps(self.sids)], pass_fds=[theirs.fileno()], env=env,
                                     stdin=subprocess.DEVNULL)
        theirs.close()
        self.conn = Connection(mine.detach())

    def run(self, code):
        if not self.sandbox:
            return _exec(code, self.g, self.timeout)
        try:
            self.conn.send(code)
            if self.conn.poll(self.timeout):
                return self.conn.recv()
            msg = f"ERROR: code ran longer than {self.timeout}s and was stopped"
        except (EOFError, OSError, BrokenPipeError) as e:
            msg = f"ERROR: the code crashed the interpreter ({type(e).__name__}; out of memory?)"
        self.close()
        self._start()
        return msg + "; the notebook restarted, so earlier variables are gone", []

    def close(self):
        if self.proc is not None:
            try:
                self.conn.send(None)
            except Exception:
                pass
            try:
                self.proc.wait(2)
            except Exception:
                self.proc.kill(); self.proc.wait(5)
            try:
                self.conn.close()
            except Exception:
                pass
            self.proc = None


def _run(code, g, timeout=90):
    """In-process run (kept for callers and tests that hold their own namespace) -> printed output."""
    return _exec(code, g, timeout)[0]


# ------------------------------------------------------------------------------------------ FINAL lines and checks

LINE = re.compile(r"^\s*[-*]?\s*(.+?)\s*=\s*(.+?)\s*(?:\[(.+?)\])?\s*$")
NUM = re.compile(r"(?<![\w.\-])-?\d[\d,]*(?:\.\d+)?(?![\w])")   # not the digits of an id ('AQ-003', 'S03', '3rd')
SCALES = (1, 100, 0.01, 1000, 0.001, 1e4, 1e-4, 1e6, 1e-6, 60, 1 / 60, 3600, 1 / 3600)   # %, k, m2->ha/km2, min/h


def _final_body(text):
    mk = FINAL_MARK.search(text)
    if mk:
        return text[mk.end():]
    bare = CODE.sub("", text)                  # 'Done. FINAL: x = 3' mid-line, outside any code block
    return bare.split("FINAL:", 1)[1] if "FINAL:" in bare else None


def _final(text, sids):
    """FINAL lines -> [(fact text, sid or None, locator, claim)]"""
    body = _final_body(text)
    if body is None:
        return []
    names = _names(sids)
    out = []
    for l in body.splitlines():
        m = LINE.match(l)
        if not m or len(l) > 400:
            continue
        what, val, ref = m.group(1), m.group(2), m.group(3) or ""
        if "not available" in val.lower():
            fact = f"{what}: not available from the files ({ref})" if ref else f"{what}: not available from the files"
            out.append((fact, None, "", fact)); continue
        sid = next((s for n, s in names.items() if n and n in ref.lower()), None)
        fact = f"Computed from the files: {what} = {val}" + (f" ({ref})" if ref else "")
        out.append((fact, sid, ref, f"{what} = {val}"))
    return out


def _names(sids):
    names = {}
    for s in sids:
        try:
            names[tools.name(s).lower()] = s
        except Exception:
            pass
    return names


def _from_finals(recs, sids):
    """final() records -> the same tuples as _final, values exactly as computed."""
    names, out = _names(sids), []
    for what, val, unit, file, loc in recs:
        v = f"{val} {unit}".strip()
        ref = ", ".join(x for x in (file, loc) if x)
        sid = next((s for n, s in names.items() if n and (n in file.lower() or n in ref.lower())), None)
        if sid is None and file in sids:
            sid = file
        fact = f"Computed from the files: {what} = {v}" + (f" ({ref})" if ref else "")
        out.append((fact, sid, ref, f"{what} = {v}"))
    return out


def _nums(text):
    out = []
    for x in NUM.findall(text or ""):
        s = x.replace(",", "")
        try:
            out.append((float(s), len(s.split(".")[1]) if "." in s else 0))
        except ValueError:
            pass
    return out


def backed(value, seen):
    """Whether every number in a FINAL value is one the row's code printed (or the facts / question hold), allowing the
    rounding the value shows and a plain unit scale of a printed number (0.1329 printed, 13.3% written; 15,500 m2
    printed, 1.55 ha written). A number typed without being computed fails: the 3B's 'No trips run on route R3'."""
    have = [v for v, _ in seen]
    for x, d in _nums(value):
        tol = 0.5 * 10 ** -d + 1e-9
        if not any(abs(p * k - x) <= tol for p in have for k in SCALES):
            return False
    return True


def split_backed(got, seen_text):
    """-> (kept, unbacked): 'not available' lines are always kept."""
    seen = _nums(seen_text)
    keep, bad = [], []
    for t in got:
        fact, sid, ref, claim = t
        if "not available" in fact:
            keep.append(t); continue
        val = claim.split(" = ", 1)[-1]
        (keep if backed(val, seen) else bad).append(t)
    return keep, bad


VERDICT = re.compile(r"^\W*(yes|no)\b", re.I)
# Off: on 1340f4ba the bare verdict lost its subject and the writer bound it to the published 114,201 ('114,201 passes
# the 125,000 benchmark', false), worse than the refusal it replaced. Kept for a version that also keeps the subject.
KEEP_VERDICT = os.getenv("CODE_AGENT_KEEP_VERDICT", "0") == "1"


def verdict_only(bad, seen_text):
    """Unbacked FINAL lines whose value opens with Yes/No -> the same line with the verdict alone, the unbacked numbers
    dropped ('Passes 125,000 benchmark = Yes (126,151 >= 125,000)' -> '... = Yes'), so dropping a hand-typed number
    does not also drop the verdict and leave the writer to refuse (1340f4ba, 26 Nov). The claim's own numbers must
    still be backed."""
    seen, out = _nums(seen_text), []
    for fact, sid, ref, claim in bad:
        if " = " not in claim:
            continue
        what, val = claim.split(" = ", 1)
        m = VERDICT.match(val)
        if not m or not backed(what, seen):
            continue
        v = m.group(1).capitalize()
        out.append((f"Computed from the files: {what} = {v}" + (f" ({ref})" if ref else ""), sid, ref, f"{what} = {v}"))
    return out


# ----------------------------------------------------------------------------------------------- repair and trim

def salvage_code(reply):
    """The code of a reply without a well-formed fence: an unterminated ```python block, or a bare code reply."""
    mc = CODE.search(reply)
    if mc:
        return mc.group(1)
    mo = OPEN_FENCE.search(reply)
    if mo and mo.group(1).strip():
        return mo.group(1)
    lines = [l for l in reply.strip().splitlines() if l.strip()]
    if lines and CODE_START.match(lines[0].strip()) and _final_body(reply) is None:
        try:
            compile("\n".join(lines), "<salvage>", "exec")
            return "\n".join(lines)
        except SyntaxError:
            return None
    return None


def trim_context(msgs, max_new, num_ctx=NUM_CTX, chars_per_token=3.0, keep_last=1):
    """Shorten the oldest code outputs until the prompt fits num_ctx with room for the reply (5 of 322 pack rows hit
    HTTP 500 at 16k). Rows that fit are untouched, so their prompts stay what the models were trained on."""
    limit = int((num_ctx - max_new - 256) * chars_per_token)
    size = lambda: sum(len(m["content"]) for m in msgs)
    outs = [i for i, m in enumerate(msgs) if m["role"] == "user" and m["content"].startswith("Output:")]
    for i in outs[:-keep_last] if keep_last else outs:
        if size() <= limit:
            break
        c = msgs[i]["content"]
        if len(c) > 400:
            msgs[i] = dict(msgs[i], content=c[:300] + f"\n... (older output shortened, {len(c) - 300} characters)")
    return size() <= limit


# ------------------------------------------------------------------------------------------------------- the loop

def run(row, sids, fact_lines, budget, m=None, log=print):
    """-> [(fact text, sid, locator, claim)] from the agent's FINAL lines, [] when it did not finish."""
    m = catalog.manifest() if m is None else m
    nb = Notebook(sids)
    try:
        return _loop(row, sids, fact_lines, budget, m, log, nb)
    finally:
        if nb.sandbox:
            nb.close()


def _loop(row, sids, fact_lines, budget, m, log, nb):
    user = (f"QUESTION: {row['Question']}\nCONTEXT: {row['Context']}\n\nFILES:\n{_cards(sids, m)}\n\n"
            "FACTS the pipeline already found (may be incomplete, or for a different scope; verify what you use):\n"
            + ("\n".join(fact_lines) if fact_lines else "(none)"))
    sys_ = SYS + (FINALFN_SYS if FINALFN_DOC else "")
    msgs = [{"role": "system", "content": sys_}, {"role": "user", "content": user}]
    seen = [user]                              # what a FINAL number may come from: question, cards, facts, then outputs
    verify_retry = True
    for step in range(MAX_STEPS):
        left_calls = 15 - budget.calls - RESERVE_CALLS
        left_tok = 12000 - budget.tokens - RESERVE_TOKENS
        if left_calls < 1 or left_tok < 300:
            log(f"  agent: budget left {left_calls} calls / {left_tok} tokens, stop")
            break
        last = left_calls == 1 or step == MAX_STEPS - 1
        if last:
            msgs.append({"role": "user", "content": "Last turn: reply with FINAL: now, from what you computed."})
        max_new = min(STEP_TOKENS, left_tok)
        if not trim_context(msgs, max_new):
            log("  agent: prompt still over the context after shortening old outputs")
        reply = chat(msgs, budget, max_new=max_new, think=False, temperature=TEMP, seed=SEED + step)
        msgs.append({"role": "assistant", "content": reply})
        code = salvage_code(reply)
        if code is not None:
            out, recs = nb.run(code)
            seen.append(out)
            log(f"  agent step {step + 1}: {out[:200]!r}")
            if recs:
                got = _from_finals(recs, sids)
                log(f"  agent: final() after {step + 1} turns, {len(got)} lines")
                return got
        has_final = _final_body(reply) is not None
        if has_final:
            got = _final(reply, sids)
            if not VERIFY:
                log(f"  agent: FINAL after {step + 1} turns, {len(got)} lines")
                return got
            keep, bad = split_backed(got, "\n".join(seen))
            if bad and verify_retry and not last and 15 - budget.calls - RESERVE_CALLS >= 1:
                verify_retry = False
                vals = "; ".join(c for _, _, _, c in bad)[:600]
                msgs.append({"role": "user", "content": (
                    ("Output:\n" + out + "\n\n" if code is not None else "")
                    + f"These FINAL values were not printed by your code: {vals}. Compute and print each of them with "
                      "code in one ```python``` block, then reply FINAL: again.")})
                log(f"  agent: {len(bad)} FINAL lines not backed by printed output, one retry")
                continue
            if bad:
                log(f"  agent: dropped {len(bad)} unbacked FINAL lines: {[c for _, _, _, c in bad][:4]}")
                if KEEP_VERDICT:
                    vk = verdict_only(bad, "\n".join(seen))
                    if vk:
                        log(f"  agent: kept the verdict of {len(vk)}: {[c for _, _, _, c in vk]}")
                    keep += vk
            log(f"  agent: FINAL after {step + 1} turns, {len(keep)} lines")
            return keep
        if code is None:
            msgs.append({"role": "user", "content": "Reply with one ```python``` block, or FINAL: with the results."})
            continue
        msgs.append({"role": "user", "content": "Output:\n" + out})
    return []


if __name__ == "__main__" and len(__import__("sys").argv) > 2 and __import__("sys").argv[1] == "--worker":
    import json as _json
    import sys as _sys
    from multiprocessing.connection import Connection as _Conn
    _worker(_Conn(int(_sys.argv[2])), _json.loads(_sys.argv[3]))
