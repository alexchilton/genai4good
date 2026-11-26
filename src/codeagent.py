"""Code agent: the model computes what the fact modules did not, by writing Python against the cited files.

The fixed fact modules were written for the Test files; on new packs they miss most asks (27B inside the h12 pipeline:
0.278 on the 322 invented-pack rows, its answers saying "the facts do not hold X"). Here the model sees one card per
file (catalog.card), the helper API (tools.API_DOC) and the facts the pipeline already found, writes one python block
per turn, reads its printed output, and ends with FINAL lines: '<what> = <value> [<file>, <locator>]'. Those lines go
into the numbered facts, so the writer and every guard downstream work as before.

The namespace persists between turns (a notebook). Calls and tokens come out of the question's Budget (15 / 12,000),
and the agent leaves RESERVE_CALLS / RESERVE_TOKENS for the writer. On only when CODE_AGENT=1 (A/B).
"""
import contextlib
import io
import os
import re
import signal
import traceback

import catalog
import tools
from llm import chat

ON = os.getenv("CODE_AGENT", "0") == "1"
MAX_STEPS = int(os.getenv("CODE_AGENT_STEPS", "6"))
RESERVE_CALLS, RESERVE_TOKENS = 4, 2500
STEP_TOKENS = 900
TEMP = float(os.getenv("CODE_AGENT_TEMP", "0"))   # >0 only for teacher sampling (several attempts per training row)
SEED = int(os.getenv("CODE_AGENT_SEED", "0"))
OUT_CHARS = 2000
CARD_CHARS = 14000                              # all cards together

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


CODE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S)


def _cards(sids, m):
    out, per = [], max(600, CARD_CHARS // max(len(sids), 1))
    for s in sids:
        try:
            out.append(catalog.card(s, m)[:per])
        except Exception as e:
            out.append(f"[{s}] card failed: {type(e).__name__}")
    return "\n\n".join(out)


def _namespace(sids):
    import datetime
    import numpy as np
    import pandas as pd
    import json
    import math
    import sqlite3
    g = {"np": np, "pd": pd, "datetime": datetime, "json": json, "math": math, "re": re, "sqlite3": sqlite3,
         "__name__": "agent"}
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
    return g


def _run(code, g, timeout=90):
    buf = io.StringIO()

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
    finally:
        signal.alarm(0); signal.signal(signal.SIGALRM, old)
    out = buf.getvalue()
    if len(out) > OUT_CHARS:
        out = out[:OUT_CHARS] + f"\n... ({len(out) - OUT_CHARS} more characters cut; print less)"
    return (out + ("\n" + err if err else "")).strip() or "(no output: print what you need)"


LINE = re.compile(r"^\s*[-*]?\s*(.+?)\s*=\s*(.+?)\s*(?:\[(.+?)\])?\s*$")


def _final(text, sids):
    """FINAL lines -> [(fact text, sid or None, locator, claim)]"""
    body = text.split("FINAL:", 1)[1]
    names = {}
    for s in sids:
        try:
            names[tools.name(s).lower()] = s
        except Exception:
            pass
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


def run(row, sids, fact_lines, budget, m=None, log=print):
    """-> [(fact text, sid, locator, claim)] from the agent's FINAL lines, [] when it did not finish."""
    m = catalog.manifest() if m is None else m
    g = _namespace(sids)
    user = (f"QUESTION: {row['Question']}\nCONTEXT: {row['Context']}\n\nFILES:\n{_cards(sids, m)}\n\n"
            "FACTS the pipeline already found (may be incomplete, or for a different scope; verify what you use):\n"
            + ("\n".join(fact_lines) if fact_lines else "(none)"))
    msgs = [{"role": "system", "content": SYS}, {"role": "user", "content": user}]
    for step in range(MAX_STEPS):
        left_calls = 15 - budget.calls - RESERVE_CALLS
        left_tok = 12000 - budget.tokens - RESERVE_TOKENS
        if left_calls < 1 or left_tok < 300:
            log(f"  agent: budget left {left_calls} calls / {left_tok} tokens, stop")
            break
        last = left_calls == 1 or step == MAX_STEPS - 1
        if last:
            msgs.append({"role": "user", "content": "Last turn: reply with FINAL: now, from what you computed."})
        reply = chat(msgs, budget, max_new=min(STEP_TOKENS, left_tok), think=False, temperature=TEMP, seed=SEED + step)
        msgs.append({"role": "assistant", "content": reply})
        if "FINAL:" in reply:
            got = _final(reply, sids)
            log(f"  agent: FINAL after {step + 1} turns, {len(got)} lines")
            return got
        mc = CODE.search(reply)
        if not mc:
            msgs.append({"role": "user", "content": "Reply with one ```python``` block, or FINAL: with the results."})
            continue
        out = _run(mc.group(1), g)
        log(f"  agent step {step + 1}: {out[:200]!r}")
        msgs.append({"role": "user", "content": "Output:\n" + out})
    return []
