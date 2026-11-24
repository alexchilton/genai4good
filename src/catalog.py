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
