"""Code agent: the model answers a question by running Python in a persistent sandbox over the question's pack.

Model-agnostic (teacher or a local <= 3B server). Used (a) with the teacher to build Train/synthetic traces and a Test
*diagnostic* reference set (never training data), (b) as the v0 free-code agent for the candidate model.
Budget guard: max_calls and max_gen_tokens (competition limit: 15 calls, 12k generated tokens per question)."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from g4g.dossier import dossier
from g4g.packs import Source
from g4g.repl import Repl
from g4g.repair import ACCESS_RE, access_hint
from g4g.contract import code_evidence, merge_evidence, unbacked
import zlib

SYSTEM = """You are a meticulous municipal data analyst. You answer one question using ONLY the supplied source files.
You work in a persistent Python sandbox (state persists between your turns). Preloaded:
  FILES: dict Source_ID -> local file path;  NAMES: dict Source_ID -> original file name.
  Every file is also in the current directory under its original name (and as "<Source_ID>/<name>"), so
  open("SourceGuide.txt") or pd.read_csv("data.csv") work directly.
  pandas as pd, numpy as np, json, re, math, datetime; geopandas/shapely/pyproj/rasterio/laspy/ifcopenshell/pymupdf/
  pdfplumber/duckdb/sqlite3/lxml are installed (import them yourself).
  read_workbook(path) -> Workbook (xlsx/ods; wb.sheets; wb.cells: each cell has .sheet .row .col .a1, .value (stored),
     .display (what a reader sees), .note); wb.get(sheet, "B7") -> cell;
  sheet_grid(path_or_wb, sheet, display=True) -> DataFrame indexed by row number, columns = A1 letters;
  read_csv_table(path) -> DataFrame of raw text exactly as written, index = physical record number (header = 1).
  Helper kit (each takes a Source_ID or file name): find(value) -> where a number/text occurs in the pack (use it to
  check every number the question quotes); pdf_find(f, regex) / pdf_page(f, n) (physical pages, 1-based);
  geo(f, layer=None) -> GeoDataFrame with declared CRS; area_m2(gdf, epsg); zonal(raster, polygon, minus=None) ->
  stats of cells whose centres are inside (holes/nodata excluded; minus= a second raster, e.g. DSM minus DTM); las(f) -> point arrays + crs; ifc_spaces(f) -> spaces table with
  all property sets; sql(f, query) / sql_tables(f).

How to work:
1. Read the Context and the guides/metadata in the dossier first: they fix the conventions the answer key follows
   (displayed vs stored values, rounding mode and decimals, CRS for measurement, inclusive/exclusive thresholds,
   date conventions, missing-value codes, scope). Follow them exactly; the Context overrides your habits.
2. Inspect the actual data with code before concluding. Compute every number with code; never guess or do mental math.
   Keep intermediate values unrounded; round only the reported figures, as instructed.
3. Questions often contain a false premise, a wrong number, a scope/unit mix-up, or a hypothetical input. Check every
   number or claim the question quotes against the data, say plainly whether it holds, and give the correct value.
   For hypothetical scenarios, compute exactly as instructed and add one short caveat only if the data requires it.
4. When the data cannot support a claim, say so and say why (e.g. the code means 'not applicable', not zero).

Turn protocol - each reply is EXACTLY one of:
(a) one ```python ... ``` code block, then STOP and wait: the sandbox runs it and returns the real output in the
    next message. Never write or imagine the output yourself. Print only what you need; never print whole files. Or
(b) the final answer, in this exact layout:
FINAL
ANSWER:
<1-4 plain English sentences. Answer every part of the question directly, with numbers, units and the scope
(place, year, group). No hedging between two readings, no background padding, no statements you did not verify.>
EVIDENCE:
- <SOURCE_ID> | <locator> | <the specific claim this source location supports>
(one line per supporting location; locator styles: "file.xlsx, sheet Name, cell B7" / "file.ods, sheet S, cells C26:D26"
 / "file.geojson, properties.reference=X" / "file.csv, record 35 (reference=TPO453)" / "file.pdf, page 4" /
 "Guide.md, section 'Rounding'". Cite the data cells/features you used AND the guide sentence that fixes a convention.)
You have at most {max_turns} turns in total; finish well before that."""

OLD_ANSWER = """<1-4 plain English sentences. Answer every part of the question directly, with numbers, units and the scope
(place, year, group). No hedging between two readings, no background padding, no statements you did not verify.>"""

# X12 (G4G_JUSTIFY=1): verdict questions also state the deciding figures and what the data represents
JUSTIFY_ANSWER = """<2-6 plain English sentences. First answer every part of the question directly (yes/no where it asks,
numbers with units and scope: place, year, group). Then, for a yes/no, can-we or claim question, give the deciding
evidence: the 1-3 figures you computed that settle it (counts, shares, values) and what the field or document
actually represents or measures, from the guide/metadata. No hedging between two readings, no statements you did
not verify.>"""
JUSTIFY_STEP = """5. For a yes/no, can-we or claim question, test the claim on the data itself (count, measure or compare what
   it implies) before answering; do not decide from field names or definitions alone.
"""


def justify_system(system: str) -> str:
    s = system.replace(OLD_ANSWER, JUSTIFY_ANSWER)
    return s.replace("\nTurn protocol", "\n" + JUSTIFY_STEP + "\nTurn protocol", 1)


FORCE = "You are out of turns. Reply now with the final answer in the FINAL / ANSWER: / EVIDENCE: layout."

PREFILL = "```python\n"
FINAL_PREFILL = "FINAL\nANSWER:\n"

CODE_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S)

BOOT = '''import sys, json, re, math, datetime, os, warnings
warnings.filterwarnings("ignore")
warnings.filterwarnings("always", message=".*geographic CRS.*")   # surface lat/lon area/length mistakes
sys.path.insert(0, %(code_src)r)
import pandas as pd, numpy as np
pd.set_option("display.width", 220); pd.set_option("display.max_columns", 40); pd.set_option("display.max_rows", 60)
pd.set_option("display.max_colwidth", 80)
FILES = %(files)s
NAMES = %(names)s
from g4g.tables import read_workbook, read_csv_table, Workbook, col_letter
pd.read_workbook = read_workbook   # forgiving alias for a common small-model slip
import g4g.kit as _kit
_kit.FILES.update(FILES); _kit.NAMES.update(NAMES)
from g4g.kit import find, pdf_find, pdf_page, geo, area_m2, zonal, las, ifc_spaces, sql, sql_tables
from g4g.kit import csv_dialect, trace_entities, retrieve
try:
    from g4g.kit import ifc_storeys, ifc_space_z, sql_find, earliest_arrival
except ImportError:
    pass
def sheet_grid(path_or_wb, sheet, display=True):
    wb = path_or_wb if isinstance(path_or_wb, Workbook) else read_workbook(path_or_wb)
    g = wb.grid(sheet)
    if not g:
        return pd.DataFrame()
    R = max(r for r, _ in g); C = max(c for _, c in g)
    df = pd.DataFrame("", index=range(1, R + 1), columns=[col_letter(c) for c in range(1, C + 1)], dtype=object)
    for (r, c), cell in g.items():
        df.iat[r - 1, c - 1] = cell.display if display else cell.value
    return df
'''


ABSENT_RE = re.compile(r"(cannot|can ?not|could not|unable to|is not possible|not possible to|no (?:usable|such|"
                       r"data|information|field|column|record)|does not (?:contain|include|provide|report|list|state)|"
                       r"not (?:available|present|found|included|provided|reported|stated|supplied)|"
                       r"there is no|insufficient (?:data|information))", re.I)
ABSENT_MSG = ("Before concluding that the pack lacks something or that it cannot be computed, check the search below "
              "(run by code over every file of the pack). If it shows the needed values or a way to compute them, "
              "compute the answer with code; if it truly is absent, give the FINAL layout again and say exactly "
              "which file/field you checked.\n")


def absence_probe(repl, q: dict, answer: str) -> str:
    """Code-run search for the terms the answer says are missing plus the question's key phrases."""
    terms = re.findall(r"[\"'‘“]([^\"'’”]{3,40})[\"'’”]", answer + " " + q["Question"])
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z_\-]{4,}", q["Question"]) if w.lower() not in _kit_stop()]
    terms = list(dict.fromkeys(terms + words))[:6]
    qq = json.dumps(q["Question"] + " " + answer[:300])
    code = [f"_ = retrieve({qq}, k=6)"] + [f"print('>> find({t!r})'); _ = find({t!r}, limit=5)" for t in terms]
    return repl.run("\n".join(code))


def _kit_stop():
    from g4g.kit import _STOP
    return _STOP | {"which", "would", "could", "should", "their", "there", "these", "those", "about", "please"}


def boot_text(srcs: list[Source], code_src: str) -> str:
    files = {s.id: str(s.path.resolve()) for s in srcs}
    names = {s.id: s.name for s in srcs}
    return BOOT % {"code_src": code_src, "files": json.dumps(files), "names": json.dumps(names, ensure_ascii=False)}


def link_files(srcs: list[Source], workdir: Path):
    """Forgiving paths: every file is reachable as FILES[id], as '<SRC_ID>/<name>' and (if unique) as '<name>'."""
    counts = {}
    for x in srcs:
        counts[x.name] = counts.get(x.name, 0) + 1
    for x in srcs:
        tgt = x.path.resolve()
        d = workdir / x.id
        d.mkdir(exist_ok=True)
        for link in [d / x.name] + ([workdir / x.name] if counts[x.name] == 1 else []):
            try:
                if not link.exists():
                    link.symlink_to(tgt)
            except OSError:
                pass


def parse_final(text: str):
    if "ANSWER:" not in text:
        return None
    t = text.split("ANSWER:", 1)[1]
    ans, ev = (t.split("EVIDENCE:", 1) + [""])[:2]
    lines = [l.strip() for l in ev.splitlines() if l.strip().startswith("-")]
    return ans.strip(), lines


def clean_evidence(lines: list[str], allowed: set[str], fallback: str, names: dict | None = None) -> list[str]:
    """Normalise evidence lines to '- SOURCE_ID | locator | claim'. When the model omits or garbles the Source_ID,
    code recovers it from the file name in the locator (longest pack file name found in the line)."""
    names = names or {}
    by_len = sorted(names.items(), key=lambda kv: -len(kv[1]))
    out = []
    for l in lines:
        body = l.lstrip("-").strip()
        parts = [p.strip() for p in body.split("|")]
        m = re.search(r"SRC_[0-9a-f]{12}", parts[0]) if parts else None
        sid = m.group(0) if m and m.group(0) in allowed else None
        if sid:
            parts = parts[1:]
        else:
            low = body.lower()
            sid = next((i for i, n in by_len if n and n.lower() in low), None)
            if parts and re.fullmatch(r"SRC_\w*|SOURCE_ID|-", parts[0]):
                parts = parts[1:]
        if not sid or not parts:
            continue
        loc, claim = (parts[0], " | ".join(parts[1:])) if len(parts) > 1 else (parts[0], parts[0])
        out.append(f"- {sid} | {loc} | {claim}")
    return out or [f"- {fallback} | (no locator) | source pack"]


def solve(q: dict, srcs: list[Source], model, workdir: Path, code_src: str, max_turns: int = 14,
          max_calls: int = 99, max_gen_tokens: int = 10**9, call_max_tokens: int = 16000, exec_timeout: float = 180,
          dossier_chars: int = 120000, system: str = SYSTEM, max_out: int = 8000, temperature: float = 0.0,
          prefill_repair: bool = False, refusal_repair: bool = False, contract: bool = False,
          premise: bool = False, preload: bool = False, csvdialect: bool = False, entities: bool = False,
          passages: bool = False, typed: bool = False, absent: bool = False, seed_offset: int = 0,
          codes: bool = False, gtfsx: bool = False, graphx: bool = False,
          lidar: bool = False, digest: bool = False) -> dict:
    workdir = Path(workdir).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    boot = workdir / "boot.py"
    boot.write_text(boot_text(srcs, code_src), encoding="utf-8")
    link_files(srcs, workdir)
    t0 = time.time()
    rec = {"id": q["ID"], "turns": [], "calls": 0, "gen_tokens": 0, "prompt_tokens": 0, "harness": ("X1" if contract else ("H5" if refusal_repair else "H4")) if prefill_repair else "H3"}
    dos = dossier(srcs, dossier_chars)
    user = (f"Domain: {q.get('Domain', '')}\nQUESTION: {q['Question']}\nCONTEXT: {q.get('Context', '')}\n"
            f"Source_IDs in this pack: {', '.join(s.id for s in srcs)}\n\n## DOSSIER\n{dos}")
    if os.environ.get("G4G_JUSTIFY") == "1" and system is SYSTEM:
        system = justify_system(system)
        rec["harness"] += "+X12"
    msgs = [{"role": "system", "content": system.replace("{max_turns}", str(max_turns))},
            {"role": "user", "content": user}]
    rec["dossier_chars"] = len(dos)
    repl = Repl(str(boot), str(workdir), timeout=exec_timeout, max_out=max_out)
    if premise:                         # X2: code traces every quoted number before the first model call
        from g4g.valueindex import premise_numbers
        nums = [n for n, _ in premise_numbers(q["Question"])][:6]
        if nums:
            qq = json.dumps(q["Question"])
            pc = "\n".join(f"print('>> find({n!r})'); find({n!r}, limit=6, question={qq})" for n in nums)
            pout = repl.run(pc)
            rec["premise"] = pout[:3000]
            msgs[1]["content"] += ("\n\n## PREMISE CHECK (computed by code: where the numbers quoted in the question "
                                   "occur in the pack; 'no occurrence' means the number is not stored anywhere)\n"
                                   + pout[:3000])
    if preload:                         # X6: code loads heavy formats into named variables before call 1
        from g4g.preload import preload_code
        pout = repl.run(preload_code(srcs))
        rec["preload"] = pout[:4000]
        rec["harness"] = "X6"
        if pout.strip():
            msgs[1]["content"] += ("\n\n## PRELOADED VARIABLES (already loaded in the sandbox by code; use them "
                                   "directly instead of re-reading the files)\n" + pout[:3500])
    if csvdialect:                      # X7: sniffed CSV dialects applied to pd.read_csv; note for odd files
        from g4g.preload import csv_dialect_code
        dout = repl.run(csv_dialect_code(srcs))
        rec["csvdialect"] = dout[:2000]
        rec["harness"] = rec["harness"] + "+X7"
        if dout.strip():
            msgs[1]["content"] += "\n\n## CSV DIALECTS (sniffed by code)\n" + dout[:2000]
    if entities:                        # X8: code links pack values / field names quoted in the question
        eout = repl.run(f"_ = trace_entities({json.dumps(q['Question'])})")
        rec["entities"] = eout[:2500]
        rec["harness"] = rec["harness"] + "+X8"
        if eout.strip() and not eout.strip().startswith("no pack value"):
            msgs[1]["content"] += ("\n\n## ENTITY CHECK (computed by code: pack values and field names that occur "
                                   "verbatim in the question, where they are stored and how many records carry them)\n"
                                   + eout[:2500])
    if passages:                        # X9: BM25 passages from long documents before call 1
        qq = q["Question"] + " " + q.get("Context", "")
        pk, pc = int(os.environ.get("G4G_PASS_K", "8")), int(os.environ.get("G4G_PASS_CHARS", "6000"))
        pout = repl.run(f"_ = retrieve({json.dumps(qq)}, k={pk})")
        rec["passages"] = pout[:pc]
        rec["harness"] = rec["harness"] + "+X9"
        if pout.strip() and not pout.strip().startswith("no long documents"):
            msgs[1]["content"] += ("\n\n## RELEVANT PASSAGES (retrieved by code from the long documents; physical "
                                   "page numbers; search further with pdf_find / pdf_page before saying a document "
                                   "does not contain something)\n" + pout[:pc])
    if codes:                           # X15: question phrases resolved against the pack's code lists
        cout = repl.run(f"from g4g.codes import resolve as _resolve\n_ = _resolve({json.dumps(q['Question'])})")
        rec["codes"] = cout[:2500]
        rec["harness"] = rec["harness"] + "+X15"
        if cout.strip() and not cout.strip().startswith("no code"):
            msgs[1]["content"] += ("\n\n## CODE LIST MATCHES (computed by code: the pack's code list maps these phrases "
                                   "of the question to coded field values; filter on the code, e.g. "
                                   "df[df['police_force'] == 1], and check the field belongs to the table you use)\n"
                                   + cout[:2500])
    if digest:                          # X20: guide sentences that bear on the question, repeated verbatim
        dq = json.dumps(q["Question"]); dc = json.dumps(q.get("Context", ""))
        dout = repl.run(f"from g4g.digest import brief as _dbrief\n_ = _dbrief({dq}, {dc})")
        rec["digest"] = dout[:2000]
        rec["harness"] = rec["harness"] + "+X20"
        if dout.strip() and not dout.strip().startswith("no guide"):
            msgs[1]["content"] += ("\n\n## GUIDE RULES THAT MAY BEAR ON THIS QUESTION (sentences selected by code from "
                                   "the pack guides, verbatim; apply the ones that are relevant, e.g. units, divisors, "
                                   "codes, inclusive limits)\n" + dout[:2000])
    if lidar:                           # X19: point-cloud + DSM-DTM statistics per named study polygon
        lq = json.dumps(q["Question"]); lc = json.dumps(q.get("Context", ""))
        lout = repl.run(f"from g4g.lidar import brief as _lbrief\n_ = _lbrief({lq}, {lc})")
        rec["lidar"] = lout[:7000]
        rec["harness"] = rec["harness"] + "+X19"
        if lout.strip() and not lout.strip().startswith("no point cloud"):
            msgs[1]["content"] += ("\n\n## POINT CLOUD / HEIGHT BRIEF (computed by code from the LAZ file, rasters and "
                                   "study polygons with the guide's conventions; use these figures, they are exact)\n"
                                   + lout[:7000])
    if graphx:                          # X18: property-graph lookup of the question's terms + focus geometry
        gq = json.dumps(q["Question"]); gc = json.dumps(q.get("Context", ""))
        xout = repl.run(f"from g4g.graphx import brief as _xbrief\n_ = _xbrief({gq}, {gc})")
        rec["graphx"] = xout[:7000]
        rec["harness"] = rec["harness"] + "+X18"
        if xout.strip() and not xout.strip().startswith("no property graph"):
            msgs[1]["content"] += ("\n\n## GRAPH LOOKUP (computed by code from the SQLite property graph: which nodes "
                                   "carry the question's terms, under which keys, and the focus nodes with their "
                                   "edges and surface geometry; use these values and node_ids)\n" + xout[:7000])
    if gtfsx:                           # X17: question places/routes resolved to GTFS stops, trips between them
        gq = json.dumps(q["Question"]); gc = json.dumps(q.get("Context", ""))
        gout = repl.run(f"from g4g.gtfsx import brief as _gbrief\n_ = _gbrief({gq}, {gc})")
        rec["gtfsx"] = gout[:7000]
        rec["harness"] = rec["harness"] + "+X17"
        if gout.strip() and not gout.strip().startswith("no GTFS"):
            msgs[1]["content"] += ("\n\n## TIMETABLE BRIEF (computed by code from the GTFS feeds for the service date: "
                                   "the stops the question names, departures and direct / two-leg trips between them; "
                                   "check the times against the question's window and transfer rule)\n" + gout[:7000])
    if typed:                           # X14: IFC / SQLite loaded into DataFrames + profiles before call 1
        from g4g.typed import typed_preload_code
        tout = repl.run(typed_preload_code(srcs))
        rec["typed"] = tout[:9000]
        rec["harness"] = rec["harness"] + "+X14"
        if tout.strip():
            msgs[1]["content"] += ("\n\n## LOADED TABLES (IFC / SQLite already parsed by code into the variables named "
                                   "below; filter these DataFrames instead of opening the files again)\n" + tout[:9000])
    final = None
    temp, n_dup, prefill, refused, num_fixed, absent_done = temperature, 0, False, False, False, False
    seed_base = zlib.crc32(q["ID"].encode()) % 1_000_000_000 + 1000 * int(os.environ.get("G4G_SEED_OFFSET", "0")) \
        + 100_000 * seed_offset
    try:
        for turn in range(max_turns):
            if rec["calls"] >= max_calls or rec["gen_tokens"] >= max_gen_tokens:
                break
            left = max_gen_tokens - rec["gen_tokens"]
            low_budget = contract and left < 2 * call_max_tokens          # X1: token-aware forcing
            if turn >= max_turns - 2 or rec["calls"] >= max_calls - 2 or low_budget:  # H2: force the final early
                if not (msgs[-1]["role"] == "user" and msgs[-1]["content"] == FORCE):
                    msgs.append({"role": "user", "content": FORCE})
            last_call = rec["calls"] >= max_calls - 1 or turn >= max_turns - 1 or left < 1.5 * call_max_tokens
            room = min(call_max_tokens, left)
            pre = FINAL_PREFILL if (contract and prefill_repair and last_call) else (PREFILL if prefill else None)
            try:
                send = [{"role": x["role"], "content": x["content"]} for x in msgs]
                kw = {"seed": seed_base + rec["calls"]} if hasattr(model, "url") else {}   # reproducible sampling
                if pre:          # H4 / X1: prefill the assistant turn (vLLM continue_final_message)
                    send.append({"role": "assistant", "content": pre})
                    text, u = model.chat_full(send, max_tokens=room, temperature=temp, continue_final_message=True,
                                              add_generation_prompt=False, **kw)
                    text = pre + text
                else:
                    text, u = model.chat_full(send, max_tokens=room, temperature=temp, **kw)
                temp, prefill = temperature, False
            except Exception as e:
                rec["turns"].append({"error": f"{type(e).__name__}: {e}"[:300]})
                break
            rec["calls"] += 1
            rec["gen_tokens"] += u.get("completion_tokens", 0)
            rec["prompt_tokens"] += u.get("prompt_tokens", 0)
            if "```" in text and not CODE_RE.search(text) and "ANSWER:" not in text:
                text = text.rstrip() + "\n```"          # unclosed fence (ran out of tokens): run what is there
            m = CODE_RE.search(text)
            a_pos = text.find("ANSWER:")
            if m and (a_pos < 0 or m.start() < a_pos):
                text = text[: m.end()]          # run only the first block; drop any imagined output after it
                fin = None
            else:
                fin = parse_final(text) if a_pos >= 0 else None
            msgs.append({"role": "assistant", "content": text})
            codes = [m.group(1)] if m and fin is None else []
            if fin and refusal_repair and not refused and rec["calls"] <= max_calls - 4 and ACCESS_RE.search(fin[0]):
                # H5: an answer claiming the files are inaccessible is rejected once, with the per-format helpers
                refused = True
                rec["turns"].append({"kind": "refusal", "text": text[:3000], "usage": u})
                msgs.append({"role": "user", "content": access_hint(srcs)})
                continue
            if (fin and contract and not num_fixed and rec["calls"] <= max_calls - 2
                    and max_gen_tokens - rec["gen_tokens"] >= 2 * call_max_tokens):
                bad = unbacked(fin[0], rec, q)          # X1: every stated number must be backed by code output
                if bad:
                    num_fixed = True
                    rec["turns"].append({"kind": "numcheck", "text": text[:3000], "bad": bad, "usage": u})
                    msgs.append({"role": "user", "content": "Your answer states numbers that no code output, the "
                                 "question or the context shows: " + ", ".join(bad) + ". Compute and print each of "
                                 "them with code (keep full precision, then round as instructed), then give the "
                                 "FINAL / ANSWER: / EVIDENCE: layout again."})
                    continue
            if (fin and absent and not absent_done and rec["calls"] <= max_calls - 3
                    and max_gen_tokens - rec["gen_tokens"] >= 2 * call_max_tokens and ABSENT_RE.search(fin[0][:400])):
                # A3: an answer claiming absence / impossibility gets one forced search before it is accepted
                absent_done = True
                hint = absence_probe(repl, q, fin[0])
                rec["turns"].append({"kind": "absent", "text": text[:3000], "probe": hint[:4000], "usage": u})
                msgs.append({"role": "user", "content": ABSENT_MSG + hint[:4000]})
                continue
            if fin:
                final = fin
                rec["turns"].append({"kind": "final", "text": text[:6000], "usage": u})
                break
            if not codes:
                rec["turns"].append({"kind": "noaction", "text": text[:3000], "usage": u})
                if prefill_repair:
                    msgs.pop()                  # drop the malformed reply so it is not copied
                    prefill = True
                else:
                    msgs.append({"role": "user", "content": "Reply with one ```python``` block or the FINAL layout."})
                continue
            code = codes[0]
            prev = [t for t in rec["turns"] if t.get("kind") == "code" and t.get("code") == code[:8000]]
            if prev:
                # repair (H2): never execute an exact repeat; drop it from the history and steer
                msgs.pop()
                rec["turns"].append({"kind": "dup", "usage": u})
                n_dup += 1
                temp = 0.7                      # H3: resample to break greedy loops
                if msgs[-1]["role"] == "user" and msgs[-1].get("steer"):
                    msgs.pop()                  # replace, do not stack, steering messages
                if n_dup >= 2:
                    msgs.append({"role": "user", "content": "You keep repeating code you already ran. " + FORCE,
                                 "steer": True})
                elif re.search(r"Traceback|Error|TIMEOUT", prev[-1].get("out", "")):
                    msgs.append({"role": "user", "content": "That exact code already failed:\n" + prev[-1]["out"][-1500:]
                                 + "\nWrite DIFFERENT code that fixes the cause (check names, paths and columns first).",
                                 "steer": True})
                else:
                    msgs.append({"role": "user", "content": "You already ran exactly this code; its output was:\n"
                                 + prev[-1]["out"][-1500:] + "\nDo not repeat it. If you have what you need, reply now "
                                 "with the FINAL / ANSWER: / EVIDENCE: layout; otherwise run a DIFFERENT step.",
                                 "steer": True})
                continue
            ts = time.time()
            out = repl.run(code)
            rec["turns"].append({"kind": "code", "code": code[:8000], "out": out[:8000],
                                 "exec_s": round(time.time() - ts, 1), "usage": u})
            msgs.append({"role": "user", "content": "OUTPUT:\n" + out})
    finally:
        repl.kill()
    allowed = {s.id for s in srcs}
    if final is None:
        rec["answer"], rec["evidence"], rec["status"] = "", [], "nofinal"
    else:
        rec["answer"] = final[0]
        rec["evidence"] = clean_evidence(final[1], allowed, srcs[0].id if srcs else "SRC", {x.id: x.name for x in srcs})
        if contract:                    # X1: evidence built by code from the executed turns + the guide sentence
            from g4g.dossier import _read_text, profile
            cl = code_evidence(rec, srcs, rec["answer"], profile, lambda s: _read_text(s.path, 300000), q)
            rec["evidence"] = merge_evidence(rec["evidence"], cl, rec["answer"]) or rec["evidence"]
            rec["unbacked_final"] = unbacked(rec["answer"], rec, q)
        rec["status"] = "ok"
    rec["wall_s"] = round(time.time() - t0, 1)
    rec["messages"] = msgs          # full conversation (SFT traces on allowed data; screens)
    return rec


def solve_best(q: dict, srcs: list[Source], model, workdir: Path, code_src: str, k: int = 2,
               min_calls: int = 4, min_gen: int = 3500, alt_temperature: float = 0.8, **kw) -> dict:
    """A5 best-of-k inside ONE question's budget: attempt 1 exactly as solve(); further attempts (T=alt_temperature,
    other seeds) only while >= min_calls calls and >= min_gen generated tokens of the competition budget remain.
    Calls and generated tokens are summed over attempts (the 15-call / 12k-token limits hold for the question).
    The decision model (g4g.decision.pick; G4G_DECIDE pickle, else a heuristic) chooses the submitted candidate."""
    from g4g.decision import pick
    max_calls, max_gen = kw.pop("max_calls", 15), kw.pop("max_gen_tokens", 12000)
    workdir = Path(workdir)
    cands = [solve(q, srcs, model, workdir / "a1", code_src, max_calls=max_calls, max_gen_tokens=max_gen, **kw)]
    used_c, used_g = cands[0]["calls"], cands[0]["gen_tokens"]
    for j in range(2, k + 1):
        rc, rg = max_calls - used_c, max_gen - used_g
        if rc < min_calls or rg < min_gen:
            break
        kj = dict(kw, temperature=alt_temperature, max_turns=min(kw.get("max_turns", 14), rc))
        c = solve(q, srcs, model, workdir / f"a{j}", code_src, max_calls=rc, max_gen_tokens=rg, seed_offset=j - 1, **kj)
        cands.append(c)
        used_c += c["calls"]; used_g += c["gen_tokens"]
    best, scores = pick(cands)
    rec = dict(cands[best])
    rec["calls"], rec["gen_tokens"] = used_c, used_g
    rec["prompt_tokens"] = sum(c.get("prompt_tokens", 0) for c in cands)
    rec["harness"] = rec.get("harness", "") + f"+A5k{len(cands)}"
    rec["cands"] = [{"answer": c.get("answer", "")[:1500], "calls": c["calls"], "gen_tokens": c["gen_tokens"],
                     "status": c.get("status"), "score": round(s, 4), "turns": c.get("turns", [])} for c, s in zip(cands, scores)]
    rec["picked"] = best
    rec["messages"] = cands[best].get("messages")
    return rec
