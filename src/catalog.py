"""One short text card per source file: what it is and how to address its contents.

The model sees cards, not raw files: sheet names with the first rows (cell addresses kept), CSV columns with dtypes and
sample rows, vector layers with CRS, fields and feature counts, PDF/DOCX page and paragraph counts, text heads.
The card names the locator style the evidence must use for that format.
"""
import json
import os
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw"
MAX = 2500                                      # characters per card


def manifest():
    m = pd.read_csv(RAW / "SourceManifest.csv", keep_default_na=False)
    syn = ROOT / "dev/synth/manifest.csv"              # synthetic sources for formats no Train/Dev question uses
    if syn.exists():
        s = pd.read_csv(syn, keep_default_na=False); s["File"] = [str(ROOT / f) for f in s.File]
        m = pd.concat([m, s], ignore_index=True)
    extra = os.getenv("EXTRA_MANIFEST")                 # tools/run_packs.py: the invented packs' files (absolute paths)
    if extra and Path(extra).exists():
        m = pd.concat([m, pd.read_csv(extra, keep_default_na=False)], ignore_index=True)
    return m.drop_duplicates("Source_ID", keep="first").set_index("Source_ID")


def _sheet_card(path):
    from sheets import grid
    out = []
    for name, cells in grid(path).items():
        rows = {}
        for c in cells.values():
            r = int("".join(ch for ch in c.addr if ch.isdigit()))
            rows.setdefault(r, []).append(c)
        out.append(f"sheet {name!r}: {len(rows)} non-empty rows")
        for r in sorted(rows)[:8]:
            out.append("  " + " | ".join(f"{c.addr}={c.shown[:30]}" for c in rows[r][:8]))
    return "locator: <file>, sheet <name>, cell <A1>\n" + "\n".join(out)


def _csv_card(path):
    raw = Path(path).read_bytes()
    enc = next(e for e in ("utf-8-sig", "cp1252", "latin-1") if _decodes(raw, e))
    try:
        d = read_table(path)
    except Exception as e:                          # preamble lines or ragged rows: show the raw head instead
        lines = raw.decode(enc).splitlines()
        return (f"locator: <file>, line <n>\n{len(lines)} lines, encoding {enc}; pandas could not parse it as one table "
                f"({type(e).__name__}); first lines:\n" + "\n".join(lines[:15]))
    cols = ", ".join(f"{c} ({t})" for c, t in d.dtypes.astype(str).items())
    return (f"locator: <file>, <key column>=<value>, <column>\n{len(d)} rows, encoding {enc}; columns: {cols}\n"
            + d.head(3).to_csv(index=False))


def read_table(path):
    """A delimited file as a DataFrame: encoding by trial, delimiter = the commonest of ; , tab | in the header line,
    decimal comma when the delimiter is a semicolon (European exports: '158,006;428,41')."""
    raw = Path(path).read_bytes()
    enc = next(e for e in ("utf-8-sig", "cp1252", "latin-1") if _decodes(raw, e))
    first = raw.decode(enc).splitlines()[0]
    sep = max([";", ",", "\t", "|"], key=first.count)
    return pd.read_csv(path, encoding=enc, sep=sep, decimal="," if sep == ";" else ".", low_memory=False)


def _decodes(raw, enc):
    try:
        raw.decode(enc); return True
    except UnicodeDecodeError:
        return False


def _tif_card(path):
    import rasterio
    with rasterio.open(path) as r:
        return (f"locator: <file>, band <n>, pixel row/col or map x/y\n{r.width}x{r.height} px, {r.count} band(s) {r.dtypes}, "
                f"crs {r.crs}, pixel size {r.res}, bounds {tuple(round(b, 3) for b in r.bounds)}, nodata {r.nodata}, tags {dict(list(r.tags().items())[:8])}")


def _laz_card(path):
    import laspy
    with laspy.open(path) as f:
        h = f.header
        return (f"locator: <file>, point record / classification <code>\n{h.point_count} points, format {h.point_format.id}, "
                f"crs {h.parse_crs()}, mins {list(h.mins)}, maxs {list(h.maxs)}, dims {list(h.point_format.dimension_names)}")


def _ifc_card(path):
    import collections, ifcopenshell
    f = ifcopenshell.open(str(path))
    n = collections.Counter(e.is_a() for e in f)
    return (f"locator: <file>, <IfcType> #<id> / GlobalId <guid>\nschema {f.schema}; most common entities: "
            + ", ".join(f"{k} {v}" for k, v in n.most_common(25)))


def _sqlite_card(path):
    import sqlite3
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    out = ["locator: <file>, table <name>, <key>=<value>"]
    for (t,) in con.execute("select name from sqlite_master where type='table'"):
        cols = [r[1] for r in con.execute(f'pragma table_info("{t}")')]
        out.append(f"table {t}: {con.execute(f'select count(*) from \"{t}\"').fetchone()[0]} rows, columns {cols}")
    return "\n".join(out)


def _img_card(path):
    from PIL import Image
    im = Image.open(path)
    return f"locator: <file>, image region\nimage {im.size[0]}x{im.size[1]} {im.mode}; text needs OCR"


def _vector_card(path):
    import pyogrio
    out = ["locator: <file>, <layer>, <id field>=<value>"]
    for layer, gtype in pyogrio.list_layers(path):
        info = pyogrio.read_info(path, layer=layer)
        out.append(f"layer {layer!r} {gtype}: {info['features']} features, crs {info['crs']}, fields {list(info['fields'])}")
    return "\n".join(out)


def _pdf_card(path):
    from pypdf import PdfReader
    pages = PdfReader(path).pages
    head = (pages[0].extract_text() or "")[:600] if pages else ""
    return f"locator: <file>, page <n>\n{len(pages)} pages; page 1 starts: {head}"


def _docx_card(path):
    import docx
    d = docx.Document(path)
    paras = [p.text for p in d.paragraphs if p.text.strip()]
    return f"locator: <file>, paragraph <n> / table <n>\n{len(paras)} paragraphs, {len(d.tables)} tables; starts: {' '.join(paras)[:600]}"


def _zip_card(path):
    names = zipfile.ZipFile(path).namelist()
    return f"locator: <file>/<member>, <key>=<value>\nzip of {len(names)} files: {names[:30]}"


def _text_card(path):
    t = Path(path).read_text(errors="replace")
    return f"locator: <file>, line <n> / section <heading>\n{len(t.splitlines())} lines; starts: {t[:1200]}"


def _json_card(path):
    d = json.loads(Path(path).read_text())
    if isinstance(d, dict):
        return f"locator: <file>, <key path>\nJSON object keys: {list(d)[:30]}; starts: {json.dumps(d)[:800]}"
    return f"locator: <file>, [<index>].<key>\nJSON list of {len(d)}; first: {json.dumps(d[0])[:800] if d else ''}"


READERS = {".xlsx": _sheet_card, ".ods": _sheet_card, ".csv": _csv_card, ".geojson": _vector_card, ".gpkg": _vector_card,
           ".gml": _vector_card, ".pdf": _pdf_card, ".docx": _docx_card, ".zip": _zip_card, ".json": _json_card,
           ".txt": _text_card, ".tif": _tif_card, ".laz": _laz_card, ".ifc": _ifc_card, ".sqlite": _sqlite_card, ".jpg": _img_card, ".md": _text_card, ".html": _text_card, ".xml": _text_card, ".xsd": _text_card}


SENTINELS = {-9999, -999, -99, -1, 9999, 99999, 999}
PROFILE_MAX = 1800                              # characters per profile
_PROFILES = {}


def profile_frame(d, max_cols=30):
    """Column facts a small model otherwise spends turns discovering: dtype, blanks, distinct count, the values of a
    low-cardinality column, numeric range, suspicious sentinel values, date range, and which column is a unique key."""
    out = [f"PROFILE ({len(d)} rows)"]
    keys = []
    for c in list(d.columns)[:max_cols]:
        s = d[c]
        nn = int(s.isna().sum())
        texty = s.dtype == object or pd.api.types.is_string_dtype(s)   # pandas 3 reads text as str, not object
        blank = int((s.astype(str).str.strip() == "").sum()) if texty else 0
        nd = int(s.nunique(dropna=True))
        bits = [f"{s.dtype}", f"{nd} distinct"]
        if nn or blank:
            bits.append(f"{nn} null" + (f", {blank} blank" if blank else ""))
        if nd == len(d) and nn == 0 and len(d) > 1:
            keys.append(str(c))
        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s) and nd:
            bits.append(f"min {s.min():g} max {s.max():g}")
            sent = {v: int((s == v).sum()) for v in SENTINELS if (s == v).any()}
            if sent:
                bits.append("suspicious " + ", ".join(f"{v:g} x{n}" for v, n in sorted(sent.items())))
        elif texty and nd:
            if nd <= 12:
                vc = s.value_counts(dropna=True).head(12)
                bits.append("values " + ", ".join(f"{str(k)[:24]} ({v})" for k, v in vc.items()))
            else:
                sample = s.dropna().astype(str).head(200)
                if len(sample) and sample.str.match(r"^\d{4}-\d{2}-\d{2}|^\d{1,2}/\d{1,2}/\d{2,4}").mean() > 0.8:
                    dt = pd.to_datetime(s, errors="coerce", dayfirst="/" in sample.iloc[0])
                    if dt.notna().any():
                        bits.append(f"dates {dt.min().date()} .. {dt.max().date()}")
        out.append(f"  {str(c)[:40]}: " + "; ".join(bits))
    if len(d.columns) > max_cols:
        out.append(f"  ... {len(d.columns) - max_cols} more columns")
    if keys:
        out.append(f"  unique key column(s): {keys[:4]}")
    return "\n".join(out)


def _csv_profile(path):
    return profile_frame(read_table(path))


def _vector_profile(path):
    import pyogrio
    out = []
    for layer, _ in pyogrio.list_layers(path)[:3]:
        d = pyogrio.read_dataframe(path, layer=layer, read_geometry=False)
        out.append(f"layer {layer!r} " + profile_frame(pd.DataFrame(d)))
    return "\n".join(out)


def _tif_profile(path):
    import numpy as np
    import rasterio
    with rasterio.open(path) as r:
        a = r.read(1, out_shape=(min(r.height, 2000), min(r.width, 2000))) if r.width * r.height > 4e6 else r.read(1)
        out = [f"PROFILE band 1 ({'sampled ' if a.size < r.width * r.height else ''}{a.size} px)"]
        nod = r.nodata
        valid = a[a != nod] if nod is not None else a.ravel()
        if np.issubdtype(valid.dtype, np.floating):
            valid = valid[np.isfinite(valid)]
        if nod is not None:
            out.append(f"  nodata {nod:g}: {int((a == nod).sum())} px")
        if r.crs is not None and r.crs.is_projected:
            out.append(f"  pixel area {abs(r.res[0] * r.res[1]):g} map units^2 ({r.crs.linear_units})")
        if valid.size and np.issubdtype(valid.dtype, np.integer) and len(np.unique(valid)) <= 64:
            u, n = np.unique(valid, return_counts=True)
            out.append("  classes " + ", ".join(f"{int(k)}: {int(v)} px" for k, v in zip(u, n)))
        elif valid.size:
            out.append(f"  min {float(valid.min()):g} max {float(valid.max()):g} mean {float(valid.mean()):g}")
        tags = r.tags(1)
        if tags:
            out.append(f"  band tags {dict(list(tags.items())[:10])}")
    return "\n".join(out)


def _sqlite_profile(path):
    import sqlite3
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    out = ["PROFILE"]
    for (t,) in con.execute("select name from sqlite_master where type='table'"):
        fks = [f"{r[3]} -> {r[2]}.{r[4]}" for r in con.execute(f'pragma foreign_key_list("{t}")')]
        d = pd.read_sql_query(f'select * from "{t}" limit 5000', con)
        out.append(f"table {t}" + (f" (foreign keys {fks})" if fks else "") + "\n" + profile_frame(d, max_cols=15))
    return "\n".join(out)


PROFILERS = {".csv": _csv_profile, ".geojson": _vector_profile, ".gpkg": _vector_profile, ".tif": _tif_profile,
             ".sqlite": _sqlite_profile}


def profile(source_id, m=None):
    """A deterministic profile of the file's contents for the code agent (audit 2026-11-26 item 3); '' for formats
    without a profiler, or when profiling fails. Cached per source id."""
    if source_id in _PROFILES:
        return _PROFILES[source_id]
    m = manifest() if m is None else m
    path = RAW / m.loc[source_id].File
    fn = PROFILERS.get(path.suffix.lower())
    try:
        p = fn(path)[:PROFILE_MAX] if fn else ""
    except Exception as e:
        p = f"PROFILE failed: {type(e).__name__}"
    _PROFILES[source_id] = p
    return p


def card(source_id, m=None):
    m = manifest() if m is None else m
    r = m.loc[source_id]
    path = RAW / r.File
    head = f"[{source_id}] {r.Original_File} ({r.Bytes:,} bytes, {r.Publisher})"
    fn = READERS.get(path.suffix.lower())
    if fn is None:
        return head + f"\nformat {path.suffix} (no reader yet)"
    try:
        body = fn(path)
    except Exception as e:                          # a card must never stop a run; say what failed
        body = f"READER FAILED: {type(e).__name__}: {str(e)[:200]}"
    return (head + "\n" + body)[:MAX]
