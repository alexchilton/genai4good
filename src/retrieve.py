"""Find the rows, cells and passages a question needs, in Python, and label each with a reference the model can use.

A 1.7B model cannot explore files by writing code (logs/train_think_fewshot.out: 0 of 7, wrong paths, wrong sheet keys,
string arithmetic). So retrieval is deterministic: pull the question's identifying terms (IDs, years, proper names,
content words), score every row / paragraph of every cited source against them, and return the best few as
references R1..Rn, each holding a value and the exact locator the evidence line needs.
"""
import re
from dataclasses import dataclass

import pandas as pd

import tools

STOP = set("""a an the of in on at to for from by with and or but is are was were be been being do does did can could
should would will may might must this that these those it its as if than then which what who whom whose when where why how
each every any some all both either neither not no yes per into onto over under between within without about above below
please give using use used tell show compare report state rounded round decimal decimals places place value values number
numbers file files supplied attached workbook sheet table data dataset record records only also just more most less least
much many one two three first last same different our your their his her we you they i me my us them question answer
january february march april may june july august september october november december monday tuesday wednesday thursday
friday saturday sunday someone before after could would should using for the a an is are which what how""".split())


@dataclass
class Ref:
    rid: str
    sid: str
    locator: str       # "<file>, sheet X, cell AA9" / "<file>, row 307 (reference=TPO453)" / "<file>, page 3"
    text: str          # what the model sees
    value: object = None


def terms(question, context=""):
    q = question
    ids = set(re.findall(r"\b[A-Za-z]*\d+[A-Za-z0-9/_.:-]*\b", q)) | set(re.findall(r"\b[A-Z][A-Z0-9_]{2,}\b", q))
    names = set(re.findall(r"\b[A-Z][a-zà-ÿ]{2,}(?:[ -][A-Z][a-zà-ÿ]{2,})*\b", q))
    words = {w.lower() for w in re.findall(r"[A-Za-zà-ÿ]{4,}", q)} - STOP
    return {"ids": {i for i in ids if len(i) > 1}, "names": {n for n in names if n.lower() not in STOP}, "words": words}


def _score(text, t):
    s, low = 0.0, text.lower()
    for i in t["ids"]:
        if re.search(r"(?<![A-Za-z0-9])" + re.escape(i.lower()) + r"(?![A-Za-z0-9])", low):
            s += 3
    for n in t["names"]:
        if n.lower() in low:
            s += 2
    for w in t["words"]:
        if w[:6] in low:
            s += 0.5
    return s


def _col_index(addr):
    col = "".join(ch for ch in addr if ch.isalpha())
    n = 0
    for ch in col:
        n = n * 26 + ord(ch.upper()) - 64
    return col, n, int(addr[len(col):])


def sheet_blocks(sid, t):
    """Candidate blocks of every sheet. A block = one header row + the rows below it up to the next header row.

    Header rows: rows with >= 3 text cells, or >= 2 year cells. Rows kept: those whose label (first cell) matches a
    question year/ID; if none does, the first 16 rows (category rows are often in the source language, e.g. Finnish
    'Yhteensä'). Columns kept: the label column plus header cells that equal or contain a question name/year.
    Score: distinct question terms covered by header + kept labels (x3) + content-word overlap with the sheet title.
    Works for 'areas down, years across' (Helsinki) and 'years down, areas across' (DfT BUS01a)."""
    keys = {k.lower() for k in t["ids"] | t["names"]}
    cands = []
    for sheet, cells in tools.cells(sid).items():
        rows = {}
        for c in cells.values():
            _, ci, r = _col_index(c.addr)
            rows.setdefault(r, {})[ci] = c
        order = sorted(rows)
        if len(order) < 3:
            continue
        title = sheet + " " + " ".join(c.shown for r in order[:6] for c in rows[r].values())
        tscore = _score(title, {"ids": set(), "names": set(), "words": t["words"]})
        def is_head(r):
            vals = rows[r].values()
            return (sum(not isinstance(c.stored, (int, float)) and bool(c.shown) for c in vals) >= 3
                    or sum(bool(re.fullmatch(r"\d{4}", c.shown or "")) for c in vals) >= 2)
        heads = [r for r in order if is_head(r)]
        for i, hr in enumerate(heads):
            end = heads[i + 1] if i + 1 < len(heads) else order[-1] + 1
            body = [r for r in order if hr < r < end]
            if not body:
                continue
            head = {ci: c.shown for ci, c in rows[hr].items()}
            first = lambda r: rows[r][min(rows[r])].shown.strip().lower()
            hit_rows = [r for r in body if first(r) in keys or _score(first(r), {"ids": t["ids"], "names": t["names"], "words": set()}) > 0]
            kept = hit_rows or body[:16]
            cols = [ci for ci, h in head.items() if (h or "").strip().lower() in keys]
            cols += [ci for ci, h in head.items() if ci not in cols and
                     any(re.search(r"\b" + re.escape(k) + r"\b", (h or "").lower()) for k in keys if not k.isdigit())]
            covered = {k for k in keys if any(k == (head[ci] or "").strip().lower() or
                                              re.search(r"\b" + re.escape(k) + r"\b", (head[ci] or "").lower()) for ci in head)}
            covered |= {k for k in keys if any(k == first(r) or re.search(r"\b" + re.escape(k) + r"\b", first(r)) for r in kept)}
            if not covered:
                continue
            names_hit = {n for n in t["names"] | t["ids"] if n.lower() in covered}
            cands.append((3 * len(covered) + tscore, sid, sheet, kept, hr, head, cols, rows, order, names_hit))
    return cands


def select_blocks(cands, t, nblocks=6, limit=220):
    """Best block per question name first (so Helsinki, Espoo and Vantaa each get theirs), then by score."""
    cands = sorted(cands, key=lambda x: -x[0])
    pick, used = [], set()
    for n in sorted(t["names"]):
        for c in cands:
            if n in c[9] and (c[1], c[2], c[4]) not in used:
                used.add((c[1], c[2], c[4])); pick.append(c); break
    for c in cands:
        if len(pick) >= nblocks:
            break
        if (c[1], c[2], c[4]) not in used:
            used.add((c[1], c[2], c[4])); pick.append(c)
    out, seen = [], set()
    for score, sid, sheet, kept, hr, head, cols, rows, order, _ in pick:
        for r in [hr] + kept:
            first = min(rows[r])
            for ci, c in sorted(rows[r].items()):
                if not (ci == first or not cols or ci in cols) or (sid, sheet, c.addr) in seen:
                    continue
                seen.add((sid, sheet, c.addr))
                lab = rows[r][first].shown[:40]
                out.append(Ref("", sid, f"{tools.name(sid)}, sheet {sheet}, cell {c.addr}",
                               f"[{sheet}!{c.addr}] row '{lab}' col '{(head.get(ci) or '')[:40]}' = {c.shown!r} (stored {c.stored!r})",
                               c.stored))
    return out[:limit]


def vector_refs(sid, t, limit=20):
    out = []
    for layer in tools.layers(sid):
        try:
            g = tools.vector(sid, layer)
        except Exception:
            continue
        d = g.drop(columns="geometry")
        hit = _exact_rows(d, t)
        for i in hit[:limit]:
            row = d.loc[i]
            kv = next(((k, v) for k, v in row.items() if str(v) in t["ids"]), (d.columns[0], row[d.columns[0]]))
            out.append(Ref("", sid, f"{tools.name(sid)}, layer {layer}, {kv[0]}={kv[1]}",
                           f"layer {layer} feature {i}: " + "; ".join(f"{k}={v}" for k, v in row.items())[:500]
                           + f"; geometry {g.geometry.iloc[i].geom_type}, crs {g.crs}", dict(row)))
        if not hit:
            out.append(Ref("", sid, f"{tools.name(sid)}, layer {layer}",
                           f"layer {layer}: {len(g)} features, crs {g.crs}, fields {list(d.columns)[:30]}", None))
    return out


def _exact_rows(d, t):
    """Row indices: a cell EQUAL to a question ID first, then rows containing a name/ID as a whole token."""
    s = d.fillna("").astype(str)
    exact = s.isin(t["ids"]).any(axis=1)
    rows = list(s.index[exact])
    if len(rows) < 3:
        joined = s.apply(lambda r: " | ".join(r), axis=1)
        sc = joined.map(lambda x: _score(x, {"ids": t["ids"], "names": t["names"], "words": set()}))
        rows += [i for i in sc[sc > 0].sort_values(ascending=False).index if i not in rows]
    return rows


def table_refs(sid, t, limit=20):
    try:
        d = tools.table(sid)
    except Exception:
        return []
    out = []
    for i in _exact_rows(d, t)[:limit]:
        row = d.loc[i]
        kv = next(((k, v) for k, v in row.items() if str(v) in t["ids"]), (d.columns[0], row[d.columns[0]]))
        out.append(Ref("", sid, f"{tools.name(sid)}, row {i + 2} ({kv[0]}={kv[1]})",
                       f"row {i + 2}: " + "; ".join(f"{k}={v}" for k, v in row.items() if 'wkt' not in str(k).lower())[:500],
                       dict(row)))
    if not out:                                  # no ID hit: give the schema so the model can pick a tool
        out.append(Ref("", sid, f"{tools.name(sid)}, columns", f"{len(d)} rows; columns {list(d.columns)[:40]}", None))
    return out


def text_refs(sid, t, limit=6):
    p = tools.path(sid)
    suf = p.suffix.lower()
    try:
        if suf == ".pdf":
            units = [(f"page {i + 1}", x) for i, x in enumerate(tools.pdf_pages(sid))]
        elif suf == ".docx":
            units = [(f"paragraph {i + 1}", x) for i, x in enumerate(tools.docx_paragraphs(sid)) if x.strip()]
        else:
            lines = tools.text(sid).splitlines()
            units = [(f"lines {i + 1}-{i + 8}", "\n".join(lines[i:i + 8])) for i in range(0, len(lines), 6)]
    except Exception:
        return []
    units = [(loc, re.sub(r"<[^>]+>", " ", x)) for loc, x in units]
    best = sorted(units, key=lambda u: -_score(u[1], t))[:limit]
    return [Ref("", sid, f"{tools.name(sid)}, {loc}", f"{loc}: {re.sub(r'\\s+', ' ', x)[:700]}", None)
            for loc, x in best if _score(x, t) > 0]


def named_files(question, context, sids):
    """Sources whose original file name appears in the question or context; all of them if none is named."""
    q = (question + " " + context).lower()
    named = [s for s in sids if tools.name(s).lower() in q]
    return named or sids


def refs_for(question, context, sids):
    t = terms(question, context)
    t["ids"] = {i for i in t["ids"] if not re.search(r"\.(csv|geojson|gpkg|xlsx|ods|json|pdf|txt)$", i, re.I)}
    out, blocks = [], []
    for sid in named_files(question, context, sids):
        suf = tools.path(sid).suffix.lower()
        if suf in (".xlsx", ".ods"):
            blocks += sheet_blocks(sid, t)
        elif suf in (".csv",):
            out += table_refs(sid, t)
        elif suf in (".geojson", ".gpkg", ".gml"):
            out += vector_refs(sid, t)
        elif suf in (".pdf", ".docx", ".txt", ".md", ".html", ".xml"):
            out += text_refs(sid, t)
    out = (select_blocks(blocks, t) if blocks else []) + out
    for i, r in enumerate(out):
        r.rid = f"R{i + 1}"
    return t, out
