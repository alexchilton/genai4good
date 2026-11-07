"""Guide passages for one question: every guide-like file the question cites, split into numbered passages P1..Pn.

568 of 600 Test questions cite a guide (SourceGuide, Analysis.md, ReadingGuide, Readme, data dictionary, ...). The
guides hold the definitions, screening rules and caveats that the yes/no and "is that enough?" questions test, and
they are short (median 1.6 kB per question), so the whole guide usually fits; only a long one (a PDF report) is ranked.
"""
import re
from dataclasses import dataclass

import retrieve
import tools

GTFS = {"agency.txt", "calendar.txt", "calendar_dates.txt", "fare_attributes.txt", "fare_rules.txt", "feed_info.txt",
        "frequencies.txt", "levels.txt", "pathways.txt", "routes.txt", "shapes.txt", "stop_times.txt", "stops.txt",
        "transfers.txt", "translations.txt", "attributions.txt"}
GUIDE_NAME = re.compile(r"guide|readme|read_me|method|analysis|dictionary|codes|note|pagemap|attribution|definition|catalog", re.I)
MAX_CHUNK = 500


@dataclass
class Passage:
    pid: str
    sid: str
    locator: str
    text: str


def is_guide(sid):
    f = tools.name(sid)
    low = f.lower()
    if low in GTFS:
        return False
    if low.endswith((".md", ".txt")):
        return True
    return low.endswith((".pdf", ".docx")) and bool(GUIDE_NAME.search(f))


def _chunks(paragraph):
    """A paragraph longer than MAX_CHUNK is cut at sentence ends, so one passage stays one idea."""
    if len(paragraph) <= MAX_CHUNK:
        return [paragraph]
    out, cur = [], ""
    for s in re.split(r"(?<=[.;:!?])\s+", paragraph):
        if cur and len(cur) + len(s) > MAX_CHUNK:
            out.append(cur); cur = ""
        cur = (cur + " " + s).strip()
    return out + ([cur] if cur else [])


def _units(sid):
    """(locator, text) per passage of one guide file, in document order."""
    f, low = tools.name(sid), tools.name(sid).lower()
    try:
        if low.endswith(".pdf"):
            pages = [(f"{f}, page {i + 1}", x) for i, x in enumerate(tools.pdf_pages(sid))]
        elif low.endswith(".docx"):
            pages = [(f"{f}, paragraph {i + 1}", x) for i, x in enumerate(tools.docx_paragraphs(sid))]
        else:
            paras = [p for p in re.split(r"\n\s*\n", tools.text(sid)) if p.strip()]
            pages = [(f"{f}, paragraph {i + 1}", p) for i, p in enumerate(paras)]
    except Exception:
        return []
    out = []
    for loc, x in pages:
        x = re.sub(r"\s+", " ", x).strip()
        for j, c in enumerate(_chunks(x)):
            if len(c) > 15:
                out.append((loc if j == 0 else f"{loc} (part {j + 1})", c))
    return out


NOTES_SHEET = re.compile(r"note|cover|about|definition|symbol|shorthand|readme", re.I)


def workbook_units(sid):
    """(locator, text) from a workbook: every row of its Notes / Cover sheets ("note 4: Operating revenue figures ...
    cannot be split ..."), and each data sheet's shorthand line above the table ("[z] = not applicable"), once."""
    out, seen = [], set()
    try:
        sheets = tools.cells(sid)
    except Exception:
        return []
    f = tools.name(sid)
    for sheet, cells in sheets.items():
        rows = {}
        for c in cells.values():
            col = "".join(ch for ch in c.addr if ch.isalpha()); r = int(c.addr[len(col):])
            rows.setdefault(r, []).append((col, str(c.shown).strip()))
        if NOTES_SHEET.search(sheet):
            for r in sorted(rows):
                x = " ".join(v for _, v in sorted(rows[r]) if v)
                if len(x) > 15 and x not in seen:
                    seen.add(x); out.append((f"{f}, sheet {sheet}, row {r}", x[:MAX_CHUNK]))
            continue
        for r in sorted(rows)[:6]:                # the lines above a data table: title, notes pointer, shorthand
            x = " ".join(v for _, v in sorted(rows[r]) if v)
            if re.search(r"\[[a-z]\]\s*=", x) and x not in seen:
                seen.add(x); out.append((f"{f}, sheet {sheet}, row {r}", x[:MAX_CHUNK]))
    return out


def passages(question, context, sids, budget=7000):
    """Numbered passages of every guide the question cites, and of its workbooks' Notes sheets and shorthand lines;
    over budget, the best-scoring ones in document order."""
    units = [(sid, loc, x) for sid in sids if is_guide(sid) for loc, x in _units(sid)]
    units += [(sid, loc, x) for sid in sids if tools.name(sid).lower().endswith((".xlsx", ".xls", ".ods"))
              for loc, x in workbook_units(sid)]
    if sum(len(x) for _, _, x in units) > budget:
        t = retrieve.terms(question + " " + context)
        ranked = sorted(range(len(units)), key=lambda i: -retrieve._score(units[i][2], t))
        keep, used = set(), 0
        for i in ranked:
            if used + len(units[i][2]) > budget:
                continue
            keep.add(i); used += len(units[i][2])
        units = [u for i, u in enumerate(units) if i in keep]
    return [Passage(f"P{i + 1}", sid, loc, x) for i, (sid, loc, x) in enumerate(units)]
