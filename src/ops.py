"""Typed record operations over every table a question cites. Python executes; the model only fills slots from enums.

Free-form code from the 1.7B model invents columns and counts header names ('gattung', 838 trees, 100% on Test v2),
so the model never writes code here: it picks an operation, a table, a field and predicates from lists Python built
for this case (fields that exist; predicates whose value occurs in the field AND matches the question text).
Every result carries its provenance, which becomes the evidence line.

Tables: CSV/TSV files, every layer of a GeoJSON / GeoPackage (with _area_m2 / _length_m measured in a metric CRS), and
every table of a SQLite file. Blank means empty after trimming spaces, or null (the guides' trim-aware rule).
"""
import json
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

import retrieve
import tools
from common import words

OPS = ["count", "count_distinct", "most_common", "share", "sum", "mean", "min", "max", "list_values", "lookup",
       "count_blank", "count_duplicates", "only_in_first", "date_diff_days", "change"]
OP_DOC = """count            rows that satisfy every predicate
count_distinct   distinct non-blank values of `field` among those rows
most_common      the most frequent values of `field` among those rows, with counts and shares
share            percentage of the table's rows that satisfy every predicate
sum/mean/min/max of the numeric `field` among those rows
list_values      the distinct values of `field` among those rows (up to 25)
lookup           the full rows that satisfy every predicate (up to 5)
count_blank      rows whose `field` is null or empty after trimming spaces
count_duplicates values of `field` that occur more than once, and the rows they cover
only_in_first    distinct values of `field` in `table` that are absent from the same-named field of `table2`, and the reverse
date_diff_days   calendar days from `field` to `field2` in the matching row(s) (the later date minus the earlier)
change           from one cell to another: `field` -> `field2` in the matching row (e.g. 2023 -> 2024 across), or `field`
                 in the `where` row -> the `where2` row (e.g. row 2019 -> row 2025 down); difference, percent, ratio"""
MAX_DISTINCT = 20000


@dataclass
class Table:
    tid: str
    sid: str
    where: str            # "", "layer x", "table y"
    df: pd.DataFrame
    numeric: list = field(default_factory=list)
    shown: pd.DataFrame = None          # sheet blocks: the displayed text of each cell
    addr: pd.DataFrame = None           # sheet blocks: Sheet!A1 of each cell
    title: str = ""
    notes: dict = field(default_factory=dict)   # sheet blocks: row_label -> what Python found it to be

    @property
    def locator(self):
        try:
            name = tools.name(self.sid)
        except KeyError:                          # a synthetic table (tests) has no manifest row
            name = self.sid
        return name + (f", {self.where}" if self.where else "")


def _blank(s):
    return s.isna() | (s.astype(str).str.strip() == "")


def _col_index(addr):
    col = "".join(ch for ch in addr if ch.isalpha())
    n = 0
    for ch in col:
        n = n * 26 + ord(ch.upper()) - 64
    return n, int(addr[len(col):])


def _year_header(row):
    """A header of years: >= 2 cells outside the label column reading 1950-2050, increasing. A data row '2019 | 733 |
    2133' is not one (syn21, 2026-11-07: every BUS01a row became its own header and the sheet vanished)."""
    first = min(row)
    ys = [int(str(c.shown).strip()) for ci, c in sorted(row.items())
          if ci != first and re.fullmatch(r"\d{4}", str(c.shown).strip()) and 1950 <= int(str(c.shown).strip()) <= 2050]
    return len(ys) >= 2 and all(a < b for a, b in zip(ys, ys[1:]))


def sheet_tables(sid):
    """Every block of every sheet as a table: a header row (>= 3 text cells, or >= 2 year cells) and the rows below it
    up to the next header row. Columns: row_label (the first cell) + the header texts; values are the stored cell
    values, with the displayed text and the cell address kept beside them for 'as displayed' rules and evidence."""
    out = []
    for sheet, cells in tools.cells(sid).items():
        rows = {}
        for c in cells.values():
            ci, r = _col_index(c.addr)
            rows.setdefault(r, {})[ci] = c
        order = sorted(rows)
        def is_head(r):     # header text has letters; '[z]', '[x]' and '17.3' in a data row are not header text
            v = rows[r].values()     # (41108499: bus05's '2020 | England | 17.3 | [z]' rows became 4 of 8 blocks)
            return (sum(not isinstance(c.stored, (int, float)) and bool(re.search(r"[A-Za-zÀ-ÿ]{2}", str(c.shown)))
                        and not re.fullmatch(r"\s*\[[a-z]\]\s*", str(c.shown)) for c in v) >= 3
                    or _year_header(rows[r]))
        heads = [r for r in order if is_head(r)]
        for i, hr in enumerate(heads):
            end = heads[i + 1] if i + 1 < len(heads) else order[-1] + 1
            body = [r for r in order if hr < r < end and len(rows[r]) >= 2]
            if len(body) < 2:
                continue
            first = min(rows[hr])
            names, seen = {}, set()
            for ci, c in sorted(rows[hr].items()):
                if ci == first:
                    continue
                n = str(c.shown).strip() or f"col{ci}"
                n = n if n not in seen else f"{n} ({ci})"
                seen.add(n); names[ci] = n
            if len(names) < 2:
                continue
            rec, shw, adr = [], [], []
            for r in body:
                lab = rows[r].get(min(rows[r]))
                lab = str(lab.shown).strip() if lab is not None and min(rows[r]) == first else ""
                rec.append({"row_label": lab, **{n: rows[r][ci].stored if ci in rows[r] else None for ci, n in names.items()}})
                shw.append({"row_label": lab, **{n: rows[r][ci].shown if ci in rows[r] else None for ci, n in names.items()}})
                adr.append({"row_label": f"{sheet}!A{r}", **{n: f"{sheet}!{rows[r][ci].addr}" if ci in rows[r] else None for ci, n in names.items()}})
            above = [r for r in order if r < hr][-3:]
            title = " / ".join(str(rows[r][min(rows[r])].shown).strip()[:80] for r in above)
            a1 = str(rows[order[0]][min(rows[order[0]])].shown).strip() if order else ""   # the sheet's own title
            if a1 and a1[:80] not in title:
                title = a1[:160] + " / " + title
            label = str(rows[hr][first].shown).strip()[:40]
            t = Table("", sid, f"sheet {sheet}, block '{label}' (header row {hr})", pd.DataFrame(rec),
                      shown=pd.DataFrame(shw), addr=pd.DataFrame(adr), title=title)
            t.notes = total_rows(t.df)
            out.append(t)
        if not any(x.sid == sid and x.where.startswith(f"sheet {sheet},") for x in out) and order:
            hr = order[0]                        # a flat sheet: its first row is the header whatever it looks like ('Year |
            hd = rows[hr]                        # Average FBE claims', 'X1 .. Y2', an all-text ReadMe); 72 Test citations of
            body = [r for r in order[1:] if rows[r]]   # 3 workbooks gave no table at all (sweep 2026-11-07)
            if len(hd) >= 2 and all(not isinstance(c.stored, (int, float)) for c in hd.values()) and len(body) >= 1:
                names, seen = {}, set()
                for ci, c in sorted(hd.items()):
                    n = str(c.shown).strip() or f"col{ci}"
                    n = n if n not in seen else f"{n} ({ci})"
                    seen.add(n); names[ci] = n
                first = min(hd)
                lab = lambda r: str(rows[r][first].shown).strip() if first in rows[r] else ""
                rec = [{"row_label": lab(r), **{n: rows[r][ci].stored if ci in rows[r] else None for ci, n in names.items()}} for r in body]
                shw = [{"row_label": lab(r), **{n: rows[r][ci].shown if ci in rows[r] else None for ci, n in names.items()}} for r in body]
                adr = [{"row_label": f"{sheet}!A{r}", **{n: f"{sheet}!{rows[r][ci].addr}" if ci in rows[r] else None for ci, n in names.items()}} for r in body]
                t = Table("", sid, f"sheet {sheet}, flat table (header row {hr})", pd.DataFrame(rec),
                          shown=pd.DataFrame(shw), addr=pd.DataFrame(adr), title=str(sheet))
                t.notes = total_rows(t.df)
                out.append(t)
    return out


def total_rows(df):
    """{row_label: note} for rows whose numbers equal the sum of the other rows (within 0.5% in most columns):
    a total row, whatever language its label is in (Yhteensä, Insgesamt, Total)."""
    x = df.drop(columns="row_label").apply(pd.to_numeric, errors="coerce")
    notes = {}
    for i in x.index:
        others = x.drop(index=i)
        s_, v = others.sum(min_count=1), x.loc[i]
        ok = (v.notna() & s_.notna() & (s_.abs() > 0))
        if ok.sum() >= 2 and ((v[ok] - s_[ok]).abs() <= 0.005 * s_[ok].abs()).mean() >= 0.8:
            notes[str(df.loc[i, "row_label"])] = "= sum of the other rows: a total"
    return notes


def _sheet_score(t, words):
    """Question words in the sheet's title count 3, in its headers and row labels 1: a long table of area names
    matched the question's place words and pushed the titled sheet out (41108499: bus03 'Passenger kilometres' 9th of 8)."""
    head = (t.where + " " + t.title).lower()
    body = (" ".join(map(str, t.df.columns)) + " " + " ".join(t.df["row_label"].astype(str))).lower()
    return sum(3 if w in head else 1 for w in words if w in head or w in body)


STOP = {"of", "the", "and", "a", "an", "on", "in", "for", "to", "at", "as", "is"}


def _stems(text):
    return words(text, chars="a-zà-ÿ", min_len=2, stem=5, stop=STOP)


def _measure_score(t, qs):
    """The sheet's measure (its title before ' on / by / for / in ', '(' or ':') against the question: +1 per measure
    word the question has, -1 per measure word it lacks, 0 when under half of it matches (another language). 'Passenger kilometres'
    beats 'Vehicle kilometres' for a passenger-kilometre question, and 'Passenger journeys' beats 'Passenger journeys per
    head of population' (41108499, 2e0fb2b9, syn21-23: five word-count and model-pick variants could not separate them)."""
    head = _stems(re.split(r"\s(?:on|by|for|in)\s|\(|:|,", sheet_title(t), maxsplit=1)[0])
    hit = len(head & qs)
    return hit - len(head - qs) if hit and 2 * hit >= len(head) else 0    # under half matched: another language or
                                                                          # another measure ('Energieverbrauch nach Stadt')


def _names(question):
    """Capitalised words that are not a sentence start: the places and groups a question names (Northtown, London)."""
    return {w.lower() for w in re.findall(r"(?<![.?!]\s)(?<!^)\b([A-ZÀ-Ý][a-zà-ÿ]{2,})", question.strip())}


def _name_hits(t, names):
    """Named places found in a block's label, its columns or its row labels: a German-titled energy block still holds
    'Northtown' (syn17-20, 2026-11-07: twelve English bus titles outranked it on word counts)."""
    cells = " ".join([t.where] + [str(c) for c in t.df.columns] + list(t.df["row_label"].astype(str))).lower()
    return sum(n in cells for n in names)


def records_json(sid):
    """A JSON file that is a list of records -> a table (nested fields flattened one level, lists and dicts as text);
    None for anything else (metadata dicts, GeoJSON). pyogrio rejects these files, so they were dropped before."""
    try:
        d = json.loads(open(tools.path(sid), encoding="utf-8").read())
    except Exception:
        return None
    if not (isinstance(d, list) and len(d) >= 1 and all(isinstance(x, dict) for x in d[:50])):
        return None
    df = pd.json_normalize(d, max_level=1)
    for c in df.columns:
        if df[c].map(lambda v: isinstance(v, (list, dict))).any():
            df[c] = df[c].map(lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v)
    return df


def case_tables(sids, crs_hint=None, question="", max_sheet_blocks=8, measure_question=None):
    out, blocks = [], []
    for sid in sids:
        f = tools.name(sid).lower()
        try:
            if f.endswith((".xlsx", ".xls", ".ods")):
                blocks += sheet_tables(sid)
                continue
            if f.endswith((".csv", ".tsv")) or (f.endswith(".txt") and not f.startswith(("readme", "source"))
                                               and "," in tools.text(sid)[:300].splitlines()[0]):
                out.append(Table("", sid, "", tools.table(sid)))
            elif f.endswith(".zip"):                     # GTFS feeds and other zipped tables: one table per text member
                import zipfile
                with zipfile.ZipFile(tools.path(sid)) as z:
                    members = [m for m in z.namelist() if m.lower().endswith((".txt", ".csv")) and not m.endswith("/")]
                for mem in members:
                    try:
                        out.append(Table("", sid, f"member {mem}", tools.zip_table(sid, mem)))
                    except Exception:
                        continue
            elif f.endswith(".json") and not f.endswith(".geojson") and records_json(sid) is not None:
                out.append(Table("", sid, "", records_json(sid)))   # a list of records (DLR.json, records.json, ...)
            elif f.endswith((".geojson", ".gpkg", ".gml", ".json")) and not f.endswith("pagemap.json"):
                for layer in tools.layers(sid):
                    g = tools.vector(sid, layer)
                    d = pd.DataFrame(g.drop(columns="geometry"))
                    try:
                        gm = g.geometry if (g.crs is not None and g.crs.is_projected) else g.geometry.to_crs(crs_hint or g.estimate_utm_crs())
                        kinds = set(g.geom_type.dropna())
                        if kinds & {"Polygon", "MultiPolygon"}:
                            d["_area_m2"] = gm.area.values
                            d["_area_ha"] = gm.area.values / 1e4
                        if kinds & {"LineString", "MultiLineString"}:
                            d["_length_m"] = gm.length.values
                    except Exception:
                        pass
                    out.append(Table("", sid, f"layer {layer}", d))
            elif f.endswith((".sqlite", ".db", ".gpkg3")):
                import sqlite3
                con = sqlite3.connect(tools.path(sid))
                import graphtables
                if graphtables.is_graph(con):            # a property graph: per-label node and per-type edge tables, the
                    split = lambda x: re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", x)   # "OsmRoad", "ENRICHED_BY"
                    qs = _stems(split(measure_question or question))   # ones whose name the question's words name
                    tabs = graphtables.graph_tables(sid)                # (raw nodes/edges are JSON text per row)
                    common = set.intersection(*[_stems(" ".join(map(str, d.columns))) for _, d in tabs])
                    df = {}                              # a name word in 8 tables ("osm") says less than one in 1
                    for nm, _ in tabs:
                        for w in _stems(split(nm.split(" (")[0])):
                            df[w] = df.get(w, 0) + 1
                    qids = set(re.findall(r"\b\d{4,}\b", question))   # "woodland relation 76186": the table holding it
                    def gscore(item):                    # name words count 3, columns only where they set a table apart
                        nm, d = item
                        own = _stems(split(nm.split(" (")[0]))
                        held = any(d[c].astype(str).isin(qids).any() for c in ("osm_id", "original_id", "id") if c in d) if qids else False
                        return sum(6 / df[w] for w in own & qs) + len((_stems(" ".join(map(str, d.columns))) - common) & qs) + 10 * held
                    ranked = sorted(tabs, key=lambda it: -gscore(it))
                    for nm, d in ranked[:6]:
                        out.append(Table("", sid, f"table {nm}", d))
                    continue
                for (name,) in con.execute("select name from sqlite_master where type='table'"):
                    if not name.startswith(("sqlite_", "gpkg_", "rtree_")):
                        out.append(Table("", sid, f"table {name}", pd.read_sql(f'select * from "{name}"', con)))
            elif f.endswith(".xml"):                     # record XML (NeTEx): one table per id-bearing element type, the
                import xmltables                          # ones whose names the question's words name
                if not xmltables.is_record_xml(sid):
                    continue
                split = lambda x: re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", x)
                qs = _stems(split(measure_question or question))
                tabs = sorted(xmltables.element_tables(sid).items(), key=lambda it: -len(_stems(split(it[0])) & qs))
                for nm, d in tabs[:4]:
                    if _stems(split(nm)) & qs:
                        out.append(Table("", sid, f"elements {nm}", d))
            elif f.endswith(".ifc"):                     # IfcSpace entities with their properties and areas
                import ifctables
                out.append(Table("", sid, "IfcSpace entities", ifctables.space_table(sid)))
        except Exception:
            continue
    if blocks:                                   # many sheets x blocks: keep the ones the question's words point at
        words = {w for w in re.findall(r"[a-zà-ÿ0-9]{4,}", question.lower())}
        qs = _stems(measure_question or question)     # the question alone: Context words are not the measure
        names = _names(measure_question or question)
        blocks = sorted(blocks, key=lambda t: (-_measure_score(t, qs), -_name_hits(t, names), -_sheet_score(t, words)))
        out += blocks[:max_sheet_blocks]
    dated = bool(DATE_PART_Q.search(measure_question or question))   # only when the question (not Context: "supplied 2026-06-23") names a year or month: 6 extra columns
    for i, t in enumerate(out):                          # on every dated table moved the dev09n plan off its area sum
        t.tid = f"T{i + 1}"
        if dated and t.shown is None and len(t.df) <= 1_000_000:   # a date column's year and month as their own columns: "in 2012"
            for c in [c for c in t.df.columns if re.search(r"date|day|time|stamp", str(c), re.I)]:   # was matched to the
                s = t.df[c]                               # row id 'instant' == 2012 (Test 8bf7bd6f)
                if s.dtype.kind in "biufc" or s.isna().all():
                    continue
                d = _todate(s)
                if d.notna().mean() >= 0.9:
                    t.df[f"{c} year"] = d.dt.year.astype("Int64").astype(str)
                    t.df[f"{c} month"] = d.dt.month.astype("Int64").astype(str)
        for c in t.df.columns[t.df.dtypes == object]:  # a list or dict cell (nested JSON) is unhashable: nunique and
            if t.df[c].map(lambda x: isinstance(x, (list, dict, set))).any():   # value_counts raised TypeError on 3 of
                t.df[c] = t.df[c].map(lambda x: json.dumps(x, default=str) if isinstance(x, (list, dict, set)) else x)  # the first 29 Test rows
        t.numeric = [c for c in t.df.columns if c != "row_label" and pd.to_numeric(t.df[c], errors="coerce").notna().mean() > 0.6]
    return out


def candidate_predicates(tables, question, limit=40):
    """-> (shown, allowed). `T1.field == 'value'` for values that occur in a field and match the question text (whole value inside the
    question, or a question token equal to the value), longest first; the model can only filter on these."""
    q = re.sub(r"[\w.-]+\.(csv|tsv|txt|geojson|gpkg|json|xlsx|ods|sqlite|db|pdf|md|zip|tif|laz|ifc)\b", " ", question.lower())
    q = re.sub(r"[$€£]\s?\d[\d,.]*|\d[\d,.]*\s?(?:%|percent\b|per cent\b|m²|m2\b|m\b|km\b|kwh\b|mwh\b|gwh\b|ha\b|kw\b|€)", " ", q)
    # a measured quantity is a threshold, not a value to match: '50%' became stammumfg == '50' (Test 0193ab0c)
    q = re.sub(r"\bhow (?:many|much|often|long|far)\b|\b(?:at least|at most) (?:one|once)\b|\b(?:many|much|most|least|more|fewer|"
               r"less|any|all|each|every|none|some|several|few)\b", " ", q)   # quantifiers, not values: "how many" became osm_roof_shape == 'many' (48fc0042)
    toks = {w for w in re.findall(r"[\w/.-]+", q) if len(w) >= 2}   # file names removed: tpo-groups.csv is not value 'group'
    toks |= {w.rstrip(".") for w in toks if re.fullmatch(r"(?=.*[a-z])(?=.*\d)[\w/-]+\.", w)}   # a code before a full stop
    # ('in ward A1.' never offered A1, synth2); a number or short word there stays out: '07:25.' is not stop_sequence 25,
    # 'division by 67.' is not cnt 67, 'it.' is not osm_office 'it' (Test rows 129e782e, d28c224c, 6a453029)
    cands = []
    for t in tables:
        for c in t.df.columns:
            s = t.df[c]
            if s.dtype.kind == "f" and s.nunique(dropna=True) <= 50:   # 'X1 = 0.98 and X7 = 0.10': a float value only
                for n in re.findall(r"(?<![\w])" + re.escape(str(c).lower()) + r"\s*(?:=|equal to|equals|is|of)\s*(-?\d+(?:\.\d+)?)", q):
                    hit = [v for v in s.dropna().unique() if abs(float(v) - float(n)) < 1e-9]   # next to its column's
                    if hit:                      # name; floats were never offered, so the plan could not filter (094b1a00)
                        cands.append((len(n) + len(str(c)), f"{t.tid}.{c} == {str(hit[0])!r}"))
                continue
            if s.dtype.kind in "fc" or s.nunique(dropna=True) > MAX_DISTINCT:
                continue
            if s.dtype.kind in "iu" and s.is_unique and s.is_monotonic_increasing and len(s) > 20:
                continue                         # a row counter ('instant', 'FID') is not a value to filter on (8bf7bd6f)
            for v in s.dropna().astype(str).unique():
                lv = v.strip().lower()
                if lv in {"nan", "none", "true", "false", ""}:
                    continue
                if len(lv) < 2:                  # 'ward C', 'bikes_allowed equal to 1': a one-character value counts
                    names = {str(c).lower(), str(c).lower().replace("_", " "), str(c).lower().split(".")[-1]}   # only next to its column's name
                    if any(re.search(r"(?<![\w])" + re.escape(n) + r"\s*(?:equal to|equals|=|is|of)?\s*['\"]?" + re.escape(lv) + r"(?![\w])", q)
                           for n in names):
                        cands.append((1, f"{t.tid}.{c} == {v.strip()!r}"))
                    continue
                head = re.sub(r"\s*[(\[].*$", "", lv)    # 'poor (severe defects)': the label before its gloss (Test 04bdf36c)
                if lv in toks or (len(lv) >= 4 and re.search(r"(?<![\w])" + re.escape(lv) + r"(?![\w])", q)):   # whole words: 'groups' is not 'group' 
                    cands.append((len(lv), f"{t.tid}.{c} == {v.strip()!r}"))
                elif (head != lv and len(head) >= 3 and not re.search(r"\d", lv[len(head):])   # a text gloss, not WKT
                      and re.search(r"(?<![\w])" + re.escape(head) + r"(?![\w])", q)):        # coordinates (dev01n)
                    cands.append((len(head), f"{t.tid}.{c} == {v.strip()!r}"))
    for t in tables:                             # a sheet block's rows are named in the sheet's language (Yhteensä =
        if t.shown is not None:                  # total): offer every row label, the model maps the meaning
            for v in t.df["row_label"].astype(str).unique()[:40]:
                if v.strip():
                    cands.append((0, f"{t.tid}.row_label == {v.strip()!r}"))
    cands = _one_column_per_number(cands, question)
    cands = sorted(set(cands), key=lambda x: (-x[0], x[1]))     # ties by text: a set's order changes per process
    keep = [c for n, c in cands if n > 0][:limit]
    return keep, keep + [c for n, c in cands if n == 0 and c not in keep][:120]


def _column_named(col, question):
    """The question names the column: its name as written, with spaces, or every word of it ('casualty_type 23',
    'tree code 607')."""
    q, name = question.lower(), str(col).lower().split(".")[-1]
    parts = [w for w in re.split(r"[\W_]+", name) if len(w) >= 3]
    return (re.search(r"(?<![\w])" + re.escape(name) + r"(?![\w])", q) is not None or name.replace("_", " ") in q
            or bool(parts) and all(re.search(r"(?<![a-z])" + re.escape(w), q) for w in parts))


def _one_column_per_number(cands, question):
    """A number of the question that occurs in two or more columns is a filter only on a column the question names.
    '308 pedestrian casualties' was offered as first_road_number == '308' and second_road_number == '308', 'casualty_type
    23' also as police_force == '23' and age_of_casualty == '23', '29 February' as casual == '29' and cnt == '29'; the 3B
    took them all, and the 0 rows they select became the answer (Test e8578025 '0 collisions', ae4f7601) or a useless
    evidence line (about 11 of 80 structured transport rows). A year is a filter on a year or date column."""
    by = {}
    for n, c in cands:
        pp = _parse_pred(c)
        if n > 0 and pp and re.fullmatch(r"\d+(?:\.\d+)?", pp[2]) and pp[1] != "row_label":
            by.setdefault(pp[2], []).append((n, c, pp[1]))
    drop = set()
    for v, group in by.items():
        if len({col for _, _, col in group}) < 2:
            continue
        year = re.fullmatch(r"(?:19|20)\d\d", v) is not None
        for n, c, col in group:
            if not (_column_named(col, question) or year and re.search(r"year|date|yr", str(col), re.I)):
                drop.add((n, c))
    return [x for x in cands if x not in drop]


def numbers(question):
    return sorted({float(x.replace(",", "")) for x in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?![\w])", question)
                   if x.replace(",", "").replace(".", "", 1).isdigit()})


def _parse_pred(p):
    m = re.match(r"(T\d+)\.(.+?) == (['\"])(.*)\3$", p)
    return (m.group(1), m.group(2), m.group(4)) if m else None


def _mask(t, preds, num_preds):
    m = pd.Series(True, index=t.df.index)
    desc = []
    for p in preds:
        pp = _parse_pred(p)
        if not pp or pp[0] != t.tid or pp[1] not in t.df.columns:
            continue
        m &= t.df[pp[1]].astype(str).str.strip() == pp[2]
        desc.append(f"{pp[1]} = {pp[2]!r}")
    for npd in num_preds:
        c, cmp, v = npd.get("field"), npd.get("cmp"), npd.get("value")
        if c not in t.df.columns or cmp not in (">=", ">", "<=", "<", "=="):
            continue
        x = pd.to_numeric(t.df[c], errors="coerce")
        m &= {">=": x >= v, ">": x > v, "<=": x <= v, "<": x < v, "==": x == v}[cmp]
        desc.append(f"{c} {cmp} {v:g}")
    return m, desc


MAX_Q = re.compile(r"\b(?:largest|highest|biggest|greatest|maximum|tallest|longest|peak)\b", re.I)
MIN_Q = re.compile(r"\b(?:smallest|lowest|minimum|shortest|fewest)\b", re.I)
MEAN_Q = re.compile(r"\b(?:mean|average)\b", re.I)
SUM_Q = re.compile(r"\b(?:total|sum|combined|altogether)\b", re.I)
AREA_Q = re.compile(r"footprint|square met|\bm²|\bm2\b|hectare|\barea\b", re.I)


def measure_column(df, question):
    """The numeric column the question names most (stems shared with its name), or _area_m2 for a footprint / square-metre
    question; None when no numeric column shares a stem."""
    qs = _stems(question)
    best, score = None, 0
    for c in df.columns:
        if c == "row_label" or not pd.api.types.is_numeric_dtype(df[c]) or pd.api.types.is_bool_dtype(df[c]):
            continue
        sc = len(_stems(str(c)) & qs) + (2 if c in ("_area_m2", "_area_ha") and AREA_Q.search(question) else 0)
        if sc > score:
            best, score = c, sc
    return best


def execute(op, tables):
    """One operation -> {"what", "value", "rows", "provenance"} or {"error"}; never raises."""
    by = {t.tid: t for t in tables}
    t = by.get(op.get("table"))
    fld = op.get("field")
    if t is not None and fld not in (None, "none") and fld not in t.df.columns:   # the field names the table
        t = next((x for x in tables if fld in x.df.columns), t)
    if t is None:
        return {"error": "no such table"}
    kind = op.get("op")
    if kind == "count_distinct" and any((_parse_pred(p) or (0, 0))[1] == fld for p in op.get("where", [])):
        kind = "count"                           # distinct values of a column its own filter fixes is always 1: a record
                                                 # count (synth2 "how many Tilia cordata in ward A1": 1.00, not 14)
    m, desc = _mask(t, [] if kind == "column_profile" else op.get("where", []), op.get("numeric_where", []))
    rows = t.df[m]                               # a column profile is the whole column (06ac27b3 got a November copy)
    cond = " and ".join(desc) or "all rows"
    prov = f"{t.locator}, rows where {cond}"
    need_field = kind not in ("count", "share", "lookup") and not (kind == "group_stat" and fld in (None, "none", "(number of records)"))
    if need_field and fld not in t.df.columns:
        return {"error": f"{kind} needs a field of {t.tid}", "also": context_stats(t, rows, fld), "provenance": prov, "sid": t.sid,
                "what": f"rows of {t.tid} where {cond}"}
    col = rows[fld] if need_field else None
    try:
        if kind == "count":
            val = int(len(rows))
        elif kind == "share":
            val = {"matching_rows": int(len(rows)), "table_rows": int(len(t.df)), "percent": 100.0 * len(rows) / max(len(t.df), 1)}
            if fld in t.df.columns and op.get("where"):   # "using only rows with a recorded condition": the non-blank
                nb = int((~_blank(t.df[fld])).sum())     # denominator beside the all-rows one (Test 04bdf36c); never
                if len(rows) <= nb < len(t.df):          # without a filter (dd3d19ec printed 106.89%)
                    val.update(nonblank_rows=nb, percent_of_nonblank=100.0 * len(rows) / nb, nonblank_field=fld)
        elif kind == "count_distinct":
            val = int(col[~_blank(col)].astype(str).str.strip().nunique())
        elif kind == "most_common":
            vc = col[~_blank(col)].astype(str).str.strip().value_counts()
            val = {"top": [{"value": k, "count": int(n), "percent_of_rows": 100.0 * n / max(len(rows), 1)} for k, n in vc.head(5).items()],
                   "rows": int(len(rows)), "distinct": int(len(vc))}
        elif kind == "group_stat":               # "which month had the most rentals": the measure per group, ranked
            by_, stat = op.get("field2"), op.get("stat", "sum")
            if by_ not in t.df.columns:
                return {"error": "group_stat needs field2"}
            keys = rows[by_].astype(str).str.strip()
            if fld in (None, "none", "(number of records)"):
                g = keys.value_counts(); stat = "count"
            else:
                g = pd.to_numeric(col, errors="coerce").groupby(keys).agg(stat).dropna()
            g = g.sort_values(ascending=op.get("order") == "asc")
            val = {"top": [{"group": k, "value": float(v)} for k, v in g.head(5).items()], "groups": int(len(g)),
                   "stat": stat, "by": by_, "order": op.get("order", "desc")}
        elif kind in ("sum", "mean", "min", "max"):
            x = pd.to_numeric(col, errors="coerce").dropna()
            if x.empty or fld == "row_label":        # a sheet's row labels are years and names, never a quantity
                return {"error": f"{fld} has no numeric values in those rows", "also": context_stats(t, rows, fld),
                        "provenance": prov, "sid": t.sid, "what": f"rows of {t.tid} where {cond}"}
            val = {"value": float(getattr(x, kind)()), "n_numeric": int(len(x)), "rows": int(len(rows))}
        elif kind == "list_values":
            u = col[~_blank(col)].astype(str).str.strip().unique()
            val = {"values": sorted(u.tolist())[:25], "distinct": int(len(u))}
        elif kind == "lookup":
            val = {"rows": rows.head(5).replace({np.nan: None}).to_dict("records"), "matching_rows": int(len(rows))}
        elif kind == "count_blank":
            b = _blank(col)
            val = {"blank_or_null": int(b.sum()), "null": int(col.isna().sum()), "rows": int(len(rows))}
            lab = next((c for c in rows.columns if c != fld and rows[c].dtype.kind not in "biufcmM"
                        and not _blank(rows[c]).all()), None)   # which rows: 'Which 2025 entry has no Previous Rating?' is
            if lab is not None and 0 < b.sum() <= 15:            # Swan Leisure, not '1 record' (6676a336); 'which months are
                labs = rows.loc[b, lab].astype(str).str.strip().tolist()                  # blank' (e19d4f2f)
                tot = [x for x in labs if re.match(r"(?i)^(grand )?totals?\b|^sum\b|^yhteens|^gesamt|^summe", x)]
                val["blank_labels"] = [x for x in labs if x not in tot]; val["label_field"] = lab
                if tot:                                  # 'Totals' blank too: 8 blank months, not 9 (e19d4f2f)
                    val["blank_total_rows"] = tot
        elif kind == "column_profile":          # a named column: populated rows, sum, total row, extremes (totals apart)
            lab = next((c for c in rows.columns if c != fld and rows[c].dtype.kind not in "biufcmM"), None)
            xs = pd.to_numeric(col, errors="coerce")
            tot = pd.Series(False, index=rows.index)
            for i in xs.dropna().index:          # a total row is the sum of the others, in any language and with no label
                rest = xs.drop(i).sum()          # (Totals, Yhteensä, Gesamt); the label test only catches a blank total
                if len(xs.dropna()) >= 3 and rest and abs(xs[i] - rest) <= 0.005 * abs(rest):
                    tot[i] = True
            if lab is not None:
                tot |= rows[lab].astype(str).str.strip().str.match(r"(?i)^(grand )?totals?\b|^sum\b|^all\b|^yhteens|^gesamt|^summe")
            body = col[~tot]
            x = pd.to_numeric(body, errors="coerce")
            tv = pd.to_numeric(col[tot], errors="coerce").dropna()
            name = (lambda i: str(rows[lab][i]).strip()) if lab is not None else (lambda i: f"row {i + 1}")
            val = {"field": str(fld), "filled": int((~_blank(body)).sum()), "rows": int(len(body)), "sum": float(x.sum()) if x.notna().any() else None,
                   "total_row": float(tv.iloc[0]) if len(tv) else None, "total_label": str(rows[lab][tot].iloc[0]).strip() if len(tv) and lab else None,
                   "max": (name(x.idxmax()), float(x.max())) if x.notna().any() else None,
                   "min": (name(x.idxmin()), float(x.min())) if x.notna().any() else None}
        elif kind == "count_duplicates":
            s = col[~_blank(col)].astype(str).str.strip()
            vc = s.value_counts(); d = vc[vc > 1]
            val = {"duplicated_values": int(len(d)), "rows_in_duplicates": int(d.sum()), "examples": {k: int(v) for k, v in d.head(5).items()}}
        elif kind == "only_in_first":
            t2 = by.get(op.get("table2"))
            f2 = op.get("field2") if op.get("field2") not in (None, "none") else fld
            if t2 is None or f2 not in t2.df.columns:
                return {"error": "only_in_first needs table2 with that field"}
            a = set(col[~_blank(col)].astype(str).str.strip()); b = set(t2.df[f2][~_blank(t2.df[f2])].astype(str).str.strip())
            val = {"only_in_first": len(a - b), "only_in_second": len(b - a), "in_both": len(a & b),
                   "examples_first": sorted(a - b)[:5], "examples_second": sorted(b - a)[:5]}
            prov += f"; compared with {t2.locator}, field {f2}"
        elif kind == "change":
            f2 = op.get("field2") if op.get("field2") not in (None, "none") else None
            if f2 is not None and f2 in t.df.columns and len(rows):
                a_i = b_i = rows.index[0]; fa, fb = fld, f2
            else:
                m2, d2 = _mask(t, op.get("where2", []), [])
                rows2 = t.df[m2]
                if not len(rows) or not len(rows2) or not op.get("where2"):
                    return {"error": "change needs field2, or where and where2 rows", "also": context_stats(t, rows, fld),
                            "provenance": prov, "sid": t.sid, "what": f"rows of {t.tid} where {cond}"}
                a_i, b_i, fa, fb = rows.index[0], rows2.index[0], fld, fld
                prov += f" -> rows where {' and '.join(d2)}"
            def num(df, i, c):
                return pd.to_numeric(pd.Series([df.loc[i, c]]).astype(str).str.replace(",", "").str.strip(), errors="coerce").iloc[0]
            val = {}
            for kind_v, df in (("stored", t.df), ("displayed", t.shown)):
                if df is None:
                    continue
                x, y = num(df, a_i, fa), num(df, b_i, fb)
                if pd.notna(x) and pd.notna(y):
                    val[kind_v] = {"from": float(x), "to": float(y), "difference": float(y - x),
                                   "percent_change": float(100 * (y - x) / x) if x else None, "ratio": float(y / x) if x else None}
            if not val:
                return {"error": "the two cells are not numbers"}
            if t.addr is not None:
                val["cells"] = [t.addr.loc[a_i, fa], t.addr.loc[b_i, fb]]
                prov = f"{tools.name(t.sid)}, {val['cells'][0]} -> {val['cells'][1]}"
        elif kind == "date_diff_days":
            f2 = op.get("field2")
            if f2 not in t.df.columns:                # the matched rows still carry every date pair (context_stats)
                return {"error": "date_diff_days needs field2", "also": context_stats(t, rows, fld), "provenance": prov,
                        "sid": t.sid, "what": f"rows of {t.tid} where {cond}"}
            a = _todate(rows[fld]); b = _todate(rows[f2])
            d = (b - a).dt.days.dropna()
            val = {"days": [int(x) for x in d.head(5)], "from": [str(x.date()) for x in a.dropna().head(5)],
                   "to": [str(x.date()) for x in b.dropna().head(5)], "rows": int(len(rows))}
        else:
            return {"error": f"unknown op {kind}"}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {str(e)[:120]}", "also": context_stats(t, rows, fld), "provenance": prov,
                "sid": t.sid, "what": f"rows of {t.tid} where {cond}"}
    what = f"{kind} of {fld} in {t.tid}" if need_field else f"{kind} in {t.tid}"
    return {"what": what + f" where {cond}", "value": val, "also": context_stats(t, rows, fld), "rows": int(len(rows)),
            "provenance": prov, "sid": t.sid, "field": fld if need_field else None, "op": kind}


def _todate(s):
    """ISO dates year-first, others day-first: dayfirst=True read '2022-12-04' as 12 April (syn25, 735 days for 499)."""
    iso = s.astype(str).str.match(r"^\d{4}-\d{2}-\d{2}")
    try:
        return pd.to_datetime(s.where(iso), errors="coerce", format="mixed").fillna(
            pd.to_datetime(s.where(~iso), errors="coerce", dayfirst=True))
    except (ValueError, TypeError):              # offsets mixed within the column ('+02:00' and 'Z'): raised and stopped
        return pd.to_datetime(s.where(iso), errors="coerce", format="mixed", utc=True).fillna(   # the whole run (SQLite
            pd.to_datetime(s.where(~iso), errors="coerce", dayfirst=True, utc=True))              # d04f0ac0); compare in UTC


def _dates(s):
    if s.dtype.kind in "biufc":
        return None
    d = _todate(s)
    return d if d.notna().sum() >= max(1, 0.6 * s.notna().sum()) else None


def context_stats(t, rows, fld):
    """Everything about these rows and this field that a question could want, so a near-miss op still carries the
    answer: counts (records, blank, non-blank, distinct), numeric summary, areas in m2/ha/km2, and for up to five rows
    the rows themselves with the day difference between every pair of date fields."""
    out = {"records": int(len(rows)), "table_records": int(len(t.df)), "percent_of_table": 100.0 * len(rows) / max(len(t.df), 1)}
    if fld in t.df.columns:
        col = rows[fld]; b = _blank(col)
        vals = col[~b].astype(str).str.strip()
        out.update(blank_or_null=int(b.sum()), non_blank=int((~b).sum()), distinct=int(vals.nunique()),
                   top_values={k: int(n) for k, n in vals.value_counts().head(3).items()})
        x = pd.to_numeric(col, errors="coerce").dropna() if fld != "row_label" else pd.Series(dtype=float)
        if len(x):
            out.update(sum=float(x.sum()), mean=float(x.mean()), min=float(x.min()), max=float(x.max()), n_numeric=int(len(x)))
            if fld == "_area_m2":
                out.update(sum_ha=float(x.sum()) / 1e4, sum_km2=float(x.sum()) / 1e6, mean_ha=float(x.mean()) / 1e4)
    if 0 < len(rows) <= 5:
        out["rows"] = rows.replace({np.nan: None}).to_dict("records")
        dcols = [(c, _dates(rows[c])) for c in rows.columns]
        dcols = [(c, d) for c, d in dcols if d is not None]
        diffs = {}
        for i, (c1, d1) in enumerate(dcols):
            for c2, d2 in dcols[i + 1:]:
                dd = (d2 - d1).dt.days.dropna()
                if len(dd):
                    diffs[f"{c1} -> {c2}"] = [int(v) for v in dd]
        if diffs:
            out["days_between_dates"] = diffs
    return out


def _labels(labs):
    """Row labels once each, in order; runs of consecutive years as 2005-2025."""
    out, seen = [], set()
    for x in labs:
        if x not in seen:
            seen.add(x); out.append(x)
    res, i = [], 0
    while i < len(out):
        j = i
        while j + 1 < len(out) and out[j].isdigit() and out[j + 1].isdigit() and int(out[j + 1]) == int(out[j]) + 1:
            j += 1
        res.append(f"{out[i]}-{out[j]}" if j - i >= 2 else ", ".join(out[i:j + 1]))
        i = j + 1
    return ", ".join(res)


def _examples(s):
    ex = s.dropna().astype(str).str.strip()
    ex = ex[ex != ""].unique()[:3]
    if not len(ex):
        return " (always blank)"
    geo = [re.match(r"\s*(multi)?(point|polygon|linestring)\b", e, re.I) for e in ex]
    if all(geo):                                 # coordinates tell the planner nothing; the geometry type does
        return f" ({geo[0].group(0).strip().title()} geometry)"
    if all(re.match(r"https?://", e) for e in ex):
        return " (URLs)"
    return f" (e.g. {', '.join(e[:24] for e in ex)})"


def describe(tables, max_cols=40):
    """One line per table. A table whose columns (and row labels) repeat an earlier one is named, not re-described:
    the km and mile versions of a sheet, or a CSV and the GeoPackage layer of the same records."""
    lines, sig_of = [], {}
    segs = [[x.strip() for x in t.title.split(" / ")] for t in tables if t.shown is not None]
    common = set.intersection(*map(set, segs)) if len(segs) >= 2 else set()   # the publisher line every sheet repeats
    def title(t):
        return " / ".join(x for x in (y.strip() for y in t.title.split(" / ")) if x not in common)[:120]
    for t in tables:
        labs = list(t.df["row_label"].astype(str)) if t.shown is not None else []
        sig = (tuple(map(str, t.df.columns)), tuple(dict.fromkeys(labs)))
        if sig in sig_of:
            lines.append(f"{t.tid} = {t.locator}" + (f" [{title(t)}]" if t.title else f": {len(t.df)} rows")
                         + f"; same fields as {sig_of[sig]}")
            continue
        sig_of[sig] = t.tid
        if t.shown is not None:                  # a sheet block: its title, rows and columns are what the model needs
            rep = " (each row label occurs more than once: one row per group)" if len(set(labs)) < len(labs) else ""
            labs = [f"{x} ({t.notes[x]})" if x in t.notes else x for x in dict.fromkeys(labs)][:40]
            lines.append(f"{t.tid} = {t.locator} [{title(t)}]: rows {_labels(labs)}{rep}; "
                         f"columns {[c for c in t.df.columns if c != 'row_label'][:40]}")
            continue
        cols = [f"{c}{_examples(t.df[c])}" for c in list(t.df.columns)[:max_cols]]
        lines.append(f"{t.tid} = {t.locator}: {len(t.df)} rows; fields: " + "; ".join(cols))
    return "\n".join(lines)


SYS = """You plan record operations that answer a question about municipal data. You do not compute anything: Python
runs the operations you choose on the tables listed. Choose 1-4 operations; each picks a table, an op and, where needed,
a field and predicates. Use only predicates from the PREDICATES list (they are the values that really occur in the
data), and numeric conditions only on numbers that appear in the question. Follow the guide's definitions (which
values a rule selects, records vs distinct keys). Every question gets at least one operation: for a yes/no about
meaning, read the record or cell it is about.
OPERATIONS:
""" + OP_DOC


def plan_schema(tables, preds, nums):
    tids = [t.tid for t in tables]
    fields = sorted({str(c) for t in tables for c in t.df.columns if not SECOND.match(str(c))}) + ["none"]
    numeric = sorted({str(c) for t in tables for c in t.numeric}) or ["none"]
    op = {"type": "object", "properties": {
        "op": {"type": "string", "enum": OPS},
        "table": {"type": "string", "enum": tids},
        "field": {"type": "string", "enum": fields},
        "where": {"type": "array", "items": {"type": "string", "enum": preds or ["none"]}, "maxItems": 4},
        "numeric_where": {"type": "array", "maxItems": 2, "items": {"type": "object", "properties": {
            "field": {"type": "string", "enum": numeric}, "cmp": {"type": "string", "enum": [">=", ">", "<=", "<", "=="]},
            "value": {"type": "number", "enum": nums or [0]}}, "required": ["field", "cmp", "value"]}},
        "where2": {"type": "array", "items": {"type": "string", "enum": preds or ["none"]}, "maxItems": 3},
        "table2": {"type": "string", "enum": tids + ["none"]},
        "field2": {"type": "string", "enum": fields}},
        "required": ["op", "table", "field", "where"]}
    return {"type": "object", "properties": {"ops": {"type": "array", "items": op, "minItems": 1, "maxItems": 4}}, "required": ["ops"]}


SECOND = re.compile(r"^\d{4} \(\d+\)$")      # '2023 (56)': a year header's second occurrence, another series (4abd19dd)


WEEKDAY_Q = re.compile(r"\bon (monday|tuesday|wednesday|thursday|friday|saturday|sunday)s?\b", re.I)
REGISTER_Q = re.compile(r"\bthe (\w+?)s? (?:register|schedule)\b", re.I)
GROUP_Q = re.compile(r"\b(?:which|what) ([\w -]{3,30}?) (?:had|has|have|saw|recorded|shows?|gets?|got) the (most|highest|largest|biggest|greatest|lowest|fewest|smallest|least)\b", re.I)
SUPER_Q = re.compile(r"(?<!\bat )\b(most|highest|largest|biggest|greatest|lowest|fewest|smallest|least)\b", re.I)   # not 'at least 2'
BLANK_Q = re.compile(r"\b(?:no|missing|blank|empty|without an?|lack(?:ing)? an?)\s+([\w-]+(?: [\w-]+)?)\s+(?:value|entry|field|recorded)", re.I)
DATE_PART_Q = re.compile(r"\b(?:19|20)\d\d\b|\b(?:month|year)s?\b|\b(?:january|february|march|april|june|july|august|september|october|november|december)\b|\b(?-i:May)\b", re.I)
FULL_Q = re.compile(r"\b(?:full|complete|fully populated|populated)\s+([\w-]+(?: [\w-]+)?)\s+column", re.I)
TOTAL_CHECK_Q = re.compile(r"\b(?:adding|add up|summing|sum of) the (?:months|rows|values|entries)\b|\brecomput\w*\b|\btotals? row\b", re.I)
PROFILE_Q = re.compile(r"\b(?:highest|lowest|peak|largest|smallest|maximum|minimum)\b(?: \w+){0,2} (?:entry|month|value|reading|row)\b", re.I)
POSITIVE_Q = re.compile(r"\bstrictly positive\b|\bpositive (?:values?|diameter|measurement|height|area|count|reading|number)s?\b|\bgreater than (?:zero|0)\b|\babove (?:zero|0)\b|\bnon-?zero\b", re.I)
DAYS_Q = re.compile(r"\bhow many (calendar |working )?days\b", re.I)
MOST_Q = re.compile(r"\bmost (common|frequent)\b|\bwhich \S+(?: \S+)? (?:appears|occurs) most\b|\bwhich \S+(?: \S+)? (?:has|have|had) the most\b", re.I)
PCT_Q = re.compile(r"\b(what|which) (percentage|percent|share|proportion)\b|\bwhat % of\b", re.I)
DISPLAYED_Q = re.compile(r"visibly formatted|as displayed|displayed values|displayed|as shown|as formatted", re.I)
RATIO = re.compile(r"\bper\b|\bratio\b|\baverage\b|\bdivid", re.I)
KEY_CHECK = re.compile(r"only in|present in (only )?one|missing from|absent from|\bjoin|in both|match(es)? (between|across)", re.I)


KIND = [(re.compile(r"\bgeopackage|\bgpkg\b", re.I), (".gpkg",)), (re.compile(r"\bgeojson\b", re.I), (".geojson",)),
        (re.compile(r"\bcsv\b", re.I), (".csv",)), (re.compile(r"\bjson\b", re.I), (".json",)),
        (re.compile(r"\bspreadsheet|\bworkbook|\bexcel\b", re.I), (".xlsx", ".xls", ".ods"))]


def join_pair(cands, question):
    """The two tables a join check compares: one per file kind the question names ("the point CSV", "the GeoPackage"),
    a CSV with a geometry column first when the question says point; else the first two."""
    pick = []
    for rx, ext in sorted(KIND, key=lambda k: (k[0].search(question) or re.search("$", question)).start()):
        if not rx.search(question):
            continue
        ts = [t for t in cands if tools.name(t.sid).lower().endswith(ext) and t not in pick]
        if re.search(r"\bpoint", question, re.I):
            ts.sort(key=lambda t: not any("geom" in str(c).lower() or str(c).lower() in ("x", "lon", "longitude") for c in t.df.columns))
        if ts:
            pick.append(ts[0])
    return pick[:2] if len(pick) >= 2 else cands[:2]


def retarget(op, tables):
    """The same operation on every other table that has its field and its predicate values: several files often share
    a field (reference, tree-preservation-order), and a plan's table choice is the weakest slot."""
    out = []
    for t in tables:
        if t.tid == op.get("table") or (op.get("field") not in (None, "none") and op.get("field") not in t.df.columns):
            continue
        where = []
        for p in op.get("where", []):
            pp = _parse_pred(p)
            if pp and pp[1] in t.df.columns and (t.df[pp[1]].astype(str).str.strip() == pp[2]).any():
                where.append(f"{t.tid}.{pp[1]} == {pp[2]!r}")
        if len(where) == len(op.get("where", [])):
            out.append(dict(op, table=t.tid, where=where))
    return out


UNIT = {"thousand": 1e3, "thousands": 1e3, "million": 1e6, "millions": 1e6, "billion": 1e9, "billions": 1e9}


def _unit(title):
    """The scale a sheet title states: '(millions)' -> 1e6; 1 when it states none."""
    m = re.search(r"\((thousands?|millions?|billions?)\)", title.lower()) or re.search(r"\b(thousands?|millions?|billions?)\b", title.lower())
    return UNIT[m.group(1)] if m else 1.0


def _cell(t, name, year, displayed, address=False):
    """The value for a place and a year, wherever the sheet puts them (place as column and year as row, or the
    reverse); the displayed text when the Context asks for it. None when the sheet has no such single cell."""
    df, sh = t.df, t.shown if displayed and t.shown is not None else t.df
    cols = [c for c in df.columns if str(c).strip().lower() == name]
    rows = df.index[df["row_label"].astype(str).str.strip().str.startswith(year)]
    if cols and len(rows) == 1:
        v = (t.addr if address and t.addr is not None else sh).loc[rows[0], cols[0]]
    else:
        cols = [c for c in df.columns if str(c).strip() == year]
        rows = df.index[df["row_label"].astype(str).str.strip().str.lower() == name]
        if not (cols and len(rows) == 1):
            return None
        v = (t.addr if address and t.addr is not None else sh).loc[rows[0], cols[0]]
    if address:
        return v
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return None


def ratio_of_measures(tables, question, displayed):
    """'Average X per Y from the X and Y totals': Python divides the named place's cell of the two best-matching sheets
    with different measures, scaled by the units their titles state (41108499: passenger-kilometres / passenger
    journeys; syn21-22). -> {label: dict(value, numerator, denominator, ...)} or {}."""
    qs, names = _stems(question), _names(question)
    years = re.findall(r"\b(?:19|20)\d{2}\b", question)
    sheets = [t for t in tables if t.shown is not None]
    ranked = sorted(sheets, key=lambda t: -_measure_score(t, qs))
    if not years or not names:
        return {}
    heads, pair = [], []
    for t in ranked:                              # the two best measures that hold a cell for a named place and year
        h = re.split(r"\s(?:on|by|for|in)\s|\(|:|,", sheet_title(t), maxsplit=1)[0].strip()
        if (_measure_score(t, qs) > 0 and h.lower() not in heads
                and any(_cell(t, n, years[-1], displayed) is not None for n in names)):
            heads.append(h.lower()); pair.append((t, h))
        if len(pair) == 2:
            break
    if len(pair) < 2:
        return {}
    (a, ha), (b, hb) = pair
    after = _stems(" ".join(re.findall(r"\bper\s+((?:\S+\s+){0,3}\S+)", question, re.I)))
    if len(_stems(ha) & after) > len(_stems(hb) & after):
        (a, ha), (b, hb) = (b, hb), (a, ha)      # "X per Y": the measure named after "per" is the denominator
    out = {}
    for n in sorted(names):
        x, y = _cell(a, n, years[-1], displayed), _cell(b, n, years[-1], displayed)
        ca, cb = _cell(a, n, years[-1], displayed, address=True), _cell(b, n, years[-1], displayed, address=True)
        if x is None or not y:
            continue
        ua, ub = _unit(a.title), _unit(b.title)   # the raw title keeps the rows above the header ('... (billions)')
        out[f"{ha} / {hb}, {n}, {years[-1]}"] = dict(value=x * ua / (y * ub), numerator=x, denominator=y,
                                                      numerator_measure=ha, denominator_measure=hb, place=n,
                                                      period=years[-1], units=f"{ua:g} / {ub:g}",
                                                      sheets=[a.locator, b.locator], cells=[ca, cb], sids=[a.sid, b.sid])
    return out


def plan_and_run(row, sids, chat, budget, passages=(), log=print):
    """-> (facts dict, evidence lines, ops) ; facts is empty when there is no table or no usable operation."""
    tables = case_tables(retrieve.named_files(row["Question"], row["Context"], sids),
                         retrieve.metric_crs(row["Question"] + " " + row["Context"]), row["Question"] + " " + row["Context"],
                         measure_question=row["Question"])
    if not tables:
        return {}, [], []
    shown, preds = candidate_predicates(tables, row["Question"])
    nums = numbers(row["Question"])
    guide = "\n".join(f"- {p.text[:400]}" for p in list(passages)[:8])
    user = (f"QUESTION: {row['Question']}\nCONTEXT: {row['Context']}\nGUIDE:\n{guide or '(none)'}\n"
            f"TABLES:\n{describe(tables)}\nPREDICATES:\n" + ("\n".join(shown) or "(none)")
            + ("\nA sheet's row is also selected as Tn.row_label == '<row label>', for any row label listed in TABLES."
               if len(preds) > len(shown) else "")
            + f"\nNUMBERS IN THE QUESTION: {nums or 'none'}")
    import ground
    plan = ground.json_call(chat, [{"role": "system", "content": SYS}, {"role": "user", "content": user[:14000]}], budget, 600,
                            plan_schema(tables, preds, nums), log, "ops: plan")
    if plan is None:
        return {}, [], []
    ops = [o for o in plan.get("ops", [])][:4]
    by_id = {t.tid: t for t in tables}
    def own(p, tid):                             # a filter naming another table, on a column this table has, is meant
        pp = _parse_pred(p)                      # for this table (0840316b: T2's lookup filtered on T1/T6/T7/T8.row_label)
        if pp and pp[0] != tid and tid in by_id and pp[1] in by_id[tid].df.columns:
            return f"{tid}.{pp[1]} == {pp[2]!r}"
        return p
    for o in ops:                                # a filter on a column only another table has, when that table also has
        for p in o.get("where", []):             # the op's field: the op is meant for that table (dev08n: T1's lookup
            pp = _parse_pred(p)                  # filtered on T2.tree-preservation-order and returned arbitrary rows)
            t0, t1 = by_id.get(o.get("table")), by_id.get(pp[0]) if pp else None
            if (pp and t0 is not None and t1 is not None and pp[0] != o.get("table") and pp[1] not in t0.df.columns
                    and pp[1] in t1.df.columns and (o.get("field") in (None, "none") or o.get("field") in t1.df.columns)):
                o["table"] = pp[0]
                break
    for o in ops:
        o["where"] = list(dict.fromkeys(own(p, o.get("table")) for p in o.get("where", []) if p != "none"))
        o["where2"] = list(dict.fromkeys(own(p, o.get("table")) for p in o.get("where2", []) if p != "none"))
    split = []                                   # two values of one column ANDed always match 0 rows (Test 0281d61c:
    for o in ops:                                # row_label '2007/2008' AND '2018/2019'): one op per value instead
        by_col = {}
        for p in o["where"]:
            pp = _parse_pred(p)
            by_col.setdefault(pp[:2] if pp else p, []).append(p)
        multi = [ps for ps in by_col.values() if len(ps) > 1]
        if not multi:
            split.append(o); continue
        rest = [p for p in o["where"] if p not in multi[0]]
        split += [dict(o, where=rest + [p]) for p in multi[0]]
        if o.get("op") == "lookup" and len(multi[0]) == 2 and not o["where2"]:   # two rows of one column: their change too,
            t = by_id.get(o.get("table"))                  # for the op's field and every column the question names
            named = [c for c in (t.df.columns if t is not None else []) if c != "row_label" and len(_stems(str(c)) & _stems(row["Question"])) >= 2]
            for f in dict.fromkeys([o.get("field")] + named):      # ('energy sold' -> 'Energy (kWh) sold', Test 0281d61c)
                split.append(dict(o, op="change", field=f, field2=None, where=rest + [multi[0][0]], where2=rest + [multi[0][1]]))
    ops = split
    for o in list(ops):                          # the operation the question's wording names, when the plan chose another
        if (MOST_Q.search(row["Question"]) and not GROUP_Q.search(row["Question"])    # "which month had the most rentals" is
                and o.get("field") not in (None, "none", "row_label") and o.get("op") != "most_common"):   # a group sum, not a mode
            ops.append(dict(o, op="most_common"))    # dev03: "which type is most common" planned as count_distinct + share
        if PCT_Q.search(row["Question"]) and o.get("where") and o.get("op") in ("count", "lookup", "list_values"):
            ops.append(dict(o, op="share"))           # dev06: "what percentage ... have Area" planned as a count
    q = row["Question"]                          # the aggregate the question's words name, when the plan has only lookups and
    for kind, rx in (("max", MAX_Q), ("min", MIN_Q), ("mean", MEAN_Q), ("sum", SUM_Q)):   # counts (27 of the first 145 v10
        if not rx.search(q):                     # answers: "largest footprint" planned as lookup + count, 1c7bc3e3)
            continue
        for o in list(ops):
            t = by_id.get(o.get("table"))
            if t is None or any(x.get("op") == kind and x.get("table") == o.get("table") for x in ops):
                continue
            f = measure_column(t.df, q)
            if f:
                ops.append(dict(o, op=kind, field=f, field2=None))
    gq = GROUP_Q.search(row["Question"])         # "which month had the most rentals": the model picks the group column and
    sq = SUPER_Q.search(row["Question"])         # the measure from lists, Python ranks the groups (8bf7bd6f)
    planned = [(o.get("table"), o.get("field")) for o in ops if o.get("op") in ("count", "count_distinct", "lookup")
               and not any((_parse_pred(p) or (0, 0))[1] == o.get("field") for p in o.get("where", []))
               and o.get("table") in by_id and o.get("field") in by_id[o.get("table")].df.columns
               and 2 <= by_id[o.get("table")].df[o.get("field")].nunique() <= 60]
    if (gq or (sq and planned)) and budget.ok():  # a superlative over a column the plan counted unfiltered ranks that
        import ground                            # column's groups ("the ward with the largest number of tree records"
        low = (gq.group(2) if gq else sq.group(1)).lower() in ("lowest", "fewest", "smallest", "least")   # counted ward: 384)
        stat = "mean" if re.search(r"\b(mean|average)\b", row["Question"], re.I) else "sum"
        for t in sorted(tables, key=lambda t: t.tid not in {o.get("table") for o in ops})[:1]:
            groups = [c for c in t.df.columns if c != "row_label" and 2 <= t.df[c].nunique() <= 60]
            nums_ = [c for c in t.numeric if c not in groups][:30]
            if not groups:
                continue
            labelled = lambda cs: {f"{c} (e.g. {', '.join(t.df[c].dropna().astype(str).str.strip().unique()[:3])})": str(c) for c in cs}
            gl, ml = labelled(groups), dict(labelled(nums_), **{"(number of records)": "(number of records)"})   # example values
            g = ([(c, "") for tt, c in planned if tt == t.tid][:1] if not gq else  # tell 'area_code (e.g. C1, C2)' from
                 [(gl[x], w) for x, w in ground.pick(chat, budget, row["Question"], list(gl), "columns that name the groups being ranked", 1, log)])
            mm = [(ml[x], w) for x, w in ground.pick(chat, budget, row["Question"], list(ml), "columns holding the quantity being ranked", 1, log)]
            if g:                                # 'state (e.g. Good, Fair)': synth2 ranked wards by condition, "ward Good"
                ops.append({"op": "group_stat", "table": t.tid, "field": mm[0][0] if mm else "(number of records)",
                            "field2": g[0][0], "stat": stat, "order": "asc" if low else "desc",
                            "where": list(dict.fromkeys(p for o in ops if o.get("table") == t.tid for p in o.get("where", [])))[:2], "where2": []})
    if FULL_Q.search(row["Question"]) or TOTAL_CHECK_Q.search(row["Question"]) or PROFILE_Q.search(row["Question"]):
        qt = set(re.findall(r"[\w-]+", row["Question"].lower()))   # every column the question names: "a full 2008 column"
        for t in tables:                         # (06ac27b3), "its 2010 total by adding the months" (08632a10), "the
            for c in t.df.columns:               # highest monthly entry ... 2009 to 2010" (0946babd)
                if c in t.numeric and str(c).lower() in qt and len(str(c)) >= 2:
                    ops.append({"op": "column_profile", "table": t.tid, "field": c, "where": [], "where2": []})
    if POSITIVE_Q.search(row["Question"]):       # "the mean after keeping strictly positive values ... the number
        qt = set(re.findall(r"[\w-]+", row["Question"].lower()))   # removed": the named column's mean over > 0 and
        for t in tables:                         # the count of <= 0, under the plan's own filters (0af88b7d)
            for c in [c for c in t.numeric if str(c).lower() in qt]:
                w = list(dict.fromkeys(p for o in ops if o.get("table") == t.tid for p in o.get("where", [])))
                ops += [{"op": "mean", "table": t.tid, "field": c, "where": w, "where2": [],
                         "numeric_where": [{"field": c, "cmp": ">", "value": 0}]},
                        {"op": "count", "table": t.tid, "field": c, "where": w, "where2": [],
                         "numeric_where": [{"field": c, "cmp": "<=", "value": 0}]}]
    for m in BLANK_Q.finditer(row["Question"]):  # "how many records have no Height value": count_blank on that column
        w = re.sub(r"^(?:a|an|the) ", "", m.group(1).lower())   # (dd3d19ec planned count_duplicates and share)
        for t in tables:
            col = next((c for c in t.df.columns if str(c).lower() == w or str(c).lower().replace("_", " ") == w), None)
            if col is not None:
                ops.append({"op": "count_blank", "table": t.tid, "field": col, "where": [], "where2": []})
    if DAYS_Q.search(row["Question"]):           # "how many days from its made date to its confirmed date": every table
        words = re.findall(r"\b(?:from|between)\s+(?:its|the)?\s*(\w+)[\s\w]*?\s+(?:to|and)\s+(?:its|the)?\s*(\w+)", row["Question"], re.I)
        for t in tables:                         # holding the named record and two date columns named by those words
            if not words:
                break
            w1, w2 = (x.lower()[:4] for x in words[0])
            c1 = [c for c in t.df.columns if "date" in str(c).lower() and str(c).lower().startswith(w1)]
            c2 = [c for c in t.df.columns if "date" in str(c).lower() and str(c).lower().startswith(w2)]
            pr = [p for p in preds if p.startswith(t.tid + ".") and "row_label" not in p]
            if c1 and c2 and pr:                 # dev08n: the plan read tpo-trees.csv with a filter from another table
                ops.append({"op": "date_diff_days", "table": t.tid, "field": c1[0], "field2": c2[0], "where": [pr[0]], "where2": []})
    day = WEEKDAY_Q.search(row["Question"])     # GTFS: "trips on Saturdays" joins trips.service_id to calendar.<day> == 1;
    if day:                                      # the plan counted the 3 calendar rows (syn29)
        d = day.group(1).lower()
        cal = next((t for t in tables if d in t.df.columns and "service_id" in t.df.columns), None)
        trp = next((t for t in tables if "trip_id" in t.df.columns and "service_id" in t.df.columns), None)
        if cal is not None and trp is not None:
            run = cal.df.loc[pd.to_numeric(cal.df[d], errors="coerce") == 1, "service_id"].astype(str).str.strip()
            ops[:0] = [{"op": "count", "table": trp.tid, "field": "service_id", "where": [f"{trp.tid}.service_id == {s!r}"],
                        "where2": []} for s in dict.fromkeys(run)][:3]
    reg = REGISTER_Q.search(row["Question"])     # "the order register" with no file named: the table whose key values are
    if reg:                                      # the values of another table's '...order' column (dev02n: 295 of 449
        noun = reg.group(1).lower()              # trees-dataset references are tpo-groups.tree-preservation-order values,
        vals = set()                             # 0 of 1,571 tpo-trees references are)
        for t in tables:
            for c in t.df.columns:
                if str(c).lower().rstrip("s").endswith(noun):
                    vals |= set(t.df[c].dropna().astype(str))
        for o in ops:
            f = o.get("field")
            best = max(((len(set(t.df[f].dropna().astype(str)) & vals) / max(t.df[f].nunique(), 1), t.tid)
                        for t in tables if f in t.df.columns), default=(0, None))
            if vals and best[0] > 0.5 and best[1] != o.get("table"):
                o["table"] = best[1]
                o["where"] = [p for p in o.get("where", []) if p.startswith(best[1] + ".")]
    seen_ops = []
    for o in ops:
        if o not in seen_ops:
            seen_ops.append(o)
    ops = seen_ops[:8]
    extra = []                                   # the plan dropped a filter the question names (syn13 'Approved', dev09n
    for o in ops:                                # 'Woodland'): the same operation again with it, so the facts carry both
        have = {(_parse_pred(p) or ("", "", ""))[1] for p in o.get("where", [])}
        for p in shown:
            pp = _parse_pred(p)
            if pp and pp[0] == o.get("table") and pp[1] not in have and pp[1] != "row_label":
                extra.append(dict(o, where=o.get("where", []) + [p]))
    rank = {"mean": 1, "sum": 1, "count": 1, "share": 1, "median": 1, "min": 1, "max": 1}   # the 4 slots go to Python's
    extra.sort(key=lambda e: (not e.get("numeric_where"), rank.get(e.get("op"), 2)))     # own filters, then aggregates:
    ops += [e for i, e in enumerate(extra) if e not in ops and e not in extra[:i]][:4]   # the filtered '<= 0' count lost its slot
    # to copies of a lookup, count_blank and count_duplicates (0af88b7d gave 359 removed in all areas, not 30)
    if len(tables) >= 2 and KEY_CHECK.search(row["Question"]):     # a join check needs both directions; add it
        key = next((o.get("field") for o in ops if o.get("field") not in (None, "none")), None)
        two = join_pair([t for t in tables if key in t.df.columns], row["Question"])
        if len(two) == 2:
            ops = [o for o in ops if o.get("op") not in ("only_in_first", "count_duplicates")]   # the plan's pair is the weak slot
            ops.append({"op": "only_in_first", "table": two[0].tid, "field": key, "where": [], "table2": two[1].tid, "field2": key})
            if re.search(r"duplicate", row["Question"], re.I):
                ops += [{"op": "count_duplicates", "table": x.tid, "field": key, "where": []} for x in two]
    facts, evidence = {}, []
    by = {t.tid: t for t in tables}
    for i, o in enumerate(ops):
        r = execute(o, tables)
        log(f"  op {i + 1}: {json.dumps(o)[:200]} -> {json.dumps(r.get('value', r.get('error')), default=str)[:200]}")
        if "also" not in r:
            continue
        res = {"file": r["provenance"].split(", rows where")[0], "what": r["what"], "also": r["also"],
               "op": r.get("op", o.get("op")), "field": r.get("field") or (o.get("field") if o.get("field") not in (None, "none") else None), "cond": r["provenance"].split(", rows where ", 1)[-1].split(" -> ")[0].split("; compared")[0],
               "file2": next((t.locator for t in tables if t.tid == o.get("table2")), None), "field2": o.get("field2")}
        if "error" not in r:
            res["value"] = r["value"]
        others = {}
        for o2 in retarget(o, tables):
            r2 = execute(o2, tables)
            if "error" not in r2:
                others[by[o2["table"]].locator] = r2["value"]
        if others:
            res["same operation on other files"] = others
        facts[f"result_{i + 1}"] = res
        evidence.append(f"{r['sid']} | {r['provenance']} | {r['what']}: {json.dumps(r.get('value', r['also']), default=str)[:160]}")
    extra = {}
    cand = year_row_labels(tables, row["Question"])
    if cand:                                     # rows named in the sheet's language: the model maps the meaning
        import ground
        extra = {lab.replace(TOTAL_TAG, ""): w for lab, w in ground.pick(chat, budget, row["Question"], cand,
                                                                          "row labels (measures or sectors)", 3, log)
                 if lab.endswith(TOTAL_TAG) or set(re.findall(r"[a-z]+", w.lower())) - MEASURE_WORDS}
        # a sector row picked for "energy consumption" or "percentage growth" is the model mapping the measure, not a
        # sector the question names (4abd19dd: Sähkölämmitys, Liikenne); those words mean the total row
    derived = {**auto_changes(tables, row["Question"], extra), **derive_changes(ops, tables, row["Question"]),
               **cross_file_changes(ops, tables, row["Question"])}
    if derived:
        facts["changes_between_the_cells_read"] = derived
        loc = {t.locator: t for t in tables}
        for lab, c in derived.items():           # Python's own changes cite the cells they read (they never did)
            t = loc.get(lab.split(" | ")[0]); st = c.get("stored", {})
            if t is not None and st:
                evidence.append(f"{t.sid} | {t.locator}, cells {', '.join(map(str, c.get('cells', [])))} | {lab.split(' | ', 1)[-1]}: "
                                f"{st.get('from')} -> {st.get('to')}, difference {st.get('difference')}, percent {st.get('percent_change')}"
                                + (f", ratio {c['displayed']['ratio']:.4f}" if (c.get('displayed') or {}).get('ratio') else
                                   f", ratio {st['ratio']:.4f}" if st.get('ratio') else ""))   # "87.60% of 2019" (2e0fb2b9)
    if RATIO.search(row["Question"]):            # "per", "ratio", "average": Python divides the single values it read
        single = [(k, v["value"]) for k, v in facts.items() if k.startswith("result_") and isinstance(v.get("value"), (int, float))
                  and not isinstance(v.get("value"), bool)]
        q = {f"{a[0]} / {b[0]}": a[1] / b[1] for i, a in enumerate(single) for b in single[i + 1:] if b[1]}
        q.update({f"{b[0]} / {a[0]}": b[1] / a[1] for i, a in enumerate(single) for b in single[i + 1:] if a[1]})
        if q:
            facts["quotients_of_the_values_read"] = q
        rm = ratio_of_measures(tables, row["Question"], bool(DISPLAYED_Q.search(row["Question"] + " " + row["Context"])))
        if rm:
            facts["ratio_of_two_measures"] = rm
            for lab, r in rm.items():             # the two cells the ratio divides are the evidence (nb01: the line
                for sid, loc, cell, x, meas in zip(r["sids"], r["sheets"], r["cells"],   # cited the plan's bus08 lookup)
                                                   (r["numerator"], r["denominator"]), (r["numerator_measure"], r["denominator_measure"])):
                    evidence.insert(0, f"{sid} | {loc.split(', block')[0]}, cell {str(cell).split('!')[-1]} | {meas}, {r['place'].title()} "
                                       f"{r['period']}: {x:g}; ratio {r['value']:.2f}")
    return facts, evidence, ops


def fact_lines(facts, dec=4):
    """The computed facts as plain sentences with the numbers already formatted, so the answer model copies a
    sentence instead of reading JSON keys (it reported the 'from' value as the rise)."""
    lines, seen, across = [], set(), []
    def num(x):
        return f"{x:,.{max(dec, 2)}f}".rstrip("0").rstrip(".") if isinstance(x, float) else f"{x:,}" if isinstance(x, int) else str(x)
    P = lambda x: f"{x:+,.{dec}f}"                                # the Context's reporting precision
    order = sorted(facts, key=lambda k: k != "changes_between_the_cells_read")   # Python's changes first: the
    for k in order:                                                              # prompt is cut at a few kB
        v = facts[k]
        if k == "changes_between_the_cells_read":
            for lab, c in v.items():
                st, ds = c.get("stored", {}), c.get("displayed", {})
                key = (lab.split(" | ")[-1], st.get("from"), st.get("to"))
                if st and key not in seen:                # one block per total: a city's two breakdowns share it
                    seen.add(key)
                    lines.append(f"{lab}: from {num(st['from'])} to {num(st['to'])}, a change of {P(st['difference'])}"
                                 + (f" ({P(st['percent_change'])}%)" if st.get("percent_change") is not None else "")
                                 + (f"; with displayed values {num(ds['from'])} -> {num(ds['to'])}, {num(ds['difference']) if ds['difference'] < 0 else '+' + num(ds['difference'])}"
                                    + (f" ({P(ds['percent_change'])}%)" if ds.get("percent_change") is not None else "") if ds else "")
                                 + (f"; the later value is {100 * st['ratio']:.{dec}f}% of the earlier" if st.get("ratio") else "")
                                 + (f" ({100 * ds['ratio']:.{dec}f}% with displayed values)" if ds and ds.get("ratio") else "")
                                 + f" [cells {', '.join(c.get('cells', []))}]")
            groups = {}                           # the same change (row and years) in every block: Python names the winner
            for lab, c in v.items():               # (the model named the wrong city on 4abd19dd)
                if c.get("stored", {}).get("difference") is not None and " | " in lab:
                    loc, what = lab.split(" | ", 1)
                    m = re.search(r"block '([^']+)'", loc)
                    groups.setdefault(what, {}).setdefault(m.group(1) if m else loc, c["stored"])
            if any("(a total)" in w for w in groups):    # a total row exists: rank the totals, not every row the words hit
                groups = {w: g for w, g in groups.items() if "(a total)" in w}
            for what, g in groups.items():
                if len(g) < 2:
                    continue
                tot = [k for k, x in g.items() if len(g) >= 3 and x.get("from") and
                       abs(sum(y["from"] for k2, y in g.items() if k2 != k) - x["from"]) <= 0.02 * abs(x["from"])]   # Helsinki PKS is 0.7% off the three cities' sum
                ch = [x for x in g.items() if x[0] not in tot]; pc = [x for x in ch if x[1].get("percent_change") is not None]
                if len(ch) < 2:
                    continue
                big = max(ch, key=lambda x: x[1]["difference"])
                across.append(f"Across {', '.join(k for k, _ in ch)}{f' ({tot[0]} is their sum, left out)' if tot else ''} for {what}: largest difference {big[0]} ({P(big[1]['difference'])})"
                             + (f"; largest percent change {max(pc, key=lambda x: x[1]['percent_change'])[0]} "
                                f"({P(max(pc, key=lambda x: x[1]['percent_change'])[1]['percent_change'])}%)"
                                f"; smallest percent change {min(pc, key=lambda x: x[1]['percent_change'])[0]}" if len(pc) >= 2 else ""))
            continue
        if k == "quotients_of_the_values_read":
            for lab, x in v.items():
                lines.append(f"quotient {lab}: {num(float(x))}")
            continue
        if not isinstance(v, dict):
            lines.append(f"{k}: {v}"); continue
        head = f"{v.get('what', k)} (file {v.get('file', '')})"
        if "value" in v:
            lines.append(f"{head}: {json.dumps(_drop_nulls(v['value']), default=str)[:400]}")
        keep = _same_rows(v.get("also", {}))
        if keep:
            lines.append(f"  same rows: {json.dumps(keep, default=str)[:400]}")
        for f2, val in (v.get("same operation on other files") or {}).items():
            lines.append(f"  same operation on {f2}: {json.dumps(_drop_nulls(val), default=str)[:300]}")
    lines = across + lines                        # Python's winners first: the model ignored them at the bottom (4abd19dd)
    return [x for i, x in enumerate(lines) if x not in lines[:i]]     # two ops often read the same rows


def _drop_nulls(x):
    """Lookup rows without their empty fields: a null URL or end date is a dozen characters of nothing."""
    if isinstance(x, dict):
        return {k: _drop_nulls(v) for k, v in x.items() if v is not None and v != ""}
    if isinstance(x, list):
        return [_drop_nulls(v) for v in x]
    return x


def _same_rows(a):
    """The context stats worth a sentence. For one record the counts and the one-value summary repeat the value
    itself, so only the derived quantities stay (hectares, days between its dates); a date pair is given one way."""
    keys = ["records", "table_records", "percent_of_table", "non_blank", "blank_or_null", "distinct", "top_values",
            "sum", "mean", "min", "max", "sum_ha", "mean_ha", "days_between_dates"]
    if a.get("records") == 1:
        keys = ["table_records", "sum_ha", "days_between_dates"]
    elif a.get("min") is not None and a.get("min") == a.get("max"):
        keys = [x for x in keys if x not in ("mean", "min", "max")]
    keep = {x: a[x] for x in keys if x in a}
    if "days_between_dates" in keep:
        keep["days_between_dates"] = {k: v for k, v in keep["days_between_dates"].items() if any(d >= 0 for d in v)}
    return keep


TOTAL_TAG = " (the total of all rows)"
MEASURE_WORDS = {"energy", "consumption", "use", "usage", "total", "overall", "growth", "percentage", "percent", "increase",
                 "rise", "change", "fastest", "largest", "highest", "value", "values", "amount", "in", "of", "the", "gwh",
                 "mwh", "kwh", "metropolitan", "area", "city", "and", "a", "by"}


def year_row_labels(tables, question):
    """Row labels of the sheet blocks whose columns hold two of the question's years, minus the total rows and the
    labels the question's words already hit: the rows only a translation can find (Asuminen = residential)."""
    years = sorted(set(re.findall(r"\b(?:19|20)\d{2}\b", question)))
    words = {w for w in re.findall(r"[a-zà-ÿ]{4,}", question.lower())}
    out = []
    for t in tables:
        if t.shown is None or len([c for c in t.df.columns if str(c).strip() in years]) < 2:
            continue
        for lab in t.df["row_label"].astype(str):
            x = lab + TOTAL_TAG if lab in t.notes else lab     # the total row is an option too, said to be the total
            if lab.strip() and not any(w in lab.lower() for w in words) and x not in out:
                out.append(x)
    return out if len(years) >= 2 else []


def auto_changes(tables, question, extra=None):
    """Changes Python computes without any plan: the question's years matched to year columns (across) or year rows
    (down) of every sheet block, for the block's total rows and the rows / columns the question's words name."""
    years = sorted(set(re.findall(r"\b(?:19|20)\d{2}\b", question)))
    if len(years) < 2:
        return {}
    words = {w for w in re.findall(r"[a-zà-ÿ]{4,}", question.lower())}
    hit = lambda x: any(w in str(x).lower() for w in words)
    out = {}
    for t in tables:
        if t.shown is None:
            continue
        cols = [c for c in t.df.columns if c != "row_label"]
        ycols = [c for y in years for c in cols if str(c).strip() == y]
        if len(ycols) >= 2:
            extra = extra or {}
            rows = [i for i in t.df.index if (str(t.df.loc[i, "row_label"]) in t.notes and not extra) or hit(t.df.loc[i, "row_label"])
                    or str(t.df.loc[i, "row_label"]) in extra]
            rows = sorted(rows, key=lambda i: str(t.df.loc[i, "row_label"]) not in extra and str(t.df.loc[i, "row_label"]) not in t.notes)
            for i in rows[:6]:
                lab = str(t.df.loc[i, "row_label"])
                r = execute({"op": "change", "table": t.tid, "field": ycols[0], "field2": ycols[-1],
                             "where": [f"{t.tid}.row_label == {lab!r}"]}, tables)
                if "error" not in r:
                    out[f"{t.locator} | {lab}{' (a total)' if lab in t.notes else ''}: {ycols[0]} -> {ycols[-1]}"] = dict(
                        r["value"], entity=_block(t), measure=lab + (f" (= {extra[lab]})" if extra.get(lab) else ""), total=lab in t.notes,
                        sheet=sheet_title(t), periods=[ycols[0], ycols[-1]])
        yrows = [i for y in years for i in t.df.index if str(t.df.loc[i, "row_label"]).strip() == y]
        if len(yrows) >= 2:
            a, b = str(t.df.loc[yrows[0], "row_label"]), str(t.df.loc[yrows[-1], "row_label"])
            for c in [c for c in cols if hit(c)][:6]:
                r = execute({"op": "change", "table": t.tid, "field": c, "where": [f"{t.tid}.row_label == {a!r}"],
                             "where2": [f"{t.tid}.row_label == {b!r}"]}, tables)
                if "error" not in r:
                    out[f"{t.locator} | {c}: {a} -> {b}"] = dict(r["value"], entity=str(c), measure=sheet_title(t), total=False,
                                                                sheet=sheet_title(t), periods=[a, b])
    return out


def sheet_title(t):
    """'BUS01a: Passenger journeys [note 1] on local bus services ... (millions)' -> the title without note marks."""
    x = t.title.split(" / ")[0] if t.title else t.where
    return re.sub(r"\s*\[note \d+\]", "", x).strip()


def _block(t):
    m = re.search(r"block '([^']+)'", t.where)
    return m.group(1) if m else t.where


PERIOD = re.compile(r"^\s*(?:19|20)\d\d(?:\s*[/\u2013-]\s*\d{2,4})?(?:\s*\(\d+\))?\s*$")


def cross_file_changes(ops, tables, question=""):
    """The plan looked one record up by the same key in two year snapshots (certificates-2023.csv, certificates-2025.csv):
    Python adds the change of each measure the question names between the earliest and latest year the question names.
    derive_changes pairs cells within one table only, so 'the change in electricity intensity' at Central Library
    (158.34 -> 259.07, +100.73) was never computed and the writer left it out (labelled Test f6242c9d; e1ade73c)."""
    years = sorted(set(re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", question)))
    if len(years) < 2:
        return {}
    by = {t.tid: t for t in tables}
    tyear = {}
    for t in tables:
        y = re.findall(r"(?<!\d)((?:19|20)\d\d)(?!\d)", tools.name(t.sid))
        if len(y) == 1 and y[0] in years:
            tyear[t.tid] = y[0]
    hits = {}                                    # (key column, value) -> {year: (table, row index)}
    for o in ops:
        for p in o.get("where", []):
            m = re.match(r"^\s*(\w+)\.(.+?)\s*==\s*(['\"])(.+)\3\s*$", p)
            if not m or m.group(1) not in by:
                continue
            col, val = m.group(2).strip(), m.group(4)
            for t in tables:                     # the same key in every snapshot, not only the one the plan named
                if t.tid in tyear and col in t.df.columns:
                    ix = t.df.index[t.df[col].astype(str).str.strip() == val.strip()]
                    if len(ix) == 1:
                        hits.setdefault((col, val), {})[tyear[t.tid]] = (t, ix[0])
    qs = _stems(question)
    out = {}
    for (col, val), ys in hits.items():
        if len(ys) < 2:
            continue
        ya, yb = min(ys), max(ys)
        (ta, ia), (tb, ib) = ys[ya], ys[yb]
        for c in ta.df.columns:
            if c == col or c not in tb.df.columns or not (_stems(str(c)) & qs - {"numbe", "perce", "total", "chang"}):
                continue
            x = pd.to_numeric(pd.Series([ta.df.loc[ia, c]]).astype(str).str.replace(",", ""), errors="coerce").iloc[0]
            y = pd.to_numeric(pd.Series([tb.df.loc[ib, c]]).astype(str).str.replace(",", ""), errors="coerce").iloc[0]
            if pd.isna(x) or pd.isna(y):
                continue
            v = {"from": float(x), "to": float(y), "difference": float(y - x),
                 "percent_change": float(100 * (y - x) / x) if x else None, "ratio": float(y / x) if x else None}
            out[f"{tools.name(ta.sid)} -> {tools.name(tb.sid)} | {val}: {c} {ya} -> {yb}"] = dict(
                stored=v, entity=val, measure=str(c), total=False, sheet=f"{tools.name(ta.sid)} and {tools.name(tb.sid)}",
                periods=[ya, yb])
    return out


def derive_changes(ops, tables, question=""):
    """The plan read one row in two columns (2023, 2024) or one column in two rows (2019, 2025): Python adds the
    difference and percent change, on stored and displayed values, so the model never subtracts."""
    by = {t.tid: t for t in tables}
    cells = []
    for o in ops:
        t = by.get(o.get("table"))
        if (t is None or t.shown is None or o.get("field") not in t.df.columns or SECOND.match(str(o.get("field")))
                or o.get("field") == "row_label"):      # the label column is not a period (41108499: 'England = 63, row_label = 2,025')
            continue
        for w in (o.get("where", []), o.get("where2", [])):   # a change op's second row is a cell too (Test 0281d61c:
            if not w:                                         # energy sold 2007/2008 -> 2018/2019 never became a line)
                continue
            rows = t.df[_mask(t, w, [])[0]]
            if len(rows) == 1 and (t.tid, rows.index[0], o["field"]) not in cells:
                cells.append((t.tid, rows.index[0], o["field"]))
    cells.sort(key=lambda c: (c[0], c[1]))       # earlier row first: one direction per pair, the earlier row the base
    out = {}
    pairs = []
    for i, a in enumerate(cells):
        for b in cells[i + 1:]:
            if a[0] != b[0] or (a[1] != b[1] and a[2] != b[2]) or a == b:
                continue
            qs = _stems(question)
            named = lambda c: bool(_stems(str(c)) & qs - {"numbe", "perce", "total"})
            same_measure = bool((_stems(str(a[2])) & _stems(str(b[2]))) - {"numbe", "perce", "total", "growt"})
            if a[1] == b[1] and not (PERIOD.match(str(a[2])) and PERIOD.match(str(b[2]))) and not (
                    named(a[2]) and named(b[2]) and same_measure):   # 'Energy (kWh) purchased' - 'sold', both named (d808f079)
                continue                         # one row, two measure columns ('Number of customers' vs 'Energy sold') is
                                                 # not a change; only two period columns are (Test 0281d61c)
            if a[1] != b[1] and not all(PERIOD.match(str(by[a[0]].df.loc[x, "row_label"]).strip()) for x in (a[1], b[1])):
                continue                         # likewise two rows: 'Wohnen' -> 'Gesamt' is two sectors, not a change (syn17)
            pairs.append((a, b))
            la, lb = str(by[a[0]].df.loc[a[1], "row_label"]), str(by[a[0]].df.loc[b[1], "row_label"])
            for t2 in tables:                    # the same rows and columns in every other block (other cities)
                if t2.tid == a[0] or t2.shown is None or a[2] not in t2.df.columns or b[2] not in t2.df.columns:
                    continue
                ia, ib = t2.df.index[t2.df["row_label"].astype(str) == la], t2.df.index[t2.df["row_label"].astype(str) == lb]
                if len(ia) == 1 and len(ib) == 1:
                    pairs.append(((t2.tid, ia[0], a[2]), (t2.tid, ib[0], b[2])))
    for a, b in pairs:
            t = by[a[0]]
            r = execute({"op": "change", "table": a[0], "field": a[2], "field2": b[2] if a[1] == b[1] else "none",
                         "where": [f"{a[0]}.row_label == {str(t.df.loc[a[1], 'row_label'])!r}"],
                         "where2": [] if a[1] == b[1] else [f"{a[0]}.row_label == {str(t.df.loc[b[1], 'row_label'])!r}"]}, tables)
            if "error" not in r:
                lab = (f"{t.df.loc[a[1], 'row_label']}: {a[2]} -> {b[2]}" if a[1] == b[1]
                       else f"{a[2]}: {t.df.loc[a[1], 'row_label']} -> {t.df.loc[b[1], 'row_label']}")
                same_row = a[1] == b[1]
                out[f"{t.locator} | {lab}"] = dict(
                    r["value"], entity=_block(t) if same_row else str(a[2]),
                    measure=str(t.df.loc[a[1], "row_label"]) if same_row else sheet_title(t),
                    total=same_row and str(t.df.loc[a[1], "row_label"]) in t.notes, sheet=sheet_title(t),
                    periods=[a[2], b[2]] if same_row else [str(t.df.loc[a[1], "row_label"]), str(t.df.loc[b[1], "row_label"])])
    return out
